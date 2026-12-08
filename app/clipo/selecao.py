"""Seleção em ETAPAS (EXPERIMENTAL — o v4 continua padrão; nada do pipeline principal chama este módulo).

Diagnóstico (2026-11-19, blocos do Tony nunca usados para ajuste): os momentos que um editor escolheria eram
conversa calma apoiada numa imagem (perfil num app, selfie no espelho, jogo dentro do jogo). O v4 não tinha
candidato para nenhum; o motor de histórias os punha em 8º–13º. No topo dos dois: diálogo de cutscene traduzido
pelo Whisper, ruído, conversa com o chat. Conclusão: sinais acústicos servem para ACHAR candidatos (recall),
não para JULGAR graça. Por isso:

  Etapa 1 — candidatos (barato, < 1 s/bloco): união v4 + histórias (top-k), sem os trechos já usados/rejeitados.
  Etapa 2 — dossiê por candidato: transcrição com contexto antes/depois, medidas e ALERTAS objetivos
            (cutscene dominante, conversa com chat, pouca fala, jogo incerto) + mosaico com as linhas do
            recorte vertical (o que fica fora dele some no 9:16).
  Etapa 3 — julgamento de sentido: HUMANO (ou um LLM/VLM local, se o usuário autorizar). Nada aqui finge
            entender humor: alertas não são nota e não descartam nada sozinhos.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .config import bin_path

PERGUNTAS = ("O que realmente acontece?", "Por que alguém acharia engraçado/interessante?", "Qual é o gancho?",
             "Melhor começo e fim?", "Funciona para quem nunca viu a live?", "Há razão concreta para descartar?",
             "O que importa na tela cabe no recorte vertical?")
_GTA6 = re.compile(r"\bgta\s*(6|vi)\b|grand theft auto vi\b", re.I)
_GTA5 = re.compile(r"\bgta\s*(5|v)\b|grand theft auto v\b", re.I)
_RP = re.compile(r"\bgta\s*rp\b|\broleplay\b", re.I)
_META = re.compile(r"\b(salve|pix|inscrev|se inscreve|chat|live ?pix|obrigad[oa] pel[oa])\b", re.I)
_PALAVRAO = re.compile(r"\b(caralho|porra|puta|foda|merda|cu)\b", re.I)


def identificar_jogo(titulo: str, descricao: str = "", tags=()) -> str:
    """Pelo título/descrição/tags. Menção a 5 e 6 juntos (ex.: "GTA 5 antes do GTA 6") = incerto."""
    txt = " ".join([titulo or "", descricao or "", " ".join(tags or ())])
    seis, cinco = bool(_GTA6.search(txt)), bool(_GTA5.search(txt))
    if _RP.search(txt) and not seis:
        return "gta_rp"
    if seis and not cinco:
        return "gta6"
    if cinco and not seis:
        return "gta5"
    return "incerto"


def recorte_vertical(w: int, h: int, cam: list[float] | None, out_w=1080, bot_h=1200) -> tuple[float, float]:
    """Fração [x0, x1] da largura do gameplay que aparece no 9:16 (mesma regra de render._layout_filter)."""
    gw = round(h * out_w / bot_h / 2) * 2
    gx = (w - gw) / 2
    if cam:
        cx, cw = cam[0] * w, cam[2] * w
        if cx < w / 2 and cx + cw > gx:
            gx = min(cx + cw, gx + 0.15 * w)
        elif cx >= w / 2 and cx < gx + gw:
            gx = max(cx - gw, gx - 0.15 * w)
    gx = min(max(gx, 0), w - gw)
    return round(gx / w, 3), round((gx + gw) / w, 3)


def medidas(segmentos: list[dict], ini: float, fim: float) -> dict:
    dur = max(1e-6, fim - ini)
    seg = [s for s in segmentos if s["end"] > ini and s["start"] < fim]
    st = [s for s in seg if s.get("fonte") != "personagem_provavel"]
    pe = [s for s in seg if s.get("fonte") == "personagem_provavel"]
    cobre = lambda ss: sum(min(fim, s["end"]) - max(ini, s["start"]) for s in ss)
    pts = sorted((max(ini, s["start"]), min(fim, s["end"])) for s in st)
    gaps, t = [], ini
    for a, b in pts:
        gaps.append(a - t)
        t = max(t, b)
    gaps.append(fim - t)
    txt = " ".join(s["text"] for s in st)
    return {"duracao_s": round(dur, 1), "fala_streamer_pct": round(100 * cobre(st) / dur),
            "fala_personagem_pct": round(100 * cobre(pe) / dur), "maior_silencio_s": round(max(gaps), 1),
            "palavras_por_min": round(60 * len(txt.split()) / dur), "palavroes": len(_PALAVRAO.findall(txt)),
            "falas_meta": len(_META.findall(txt))}


def alertas(m: dict, jogo: str = "incerto", alvo: str = "gta6") -> list[str]:
    """Bandeiras OBJETIVAS para o revisor — não são nota e não descartam nada sozinhas."""
    out = []
    if m["fala_personagem_pct"] >= 40 and m["fala_personagem_pct"] > m["fala_streamer_pct"]:
        out.append("diálogo do JOGO domina (cutscene?) — a reação do streamer é pequena")
    if m["falas_meta"] >= 2:
        out.append("conversa com chat/pix/inscrição no trecho")
    if m["fala_streamer_pct"] < 15:
        out.append("quase sem fala do streamer — só vale se a imagem contar a história")
    if m["palavroes"] >= 6 and m["palavras_por_min"] < 60:
        out.append("muitos palavrões para pouca fala (gritaria?)")
    if jogo != alvo:
        out.append(f"jogo = {jogo} (pedido: {alvo}) — NÃO entregar como {alvo} sem revisão")
    return out


def _sobrepoe(a, b, c, d, frac=0.3):
    return min(b, d) - max(a, c) > frac * min(b - a, d - c)


def candidatos(pasta: str | Path, k: int = 15, excluir: list[tuple[float, float]] = ()) -> list[dict]:
    """Etapa 1: união (v4 + histórias sem visual, top-k). Mantém as duas posições separadas — não as mistura."""
    from . import historias as H
    pasta = Path(pasta)
    v4 = sorted(json.loads((pasta / "cortes.json").read_text()), key=lambda c: -c.get("nota", 0))
    hs = sorted(H.historias(H.preparar(pasta, desligar={"visual"})), key=lambda h: -h["nota"])[:k]
    pool: list[dict] = []
    for origem, lista in (("historias", hs), ("v4", v4)):
        for r, c in enumerate(lista, 1):
            a, b = float(c["inicio"]), float(c["fim"])
            if any(_sobrepoe(a, b, x, y) for x, y in excluir):
                continue
            ja = next((p for p in pool if _sobrepoe(a, b, p["inicio"], p["fim"], 0.5)), None)
            if ja:
                ja["rank"][origem] = r
                ja["inicio"], ja["fim"] = min(ja["inicio"], a), max(ja["fim"], b)
            else:
                pool.append({"inicio": a, "fim": b, "rank": {origem: r},
                             "tipo": c.get("tipo") or c.get("categoria") or "", "nota_motor": c.get("nota")})
    return sorted(pool, key=lambda p: p["inicio"])


def dossie(pasta: str | Path, cand: dict, out_dir: str | Path, *, ctx: float = 30.0, jogo: str = "incerto",
           video: str | None = None, cam: list[float] | None = None, mosaico: bool = False) -> Path:
    """Etapa 2: arquivo .md com contexto, medidas, alertas e as perguntas editoriais (+ mosaico opcional)."""
    pasta, out_dir = Path(pasta), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tr = json.loads((pasta / "transcricao.json").read_text())["segmentos"]
    a, b = cand["inicio"], cand["fim"]
    m = medidas(tr, a, b)
    al = alertas(m, jogo)
    nome = f"{pasta.name[:20]}-{int(a // 60):02d}m{int(a % 60):02d}"
    linhas = [f"# {nome}  ({a:.1f}–{b:.1f} s)", f"posições nos motores: {cand['rank']} · jogo: {jogo}",
              f"medidas: {m}", "alertas: " + ("; ".join(al) or "nenhum"), "", "## Transcrição (contexto ±%ds)" % ctx]
    for s in tr:
        if a - ctx <= s["start"] <= b + ctx:
            dentro = "│" if a <= s["start"] <= b else " "
            tag = "[jogo] " if s.get("fonte") == "personagem_provavel" else ""
            linhas.append(f"{dentro} {s['start']:7.1f} {tag}{s['text'].strip()}")
    linhas += ["", "## Perguntas do revisor"] + [f"- [ ] {q}" for q in PERGUNTAS]
    md = out_dir / f"{nome}.md"
    md.write_text("\n".join(linhas))
    if mosaico and video:
        x0, x1 = recorte_vertical(2560, 1440, cam) if cam else (0.25, 0.75)
        dur = max(5.0, b - a)
        vf = (f"fps=1/5,scale=320:-1,drawbox=x=iw*{x0}:y=0:w=2:h=ih:color=yellow@0.9:t=fill,"
              f"drawbox=x=iw*{x1}:y=0:w=2:h=ih:color=yellow@0.9:t=fill,tile=6x{int(dur // 30) + 1}")
        subprocess.run([bin_path("ffmpeg"), "-v", "error", "-y", "-ss", str(a), "-t", str(dur), "-i", str(video),
                        "-vf", vf, "-frames:v", "1", str(out_dir / f"{nome}.jpg")], check=False)
    return md
