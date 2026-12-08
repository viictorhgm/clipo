"""CLIPØ Director — núcleo (EXPERIMENTAL). Usa o Qwen3-VL-4B local via clipo.compreensao.juiz_vlm (executor isolado).

Fluxo por vídeo:  descobrir → ficha (com busca do contexto que faltou) → filtros eliminatórios → torneio em pares.
Cada etapa grava o que decidiu e por quê; nada aqui renderiza cortes finais nem altera o motor v4.
"""
from __future__ import annotations

import json
import random
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from clipo.compreensao import historia as H
from clipo.compreensao import juiz_vlm as J

AQUI = Path(__file__).parent
P_FICHA = AQUI / "prompts" / "ficha.txt"
P_PAR = AQUI / "prompts" / "par.txt"
REP = 1.1
CACHE = J.CACHE / "director"

CONTEXTO_S = 20.0          # contexto mostrado antes e depois do candidato
EXPANSAO_S = 20.0          # quanto a busca do "momento que faltou" recua/avança por vez
MAX_EXPANSOES = 2          # por candidato
LIMIAR = 0.5               # probabilidade a partir da qual um filtro/sinal conta como "sim"
FILTROS = {"apenas_gritaria": "só gritaria, sem situação interessante",
           "menu_carregamento_ou_deslocamento": "menu, carregamento ou deslocamento comum",
           "conversa_operacional": "conversa operacional sem humor ou curiosidade",
           "nada_acontece": "nenhum acontecimento ou interação relevante"}


@dataclass
class Candidato:
    video: str
    inicio: float
    fim: float
    origem: str
    p_triagem: float = 0.0
    expansoes: list = field(default_factory=list)
    ficha: dict = field(default_factory=dict)
    prob: dict = field(default_factory=dict)
    rejeitado: str = ""
    pontos: float = 0.0
    confrontos: list = field(default_factory=list)

    @property
    def chave(self):
        return f"{Path(self.video).stem}@{self.inicio:.0f}-{self.fim:.0f}"


# ── 1. descoberta ampla (só gera candidatos; não decide) ───────────────────────────────────────────────────────────
def _cobre(a, z, c, d):
    return min(z, d) - max(a, c) > 0.3 * min(z - a, d - c)


def descobrir(video: Path, triagem: list[dict], episodios_v2: list, cortes_v4: list[dict],
              n_triagem: int = 8, n_v2: int = 3, n_v4: int = 3) -> list[Candidato]:
    """União de três detectores: janelas da triagem (maior p_sim, sem sobreposição), episódios do sistema de
    compreensão v2 e candidatos do v4. Duplicatas (sobreposição > 30%) ficam com a primeira origem."""
    out: list[Candidato] = []

    def add(a, z, origem, p=0.0):
        if all(not _cobre(a, z, c.inicio, c.fim) for c in out):
            out.append(Candidato(str(video), float(a), float(z), origem, float(p)))
            return True
        return False

    k = 0
    for l in sorted(triagem, key=lambda l: -l["p_sim"]):
        k += add(l["inicio"], l["fim"], "triagem", l["p_sim"])
        if k >= n_triagem:
            break
    k = 0
    for h in episodios_v2:
        k += add(h.inicio, h.fim, "compreensao_v2")
        if k >= n_v2:
            break
    k = 0
    for c in sorted(cortes_v4, key=lambda c: -c.get("pontuacao", 0)):
        k += add(c["inicio"], c["fim"], "v4")
        if k >= n_v4:
            break
    return out


# ── 2. pacote com contexto antes/depois ────────────────────────────────────────────────────────────────────────────
def _fala(transcricao: dict, a: float, b: float, rms: np.ndarray | None, ctx: float) -> str:
    linhas = []
    for s in transcricao["segmentos"]:
        if a - ctx <= s["start"] <= b + ctx:
            quem = {"personagem_provavel": "[personagem do jogo] ", "incerto": "[?] "}.get(s.get("fonte"), "")
            zona = "ANTES " if s["start"] < a else ("DEPOIS" if s["start"] > b else "      ")
            linhas.append(f"{zona} {s['start'] - a:+6.1f}s  {quem}{s['text'].strip()}")
    if rms is not None and len(rms):
        r = rms.astype(float); ref = np.median(r)
        i0, i1 = int(max(0, a - ctx) * 2), int(min(len(r) / 2, b + ctx) * 2)
        marcas, ult = [], -99.0
        for i in np.flatnonzero(r[i0:i1] > ref + 12) + i0:
            if i / 2 - ult > 3:
                marcas.append(f"{i / 2 - a:+.0f}s")
            ult = i / 2
        if marcas:
            linhas.append("(volume muito alto — grito/explosão — em: " + ", ".join(marcas[:12]) + ")")
    return "\n".join(linhas) or "(sem fala transcrita)"


def pacote(c: Candidato, transcricao: dict, rms, n_antes=4, n_dentro=8, n_depois=4) -> Path:
    v = Path(c.video)
    J.grade(v)
    d = CACHE / v.stem / f"{c.inicio:07.1f}-{c.fim:07.1f}"
    d.mkdir(parents=True, exist_ok=True)
    a, b = c.inicio, c.fim
    ts = [("antes", a - CONTEXTO_S + k * CONTEXTO_S / n_antes) for k in range(n_antes)]
    ts += [("acontecimento", a + (k + 0.5) * (b - a) / n_dentro) for k in range(n_dentro)]
    ts += [("depois", b + (k + 0.5) * CONTEXTO_S / n_depois) for k in range(n_depois)]
    qs = []
    for k, (zona, t) in enumerate(ts):
        f = d / f"q{k:02d}.jpg"
        J._quadro(v, max(0.0, t), f)
        qs.append({"arquivo": f.name, "zona": zona, "t_rel": round(t - a, 1), "t_abs": round(t, 1)})
    (d / "entrada.json").write_text(json.dumps({"duracao": round(b - a, 1), "quadros": qs,
                                                "fala": _fala(transcricao, a, b, rms, CONTEXTO_S)},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
    return d


# ── 3–4. ficha + busca do contexto que faltou + filtros eliminatórios ──────────────────────────────────────────────
def _p(prob: dict, k: str) -> float:
    return float(prob.get(f"p_{k}", 0.0))


def fichas(cands: list[Candidato], transcricao: dict, rms, log: list) -> None:
    """Gera a ficha de cada candidato. Se faltar contexto antes/desfecho depois, expande e refaz (até MAX_EXPANSOES)."""
    v = J.versao_prompt(P_FICHA, REP)
    pendentes = list(cands)
    for rodada in range(MAX_EXPANSOES + 1):
        if not pendentes:
            break
        ps = [pacote(c, transcricao, rms) for c in pendentes]
        J.julgar(ps, P_FICHA, max_tokens=900, rep=REP)
        prox = []
        for c, p in zip(pendentes, ps):
            r = J.ler(p, v) or {}
            c.ficha, c.prob = r.get("json") or {}, r.get("prob") or {}
            c.prob["_seg"], c.prob["_pico_gb"] = r.get("segundos"), r.get("pico_mlx_gb")
            if not c.ficha:
                log.append(f"{c.chave}: ficha ilegível (JSON inválido) — {str(r.get('texto', ''))[:120]!r}")
            if rodada == MAX_EXPANSOES:
                continue
            antes, depois = _p(c.prob, "falta_contexto_antes") > LIMIAR, _p(c.prob, "falta_desfecho_depois") > LIMIAR
            if antes or depois:
                de = (c.inicio, c.fim)
                if antes:
                    c.inicio = max(0.0, c.inicio - EXPANSAO_S)
                if depois:
                    c.fim = c.fim + EXPANSAO_S
                c.expansoes.append({"de": de, "para": (c.inicio, c.fim), "antes": antes, "depois": depois,
                                    "p_antes": round(_p(c.prob, "falta_contexto_antes"), 3),
                                    "p_depois": round(_p(c.prob, "falta_desfecho_depois"), 3)})
                log.append(f"{c.chave}: expandido ({'antes ' if antes else ''}{'depois' if depois else ''})")
                prox.append(c)
        pendentes = prox


def eliminar(cands: list[Candidato], lt_por_video: dict) -> None:
    for c in cands:
        motivos = [desc for k, desc in FILTROS.items() if _p(c.prob, k) > LIMIAR]
        if not c.ficha:
            motivos.append("ficha ilegível")
        if c.expansoes and len(c.expansoes) >= MAX_EXPANSOES:
            if _p(c.prob, "falta_contexto_antes") > LIMIAR:
                motivos.append("falta contexto essencial mesmo após buscar antes")
            if _p(c.prob, "falta_desfecho_depois") > LIMIAR:
                motivos.append("sem desfecho mesmo após buscar depois")
        c.rejeitado = "; ".join(motivos)
    # cena repetida: mesmo vídeo, perto no tempo e visualmente quase igual → fica o de maior triagem
    vivos = [c for c in cands if not c.rejeitado]
    for i, c in enumerate(vivos):
        lt = lt_por_video.get(c.video)
        if lt is None:
            continue
        for o in vivos[:i]:
            if o.video != c.video or o.rejeitado or abs(o.inicio - c.inicio) > 180:
                continue
            e1 = lt["emb"][int(c.inicio * 2):int(c.fim * 2)].astype(np.float32).mean(0)
            e2 = lt["emb"][int(o.inicio * 2):int(o.fim * 2)].astype(np.float32).mean(0)
            cos = float(e1 @ e2 / (np.linalg.norm(e1) * np.linalg.norm(e2) + 1e-9))
            if cos > 0.97 or _cobre(c.inicio, c.fim, o.inicio, o.fim):
                c.rejeitado = f"cena repetida/sobreposta a {o.chave} (cos {cos:.2f})"
                break


# ── 5. comparação em pares (torneio suíço, cada par nas duas ordens) ──────────────────────────────────────────────
def _resumo_ficha(f: dict) -> str:
    return " | ".join(f"{k}: {f.get(k, '?')}" for k in ("acontecimento", "inesperado", "desfecho"))


def _pacote_par(a: Candidato, b: Candidato, pa: Path, pb: Path) -> Path:
    d = CACHE / "pares" / f"{a.chave}__{b.chave}".replace("/", "_")
    d.mkdir(parents=True, exist_ok=True)
    qa = json.loads((pa / "entrada.json").read_text())
    qb = json.loads((pb / "entrada.json").read_text())

    def seis(e, p):
        qs = [q for q in e["quadros"] if q["zona"] != "antes"]
        idx = np.linspace(0, len(qs) - 1, 6).round().astype(int)
        return [{"arquivo": str(p / qs[i]["arquivo"]), "zona": "momento", "t_rel": qs[i]["t_rel"]} for i in idx]

    quadros = [dict(q, zona="A") for q in seis(qa, pa)] + [dict(q, zona="B") for q in seis(qb, pb)]

    def corta(txt, n=26):
        ls = txt.split("\n")
        return "\n".join(ls[:n]) + ("\n(…)" if len(ls) > n else "")

    fala = (f"MOMENTO A ({a.fim - a.inicio:.0f} s). Ficha: {_resumo_ficha(a.ficha)}\nFala de A:\n{corta(qa['fala'])}\n\n"
            f"MOMENTO B ({b.fim - b.inicio:.0f} s). Ficha: {_resumo_ficha(b.ficha)}\nFala de B:\n{corta(qb['fala'])}")
    (d / "entrada.json").write_text(json.dumps({"duracao": 0, "quadros": quadros, "fala": fala}, ensure_ascii=False,
                                               indent=1), encoding="utf-8")
    return d


def _pref(r: dict) -> str:
    v = str(((r or {}).get("json") or {}).get("preferido", "")).strip().lower()
    return {"a": "A", "b": "B"}.get(v[:1], "nenhum" if v.startswith("nenhum") else "empate")


def torneio(vivos: list[Candidato], pacotes: dict, rodadas: int, log: list) -> None:
    """Suíço: em cada rodada, pareia vizinhos de pontuação ainda não confrontados. Cada par é julgado nas duas ordens;
    se as ordens discordam, conta empate e registra inconsistência. 'nenhum' nas duas ordens = 0 ponto para ambos."""
    v = J.versao_prompt(P_PAR, REP)
    feitos = set()
    for rd in range(rodadas):
        ordem = sorted(vivos, key=lambda c: (-c.pontos, -c.p_triagem))
        livres, pares = list(ordem), []
        while len(livres) >= 2:
            a = livres.pop(0)
            j = next((i for i, o in enumerate(livres) if frozenset((a.chave, o.chave)) not in feitos), None)
            if j is None:
                continue
            b = livres.pop(j)
            pares.append((a, b)); feitos.add(frozenset((a.chave, b.chave)))
        for c in livres:                                    # folga: meio ponto
            c.pontos += 0.5
        if not pares:
            break
        pk = []
        for a, b in pares:
            pk += [_pacote_par(a, b, pacotes[a.chave], pacotes[b.chave]),
                   _pacote_par(b, a, pacotes[b.chave], pacotes[a.chave])]
        J.julgar(pk, P_PAR, max_tokens=260, rep=REP)
        for i, (a, b) in enumerate(pares):
            r1, r2 = J.ler(pk[2 * i], v), J.ler(pk[2 * i + 1], v)
            p1 = _pref(r1)
            p2 = {"A": "B", "B": "A"}.get(_pref(r2), _pref(r2))      # traduz a 2ª ordem para a 1ª
            if p1 == p2 and p1 in ("A", "B"):
                vencedor = a if p1 == "A" else b
                vencedor.pontos += 1
                res = f"{vencedor.chave} venceu"
            elif p1 == p2 == "nenhum":
                res = "nenhum dos dois"
            else:
                a.pontos += 0.5; b.pontos += 0.5
                res = "empate" if p1 == p2 else f"INCONSISTENTE ({p1} × {p2})"
                if p1 != p2:
                    log.append(f"inconsistência: {a.chave} × {b.chave}: ordem AB→{p1}, ordem BA→{p2}")
            motivo = [((x or {}).get("json") or {}).get("motivo", "") for x in (r1, r2)]
            for c, o in ((a, b), (b, a)):
                c.confrontos.append({"rodada": rd + 1, "contra": o.chave, "resultado": res, "motivos": motivo})


# ── orquestração ───────────────────────────────────────────────────────────────────────────────────────────────────
def rodar(videos: list[dict], saida: Path, n_final: int = 5, max_vivos: int = 12) -> dict:
    """videos: [{video, transcricao, lt, triagem, cortes_v4}] — devolve e grava o resultado completo em saida/."""
    t0 = time.time()
    saida.mkdir(parents=True, exist_ok=True)
    log, cands, lts = [], [], {}
    for v in videos:
        lt = v["lt"]
        lts[str(v["video"])] = lt
        eps = H.analisar_v2(lt, v["transcricao"])
        cs = descobrir(Path(v["video"]), v["triagem"], eps, v["cortes_v4"])
        fichas(cs, v["transcricao"], lt["rms"], log)
        cands += cs
    t1 = time.time()
    eliminar(cands, lts)
    vivos = [c for c in cands if not c.rejeitado]
    vivos = sorted(vivos, key=lambda c: -c.p_triagem)[:max_vivos]
    trs = {str(v["video"]): v for v in videos}
    pacotes = {c.chave: pacote(c, trs[c.video]["transcricao"], trs[c.video]["lt"]["rms"]) for c in vivos}
    rodadas = 3 if len(vivos) <= 8 else 4
    torneio(vivos, pacotes, rodadas, log)
    t2 = time.time()
    final = sorted(vivos, key=lambda c: (-c.pontos, -c.p_triagem))
    res = {"tempo_s": {"fichas_e_expansoes": round(t1 - t0), "torneio": round(t2 - t1), "total": round(t2 - t0)},
           "rodadas_torneio": rodadas, "candidatos": [asdict(c) | {"chave": c.chave} for c in cands],
           "ranking": [c.chave for c in final], "selecionados": [c.chave for c in final[:n_final]], "log": log}
    (saida / "director.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return res
