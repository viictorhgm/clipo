"""Monta um corte a partir de VÁRIOS trechos (microedições: corte seco, replay), usando o renderizador
aprovado (`render_clip`) em cada trecho e juntando sem recompressão (concat, -c copy). Nunca sobrescreve.

O zoom na webcam não precisa de montagem: é uma cena a mais no plano de layout que o renderizador já aceita
(`plano_com_zoom`), num único render — o áudio fica contínuo.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .config import bin_path
from .render import render_clip


def plano_com_zoom(plano: list[dict], ini: float, fim: float, zooms: list[dict]) -> list[dict]:
    """Divide o plano (cena única de webcam) em cenas, com a caixa da webcam apertada nos zooms."""
    base = plano[0]
    x, y, w, h = base["webcam"]
    cenas, cur = [], 0.0
    for z in sorted(zooms, key=lambda z: z["de"]):
        a, b = round(max(0.0, z["de"] - ini), 3), round(min(fim - ini, z["ate"] - ini), 3)
        if b - a < 0.5 or a < cur:
            continue
        f = z.get("fator", 1.35)
        zw, zh = w / f, h / f
        cenas.append({**base, "inicio": cur, "fim": a})
        cenas.append({**base, "inicio": a, "fim": b, "webcam": [round(x + (w - zw) / 2, 4), round(y + (h - zh) / 2, 4),
                                                                  round(zw, 4), round(zh, 4)], "zoom": f})
        cur = b
    cenas.append({**base, "inicio": cur, "fim": round(fim - ini, 3)})
    return [c for c in cenas if c["fim"] - c["inicio"] > 0.05]


def montar(info, transcript: dict, segs: list[tuple[float, float]], plano: list[dict], saida: Path,
           zooms: list[dict] | None = None, log=print) -> dict:
    saida = Path(saida)
    if saida.exists():
        raise FileExistsError(f"{saida} já existe — não vou sobrescrever.")
    partes = []
    for i, (a, b) in enumerate(segs, 1):
        p = saida.with_name(f"{saida.stem}.parte{i}.mp4")
        if p.exists():
            raise FileExistsError(p)
        pl = plano_com_zoom(plano, a, b, [z for z in (zooms or []) if a <= z["de"] < b]) if zooms else \
            json.loads(json.dumps(plano))
        render_clip(info, transcript, a, b, p, pl, log=log)
        partes.append(p)
    if len(partes) == 1:
        partes[0].rename(saida)
    else:
        lista = saida.with_suffix(".concat.txt")
        lista.write_text("".join(f"file '{p.resolve()}'\n" for p in partes))
        subprocess.run([bin_path("ffmpeg"), "-v", "error", "-n", "-f", "concat", "-safe", "0", "-i", str(lista),
                        "-c", "copy", "-movflags", "+faststart", str(saida)], check=True)
    return {"mp4": str(saida), "segmentos": segs, "partes": [str(p) for p in partes]}
