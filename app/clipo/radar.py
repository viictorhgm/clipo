"""Radar multicriador — descoberta por METADADOS públicos (yt-dlp, extratores oficiais), sem baixar vídeo.

• Cadastro de criadores (`memoria/criadores.json`): autorização declarada pelo usuário + canais com status
  ("principal" identificado · "secundario_a_confirmar" · "terceiro" — este nunca é usado como fonte).
• Fotografias (`memoria/radar_fotos.jsonl`): cada coleta grava views + hora. CRESCIMENTO só existe quando há
  2+ fotografias do mesmo item (views/h ENTRE fotografias). Sem isso, mostra só total e média desde a publicação,
  rotulados como tal — nunca como crescimento.
• Repostagens: título muito parecido em canal que não é do criador → marcado como repostagem (prefere a original).
• Momentos repetidos (clipes do mesmo acontecimento): agrupa por semelhança da transcrição (Jaccard de palavras).
• Histórico (`memoria/radar_historico.json`): o que já foi visto/analisado/decidido.
"""
from __future__ import annotations

import json
import re
import subprocess
import time
import unicodedata
from pathlib import Path

from .config import ROOT

CRIADORES = ROOT / "memoria" / "criadores.json"
FOTOS = ROOT / "memoria" / "radar_fotos.jsonl"
HISTORICO = ROOT / "memoria" / "radar_historico.json"
GTA = re.compile(r"\bgta\s*(6|vi)\b|grand theft auto vi", re.I)


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", (s or "").lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", s)


def palavras(s: str) -> set[str]:
    return {w for w in _norm(s).split() if len(w) > 2}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def carregar_criadores(arq: Path = CRIADORES) -> dict:
    return json.loads(arq.read_text()) if arq.exists() else {"criadores": {}}


def fontes_ativas(cad: dict) -> list[tuple[str, dict]]:
    """Canais utilizáveis: só de criadores autorizados e só 'principal' (secundários pedem confirmação)."""
    return [(nome, c) for nome, cr in cad["criadores"].items() if cr.get("autorizado")
            for c in cr.get("canais", []) if c.get("status") == "principal"]


def coletar(url: str, limite: int = 30, ytdlp: str | None = None) -> list[dict]:
    exe = ytdlp or str(ROOT / ".venv" / "bin" / "yt-dlp")
    r = subprocess.run([exe, "--flat-playlist", "-J", "--playlist-end", str(limite), url],
                       capture_output=True, text=True, env={"PATH": "/opt/homebrew/bin:/usr/bin:/bin"}, timeout=600)
    if r.returncode != 0 or not r.stdout.strip():
        return []
    d = json.loads(r.stdout)
    out = []
    for e in d.get("entries") or []:
        if not e:
            continue
        out.append({"id": e.get("id"), "url": e.get("url") or e.get("webpage_url"), "titulo": e.get("title") or "",
                    "duracao": e.get("duration"), "views": e.get("view_count"), "publicado": e.get("timestamp"),
                    "categorias": e.get("categories") or []})
    return out


def fotografar(itens: list[dict], criador: str, canal: str, agora: float | None = None, arq: Path = FOTOS) -> None:
    agora = agora or time.time()
    arq.parent.mkdir(parents=True, exist_ok=True)
    with open(arq, "a") as f:
        for it in itens:
            if it.get("views") is not None:
                f.write(json.dumps({"t": agora, "criador": criador, "canal": canal, **it}, ensure_ascii=False) + "\n")


def tendencia(arq: Path = FOTOS, agora: float | None = None) -> dict[str, dict]:
    """Por item: total, média desde a publicação e — só com 2+ fotografias — crescimento REAL (views/h)."""
    agora = agora or time.time()
    por_id: dict[str, list[dict]] = {}
    if arq.exists():
        for linha in arq.read_text().splitlines():
            r = json.loads(linha)
            por_id.setdefault(r["id"], []).append(r)
    out = {}
    for i, fs in por_id.items():
        fs.sort(key=lambda r: r["t"])
        ult = fs[-1]
        r = {"views_total": ult["views"], "fotos": len(fs), "crescimento_medido_vph": None,
             "media_desde_publicacao_vph": None}
        if ult.get("publicado") is not None:
            r["media_desde_publicacao_vph"] = round(ult["views"] / max(1.0, (ult["t"] - ult["publicado"]) / 3600), 1)
        if len(fs) >= 2 and fs[-1]["t"] - fs[0]["t"] >= 600:
            r["crescimento_medido_vph"] = round((fs[-1]["views"] - fs[0]["views"]) / ((fs[-1]["t"] - fs[0]["t"]) / 3600), 1)
            r["janela_medida_h"] = round((fs[-1]["t"] - fs[0]["t"]) / 3600, 2)
        out[i] = r
    return out


def marcar_repostagens(itens: list[dict], originais: list[dict], limiar: float = 0.6) -> list[dict]:
    """Itens de canais que não são do criador cujo título é muito parecido com um original → repostagem."""
    po = [(o, palavras(o["titulo"])) for o in originais]
    for it in itens:
        w = palavras(it["titulo"])
        m = max(((jaccard(w, wo), o) for o, wo in po), default=(0.0, None), key=lambda x: x[0])
        if m[0] >= limiar:
            it["repostagem_de"] = m[1]["url"]
    return itens


def agrupar_momentos(itens: list[dict], limiar: float = 0.25) -> list[list[dict]]:
    """Clipes do MESMO acontecimento (transcrições parecidas) → grupos; o 1º de cada grupo é o mais longo."""
    grupos: list[list[dict]] = []
    for it in sorted(itens, key=lambda x: -(x.get("duracao") or 0)):
        w = palavras(it.get("texto", ""))
        for g in grupos:
            if max(jaccard(w, palavras(o.get("texto", ""))) for o in g) >= limiar:
                g.append(it)
                break
        else:
            grupos.append([it])
    return grupos
