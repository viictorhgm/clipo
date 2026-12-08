"""Etapa 0 — gabarito humano e avaliação dos cortes sugeridos.

Duas famílias de métricas, sempre separadas:
  • AUTOMÁTICAS (o programa mede sozinho): duplicações, sobreposição, início/fim no meio da frase,
    fim em fragmento de novo assunto, pedidos de curtida, dependência de sinais "barulhentos"
    (áudio/imagem sem conteúdo de fala), repetição, palavrões. Indicam PROBLEMAS, não qualidade.
  • HUMANAS (só existem quando o usuário avalia): precisão (quantos cortes ele aprovaria),
    cobertura dos momentos que ele marcou, "só gritaria", preparação→acontecimento→desfecho,
    bordas naturais percebidas. Sem avaliação, aparecem como "pendente" — nunca são inventadas.

O gabarito fica em `02_Cortes_IA/<pasta>/gabarito.json`, por INTERVALO de tempo (não por id de corte),
para valer entre versões do motor. A revisão é às cegas: ids neutros (m01, m02…) em ordem embaralhada;
qual versão sugeriu cada item fica em `gabarito_mapa.json`.
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import time
from pathlib import Path

import numpy as np

from .config import bin_path
from .scoring import frases_operacionais, sentence_units
from .text_signals import find_hits, norm, tokens, word_coverage

NOTAS = ("bom", "medio", "ruim")
MOTIVOS_SUGERIDOS = (
    "engracado", "inesperado", "boa_interacao", "boa_reacao", "bom_contexto", "bom_desfecho",
    "so_gritaria", "sem_contexto", "sem_desfecho", "sem_graca", "repetitivo", "operacional",
    "pedido_engajamento", "comeca_cortado", "termina_cortado", "longo_demais", "duplicado",
)
MESMO_MOMENTO = 0.6   # sobreposição / menor duração para considerar "o mesmo momento"


# ------------------------------------------------------------------ utilidades
def parse_tempo(v: str | float) -> float:
    """Aceita 135.3, '2:15', '2:15.3' ou '1:02:15'."""
    if isinstance(v, (int, float)):
        return float(v)
    parts = [float(x) for x in str(v).strip().split(":")]
    t = 0.0
    for x in parts:
        t = t * 60 + x
    return t


def fmt(t: float) -> str:
    m, s = divmod(max(0.0, t), 60)
    return f"{int(m):02d}:{s:04.1f}"


def overlap(a: tuple[float, float], b: tuple[float, float]) -> float:
    return max(0.0, min(a[1], b[1]) - max(a[0], b[0]))


def mesmo_momento(a: tuple[float, float], b: tuple[float, float]) -> bool:
    menor = min(a[1] - a[0], b[1] - b[0])
    return menor > 0 and overlap(a, b) / menor >= MESMO_MOMENTO


def intervalo_motor(c: dict) -> tuple[float, float]:
    """Intervalo que o MOTOR sugeriu (ignora ajuste manual feito depois)."""
    aj = c.get("ajuste_manual") or {}
    return (float(aj.get("inicio_original", c["inicio"])), float(aj.get("fim_original", c["fim"])))


def _texto(transcript: dict, a: float, b: float) -> str:
    return " ".join(s["text"] for s in transcript["segmentos"] if s["end"] > a and s["start"] < b)


def _jaccard(x: str, y: str) -> float:
    A, B = set(norm(x).split()), set(norm(y).split())
    return len(A & B) / len(A | B) if A and B else 0.0


# ------------------------------------------------------------------ métricas automáticas
PALAVROES = re.compile(r"^(caralh\w*|porra|puta\w*|merda|bosta|fdp|cacete|desgra\w*)$")


def problemas_do_corte(c: tuple[float, float], units: list[dict], toks, hits, sinais: dict | None,
                       duracao_video: float) -> list[str]:
    a, b = c
    out = []
    # início/fim dentro de uma frase (tolerância de 0,3 s para a folga do corte)
    if any(u["inicio"] + 0.3 < a < u["fim"] - 0.1 for u in units):
        out.append("comeca_no_meio_da_frase")
    if any(u["inicio"] + 0.1 < b < u["fim"] - 0.3 for u in units) and b < duracao_video - 0.5:
        out.append("termina_no_meio_da_frase")
    dentro = [u for u in units if u["inicio"] >= a - 0.3 and u["fim"] <= b + 0.6]
    if dentro:
        ult = dentro[-1]
        anterior = dentro[-2]["fim"] if len(dentro) > 1 else None
        # última "frase" curta, sem pontuação, depois de uma pausa = começo de outro assunto
        if (not ult["fechada"] and ult["fim"] - ult["inicio"] < 0.8 and anterior is not None
                and ult["inicio"] - anterior >= 1.0):
            out.append("termina_em_fragmento_de_novo_assunto")
    if b >= duracao_video - 1.5 and any(u["fim"] >= duracao_video - 0.5 for u in units):
        out.append("cortado_pelo_limite_do_teste")
    if any(h["cat"] == "engajamento" and a <= h["t"] <= b for h in hits):
        out.append("contem_pedido_de_engajamento")
    ws = [w for w, s, e in toks if a <= s <= b]
    if ws:
        if sum(bool(PALAVROES.match(w)) for w in ws) / len(ws) > 0.06:
            out.append("muitos_palavroes")
        tri = [" ".join(ws[i:i + 3]) for i in range(len(ws) - 2)]
        if tri and 1 - len(set(tri)) / len(tri) > 0.2:
            out.append("repetitivo")
    else:
        out.append("sem_fala")
    if sinais:
        i0, i1 = int(a), int(np.ceil(b))
        T = np.asarray(sinais["texto"][i0:i1]); A = np.asarray(sinais["audio"][i0:i1])
        V = np.asarray(sinais["visual"][i0:i1])
        tot = 0.35 * T.mean() + 0.35 * A.mean() + 0.30 * V.mean() if len(T) else 0
        if tot > 0 and (0.35 * T.mean()) / tot < 0.15:
            out.append("nota_dependente_de_audio_imagem")
    return out


_UNITS_CACHE: dict = {"u": [], "op": []}


def _composicao(iv, tr, toks, hits, cobertura, cob_pers, hype) -> dict:
    """S8: tempo morto, conversa operacional e diálogo de jogo dentro do corte."""
    a, b = iv
    i0, i1 = int(a), int(np.ceil(b))
    fala = cobertura[i0:i1]
    h = hype[i0:i1] if hype is not None and len(hype) else np.ones(max(0, i1 - i0))
    morto = float(((fala < 0.15) & (h[:len(fala)] < 0.12)).mean()) if len(fala) else 0.0
    # fração da fala do corte que está em frases operacionais (mesmo critério do motor v4)
    us = [u for u, op in zip(_UNITS_CACHE["u"], _UNITS_CACHE["op"]) if op and u["fim"] > a and u["inicio"] < b]
    seg_op = sum(min(b, u["fim"]) - max(a, u["inicio"]) for u in us)
    op = seg_op / max(1e-6, float(fala.sum())) if len(fala) else 0.0
    pers = float(cob_pers[i0:i1].sum() / max(1e-6, fala.sum())) if len(fala) and fala.sum() else 0.0
    return {"tempo_morto_frac": round(morto, 3), "operacional_frac": round(op, 3),
            "dialogo_jogo_frac": round(pers, 3)}


def metricas_automaticas(pasta: Path) -> dict:
    analise = json.loads((pasta / "analise.json").read_text())
    tr = json.loads((pasta / "transcricao.json").read_text())
    cortes = json.loads((pasta / "cortes.json").read_text())
    units = sentence_units(tr)
    toks = tokens(tr)
    hits = find_hits(toks)
    dur = float(analise["duracao_analisada"])
    n = int(np.ceil(dur))
    sinais = analise.get("linha_do_tempo")
    cobertura = word_coverage(tr, n)
    cob_pers = word_coverage(tr, n, fontes=("personagem_provavel",))
    hype = np.asarray((sinais or {}).get("hype", []), float)
    cfgd = analise.get("config") or {}
    _UNITS_CACHE["u"] = units
    _UNITS_CACHE["op"] = frases_operacionais(units, hits)
    itens = []
    for c in cortes:
        iv = intervalo_motor(c)
        comp = _composicao(iv, tr, toks, hits, cobertura, cob_pers, hype)
        probs = problemas_do_corte(iv, units, toks, hits, sinais, dur)
        if comp["operacional_frac"] > 0.25:
            probs.append("contem_conversa_operacional")
        if comp["tempo_morto_frac"] > 0.25:
            probs.append("tempo_morto_alto")
        itens.append({"id": c["id"], "inicio": iv[0], "fim": iv[1], "nota": c["pontuacao"],
                      "tipo": c.get("categoria_rotulo"), "duracao": round(iv[1] - iv[0], 1),
                      "n_momentos": (c.get("arco") or {}).get("n_momentos", 1),
                      "curto_natural": bool((c.get("arco") or {}).get("curto_natural")),
                      **comp, "problemas": probs, "trecho": _texto(tr, *iv)})
    sobrepostos, duplicados = [], []
    for i, x in enumerate(itens):
        for y in itens[i + 1:]:
            if overlap((x["inicio"], x["fim"]), (y["inicio"], y["fim"])) > 2.0:
                sobrepostos.append((x["id"], y["id"]))
            elif _jaccard(x["trecho"], y["trecho"]) > 0.5:
                duplicados.append((x["id"], y["id"]))
    cont = {}
    for it in itens:
        for p in it["problemas"]:
            cont[p] = cont.get(p, 0) + 1
    d = np.array([i["duracao"] for i in itens]) if itens else np.zeros(0)
    ordenados = sorted(itens, key=lambda i: i["inicio"])
    fragmentos = sum(1 for x, y in zip(ordenados, ordenados[1:]) if y["inicio"] - x["fim"] < 12)
    duracoes = {
        "media_s": round(float(d.mean()), 1) if len(d) else 0, "mediana_s": round(float(np.median(d)), 1) if len(d) else 0,
        "menor_60": int((d < 60).sum()), "de_60_a_90": int(((d >= 60) & (d <= 90)).sum()),
        "de_90_a_120": int(((d > 90) & (d <= 120)).sum()), "acima_120": int((d > 120).sum()),
        "curtos_naturais_marcados": sum(i["curto_natural"] for i in itens),
        "tempo_morto_medio": round(float(np.mean([i["tempo_morto_frac"] for i in itens])), 3) if itens else 0,
        "pares_vizinhos_menos_12s": fragmentos,
        "arcos_com_varios_momentos": sum(i["n_momentos"] > 1 for i in itens),
    }
    return {"pasta": pasta.name, "versao_motor": analise.get("versao"),
            "perfil": cfgd.get("perfil", "curto"), "n_cortes": len(itens), "duracoes": duracoes,
            "duracao_media_s": round(float(np.mean([i["fim"] - i["inicio"] for i in itens])), 1) if itens else 0,
            "sobrepostos": sobrepostos, "duplicados_por_texto": duplicados,
            "problemas": cont, "cortes": itens,
            "tempo_analise_s": analise["desempenho"]["tempos_s"].get("analise",
                                                                     analise["desempenho"]["tempos_s"]["total"])}


# ------------------------------------------------------------------ gabarito humano
def _gab_path(pasta: Path) -> Path:
    return pasta / "gabarito.json"


def carregar_gabarito(pasta: Path) -> dict:
    p = _gab_path(pasta)
    if p.exists():
        return json.loads(p.read_text())
    return {"versao": 1, "instrucoes": "Avalie cada item assistindo avaliacao/<id>.mp4. "
            "Use: clipo gabarito marcar <pasta> <id> bom|medio|ruim --motivo ...",
            "itens": [], "momentos_relevantes": []}


def salvar_gabarito(pasta: Path, g: dict) -> None:
    _gab_path(pasta).write_text(json.dumps(g, ensure_ascii=False, indent=1))


def preparar(pasta: Path, versoes: list[Path], previas: bool = True, semente: int = 7) -> dict:
    """Junta os cortes de várias versões (sem repetir o mesmo momento com bordas quase iguais),
    embaralha com ids neutros e gera prévias para assistir. Avaliações já feitas são mantidas."""
    g = carregar_gabarito(pasta)
    mapa_p = pasta / "gabarito_mapa.json"
    mapa = json.loads(mapa_p.read_text()) if mapa_p.exists() else {}
    tr = json.loads((pasta / "transcricao.json").read_text())
    novos = []
    for v in versoes:
        for c in json.loads((v / "cortes.json").read_text()):
            iv = intervalo_motor(c)
            alvo = next((it for it in g["itens"] + novos
                         if abs(it["inicio"] - iv[0]) <= 1.5 and abs(it["fim"] - iv[1]) <= 1.5), None)
            if alvo is None:
                alvo = {"id": None, "inicio": round(iv[0], 2), "fim": round(iv[1], 2),
                        "trecho": _texto(tr, *iv)[:300], "avaliacao": None, "motivos": [],
                        "bordas": None, "comentario": None, "origem": None, "data": None}
                novos.append(alvo)
            mapa.setdefault(f"{alvo['inicio']:.2f}-{alvo['fim']:.2f}", [])
            tag = f"{v.name}:{c['id']}"
            if tag not in mapa[f"{alvo['inicio']:.2f}-{alvo['fim']:.2f}"]:
                mapa[f"{alvo['inicio']:.2f}-{alvo['fim']:.2f}"].append(tag)
    random.Random(semente).shuffle(novos)
    usados = {it["id"] for it in g["itens"]}
    k = 1
    for it in novos:
        while f"m{k:02d}" in usados:
            k += 1
        it["id"] = f"m{k:02d}"
        usados.add(it["id"])
        g["itens"].append(it)
    salvar_gabarito(pasta, g)
    mapa_p.write_text(json.dumps(mapa, ensure_ascii=False, indent=1))
    if previas:
        gerar_previas(pasta, g)
    return g


def gerar_previas(pasta: Path, g: dict) -> None:
    """Prévias horizontais leves (720p, 30 fps) só para assistir e avaliar — não são o corte final."""
    analise = json.loads((pasta / "analise.json").read_text())
    src = analise["video"]["path"]
    out = pasta / "avaliacao"
    out.mkdir(exist_ok=True)
    for it in g["itens"]:
        dst = out / f"{it['id']}.mp4"
        if dst.exists():
            continue
        cmd = [bin_path("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
               "-ss", f"{it['inicio']:.2f}", "-i", src, "-t", f"{it['fim'] - it['inicio']:.2f}",
               "-vf", f"scale=1280:-2,fps=30,drawtext=text='{it['id']}':x=16:y=16:fontsize=28:"
                      "fontcolor=white:box=1:boxcolor=black@0.5",
               "-c:v", "h264_videotoolbox", "-b:v", "3M", "-c:a", "aac", "-b:a", "128k", str(dst)]
        subprocess.run(cmd, check=True)


def marcar(pasta: Path, item_id: str, nota: str, motivos: list[str] | None = None,
           bordas: str | None = None, comentario: str | None = None, origem: str = "usuario") -> dict:
    if nota not in NOTAS:
        raise ValueError(f"nota deve ser {', '.join(NOTAS)}")
    g = carregar_gabarito(pasta)
    it = next((x for x in g["itens"] if x["id"] == item_id), None)
    if it is None:
        raise KeyError(f"{item_id} não existe no gabarito (use 'clipo gabarito preparar' antes).")
    it.update(avaliacao=nota, motivos=motivos or [], bordas=bordas, comentario=comentario,
              origem=origem, data=time.strftime("%Y-%m-%d %H:%M"))
    salvar_gabarito(pasta, g)
    return it


def adicionar_momento(pasta: Path, inicio: float, fim: float, nota: str | None = None) -> dict:
    """Momento que o USUÁRIO cortaria (mesmo que o motor não tenha sugerido) — base da cobertura."""
    g = carregar_gabarito(pasta)
    m = {"inicio": round(inicio, 2), "fim": round(fim, 2), "nota": nota, "origem": "usuario",
         "data": time.strftime("%Y-%m-%d %H:%M")}
    g["momentos_relevantes"].append(m)
    salvar_gabarito(pasta, g)
    return m


# ------------------------------------------------------------------ métricas humanas
def metricas_humanas(g: dict, cortes: list[dict], k: int = 5) -> dict:
    avaliados = [it for it in g["itens"] if it.get("avaliacao")]

    def rotulo(iv):
        cand = [it for it in avaliados if mesmo_momento(iv, (it["inicio"], it["fim"]))]
        return cand[0] if cand else None

    ordem = sorted(cortes, key=lambda c: -c["nota"])
    rot = [(c, rotulo((c["inicio"], c["fim"]))) for c in ordem]
    com_rotulo = [(c, r) for c, r in rot if r]
    top = rot[:k]
    top_rot = [r for _, r in top if r]
    res = {
        "cortes_com_avaliacao": len(com_rotulo), "cortes_sem_avaliacao": len(rot) - len(com_rotulo),
        f"precisao@{k}": None, "precisao_geral": None, "taxa_so_gritaria": None,
        "cobertura_momentos": None, "bordas_ok": None,
    }
    if len(top_rot) == len(top) and top:
        res[f"precisao@{k}"] = round(sum(r["avaliacao"] == "bom" for r in top_rot) / len(top), 2)
    elif top_rot:
        res[f"precisao@{k}"] = f"parcial: {sum(r['avaliacao'] == 'bom' for r in top_rot)}/{len(top_rot)} avaliados"
    if com_rotulo:
        res["precisao_geral"] = round(sum(r["avaliacao"] == "bom" for _, r in com_rotulo) / len(com_rotulo), 2)
        res["taxa_so_gritaria"] = round(sum("so_gritaria" in r["motivos"] for _, r in com_rotulo) / len(com_rotulo), 2)
        b = [r for _, r in com_rotulo if r.get("bordas")]
        if b:
            res["bordas_ok"] = round(sum(r["bordas"] == "ok" for r in b) / len(b), 2)
    mom = g.get("momentos_relevantes") or []
    if mom:
        cob = sum(any(overlap((m["inicio"], m["fim"]), (c["inicio"], c["fim"])) >= 0.5 * (m["fim"] - m["inicio"])
                      for c in cortes) for m in mom)
        res["cobertura_momentos"] = f"{cob}/{len(mom)}"
    return res


def cobertura_entre(novos: list[dict], antigos: list[dict], minimo: float = 0.8) -> dict:
    """Quantos cortes da versão antiga continuam (≥80% da duração) dentro de algum corte novo."""
    cobertos = [a["id"] for a in antigos
                if any(overlap((a["inicio"], a["fim"]), (b["inicio"], b["fim"])) >= minimo * (a["fim"] - a["inicio"])
                       for b in novos)]
    return {"cobertos": len(cobertos), "total": len(antigos),
            "nao_cobertos": [a["id"] for a in antigos if a["id"] not in cobertos]}


# ------------------------------------------------------------------ relatório
PROBLEMAS_LEGIVEIS = {
    "comeca_no_meio_da_frase": "começa no meio da frase",
    "termina_no_meio_da_frase": "termina no meio da frase",
    "termina_em_fragmento_de_novo_assunto": "termina em fragmento de outro assunto",
    "cortado_pelo_limite_do_teste": "cortado pelo limite do teste",
    "contem_pedido_de_engajamento": "contém pedido de curtida/inscrição",
    "muitos_palavroes": "muitos palavrões (>6% das palavras)",
    "repetitivo": "fala repetitiva (>20% de trigramas repetidos)",
    "sem_fala": "sem fala",
    "nota_dependente_de_audio_imagem": "nota vem quase só de áudio/imagem (texto <15%)",
    "contem_conversa_operacional": "conversa operacional da live (>25% da fala)",
    "tempo_morto_alto": "tempo morto alto (>25%)",
}


def relatorio(pasta_gab: Path, versoes: list[Path]) -> str:
    g = carregar_gabarito(pasta_gab)
    L = ["# CLIPØ — Avaliação de cortes", "",
         "Métricas **automáticas** apontam problemas objetivos; não provam que um corte é bom.",
         "Métricas **humanas** só existem com a sua avaliação (`gabarito.json`) — sem ela ficam *pendentes*.", ""]
    resumo = []
    for v in versoes:
        m = metricas_automaticas(v)
        h = metricas_humanas(g, m["cortes"])
        resumo.append((v, m, h))
    L += ["## Resumo", "",
          "| Versão | Cortes | Sobrepostos | Duplicados (texto) | Problemas de borda | Pedido de curtida | "
          "Dependentes de áudio/imagem | Precisão@5 (humana) | Avaliados |",
          "|---|---|---|---|---|---|---|---|---|"]
    for v, m, h in resumo:
        p = m["problemas"]
        borda = sum(p.get(k, 0) for k in ("comeca_no_meio_da_frase", "termina_no_meio_da_frase",
                                          "termina_em_fragmento_de_novo_assunto"))
        pr = h["precisao@5"] if h["precisao@5"] is not None else "pendente"
        L.append(f"| {v.name} | {m['n_cortes']} | {len(m['sobrepostos'])} | {len(m['duplicados_por_texto'])} | "
                 f"{borda} | {p.get('contem_pedido_de_engajamento', 0)} | "
                 f"{p.get('nota_dependente_de_audio_imagem', 0)} | {pr} | "
                 f"{h['cortes_com_avaliacao']}/{m['n_cortes']} |")
    L += ["", "## Duração, continuidade e composição (automático)", "",
          "| Versão | Perfil | Média | Mediana | <60 s (curtos naturais) | 60–90 s | 90–120 s | >120 s | "
          "Tempo morto médio | Vizinhos <12 s (fragmentação) | Arcos com vários momentos |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for v, m, h in resumo:
        d = m["duracoes"]
        L.append(f"| {v.name} | {m['perfil']} | {d['media_s']} s | {d['mediana_s']} s | {d['menor_60']} "
                 f"({d['curtos_naturais_marcados']}) | {d['de_60_a_90']} | {d['de_90_a_120']} | {d['acima_120']} | "
                 f"{d['tempo_morto_medio'] * 100:.0f}% | {d['pares_vizinhos_menos_12s']} | {d['arcos_com_varios_momentos']} |")
    if len(resumo) >= 2:
        L += ["", "## Preservação entre versões (quantos cortes da 1ª versão continuam dentro da outra)", ""]
        base = resumo[0][1]["cortes"]
        for v, m, h in resumo[1:]:
            cb = cobertura_entre(m["cortes"], base)
            L.append(f"- {v.name}: cobre {cb['cobertos']}/{cb['total']} cortes de {resumo[0][0].name}"
                     + (f" — não cobertos: {', '.join(cb['nao_cobertos'])}" if cb["nao_cobertos"] else ""))
    for v, m, h in resumo:
        L += ["", f"## {v.name} (motor v{m['versao_motor']}, perfil {m['perfil']})", "",
              "| Corte | Nota | Início | Fim | Duração | Momentos | Morto | Jogo | Tipo | Problemas automáticos | Avaliação humana |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for c in m["cortes"]:
            r = next((it for it in g["itens"] if it.get("avaliacao")
                      and mesmo_momento((c["inicio"], c["fim"]), (it["inicio"], it["fim"]))), None)
            hum = f"{r['avaliacao']} ({', '.join(r['motivos'])})" if r else "pendente"
            probs = ", ".join(PROBLEMAS_LEGIVEIS.get(x, x) for x in c["problemas"]) or "—"
            dur = f"{c['duracao']:.0f} s" + (" (curto natural)" if c["curto_natural"] else "")
            L.append(f"| {c['id']} | {c['nota']} | {fmt(c['inicio'])} | {fmt(c['fim'])} | {dur} | {c['n_momentos']} | "
                     f"{c['tempo_morto_frac'] * 100:.0f}% | {c['dialogo_jogo_frac'] * 100:.0f}% | {c['tipo']} | {probs} | {hum} |")
        L += ["", "Métricas humanas: " + ", ".join(f"{k} = {v if v is not None else 'pendente'}" for k, v in h.items())]
    return "\n".join(L) + "\n"
