"""Entrega no LAYOUT CLÁSSICO APROVADO (visual v3 do Pé Grande / cortes do Tony) — sem bordas, sem linha divisória.

O vídeo é feito pelo renderizador aprovado `clipo.render.render_clip`, SEM alterações: webcam inteira em cima
(1080×720), gameplay embaixo (1080×1200), legenda ASS branca com a palavra falada em roxo #C65BFF, marca oficial
aplicada pelo FFmpeg (etapa única: 25% da largura, centralizada, 16 px abaixo da divisão, opacidade 85%, sem fundo).
Esta camada só:
  1. troca a trilha de áudio pela normalização iterativa (`entrega.normalizar_audio`; o loudnorm do render antigo
     pode estourar o pico quando o áudio tem muita dinâmica) — o vídeo é copiado sem recodificar;
  2. roda o MESMO controle de qualidade obrigatório (marca recortada a 85%, direitos, legendas, áudio…);
  3. só move para o destino se tudo passar (senão → .clipo/cache/reprovados/). Nunca sobrescreve.

Uso: python -m clipo.entrega_classica --bloco 02_Cortes_IA/<pasta-do-bloco> --inicio S --fim S --saida final.mp4
         [--plano plano-webcam.json] [--remover-legenda A B ...]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import time
from pathlib import Path

from .config import CACHE_DIR, ROOT, bin_path
from . import qualidade
from .entrega import QC_DIR, REPROVADOS, TEMP, normalizar_audio
from .render import WM_OPACITY, render_clip, watermark_geometry

PLANO_TONY = ROOT / "03_Para_Editar/tony-FxieCip9ZA8-2026-11-18/plano-webcam-tony.json"


def _transcricao(bloco: Path, remover: list[tuple[float, float]]) -> dict:
    tr = json.loads((bloco / "transcricao.json").read_text())
    fora = lambda s: s.get("fonte") == "personagem_provavel" or any(a <= s["start"] < b for a, b in remover)  # noqa
    return {**tr, "segmentos": [s for s in tr["segmentos"] if not fora(s)]}


def manifesto(video_fonte: Path, inicio: float, fim: float, fps: int, tr: dict, ident: str) -> dict:
    """'dados' mínimos para o controle de qualidade (direitos, legendas, duplicados), no formato do Remotion."""
    n = int(round((fim - inicio) * fps))
    pal = [{"w": w["w"], "s": round(w["s"] * fps), "e": round(w["e"] * fps)}
           for s in tr["segmentos"] for w in s.get("words", []) if inicio <= w["s"] < fim]
    rel = str(Path(video_fonte).resolve().relative_to(ROOT)) if str(video_fonte).startswith(str(ROOT)) else str(video_fonte)
    clipe = {"id": ident, "fonte": rel, "trechos_abs": [[inicio, fim]], "src": str(Path(video_fonte).resolve()),
             "legendas": [{"ini": p["s"], "fim": p["e"], "palavras": [p]} for p in pal]}
    return {"id": ident, "fps": fps, "largura": 1080, "altura": 1920, "duracao": n,
            "cenas": [{"tipo": "clipe", "inicio": 0, "duracao": n, "inicioClipe": round(inicio * fps), "clipe": clipe}],
            "falas": []}


def entregar(bloco: Path, inicio: float, fim: float, saida: Path, plano: Path = PLANO_TONY,
             remover: list[tuple[float, float]] = ()) -> dict:
    from .ingest import probe
    saida = Path(saida)
    if saida.exists():
        raise SystemExit(f"já existe, não sobrescrevo: {saida}")
    analise = json.loads((bloco / "analise.json").read_text())
    info = probe(Path(analise["video"]["path"]), analise["video"]["source"])
    tr = _transcricao(bloco, list(remover))
    TEMP.mkdir(parents=True, exist_ok=True)
    trab = TEMP / f"{saida.stem}-classico.mp4"
    for f in (trab, trab.with_suffix(".ass"), trab.with_suffix(".layout.json")):
        f.unlink(missing_ok=True)
    r = render_clip(info, tr, inicio, fim, trab, json.loads(Path(plano).read_text()), log=lambda *a: None)
    # áudio: mesma janela (já alinhada à grade de quadros pelo render) com a normalização iterativa
    audio = TEMP / f"{saida.stem}-audio.wav"
    normalizar_audio(Path(info.path), audio, ss=r["inicio"], t=r["duracao"])
    tmp = TEMP / saida.name
    tmp.unlink(missing_ok=True)
    subprocess.run([bin_path("ffmpeg"), "-v", "error", "-i", str(trab), "-i", str(audio), "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-shortest", "-movflags", "+faststart",
                    str(tmp)], check=True)
    audio.unlink(missing_ok=True)

    fps = round(info.fps or 60)
    dados = manifesto(Path(info.path), r["inicio"], r["fim"], fps, tr, saida.stem)
    dj = TEMP / f"{saida.stem}.dados.json"
    dj.write_text(json.dumps(dados, ensure_ascii=False))
    g = watermark_geometry()
    rel = qualidade.controlar(tmp, dj, posicao=(g["x"], g["y"], g["w"]),
                              marca_cfg={"recortar": True, "opacidade": WM_OPACITY})
    rel.update({"saida": str(saida), "layout": "classico-v3", "inicio": r["inicio"], "fim": r["fim"]})
    QC_DIR.mkdir(parents=True, exist_ok=True)
    qc = QC_DIR / f"{saida.stem}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    qc.write_text(json.dumps(rel, ensure_ascii=False, indent=2))
    print(qualidade.resumo(rel))
    print(f"relatório: {qc}")
    if not rel["aprovado"]:
        REPROVADOS.mkdir(parents=True, exist_ok=True)
        shutil.move(tmp, REPROVADOS / f"{saida.stem}-{int(time.time())}{saida.suffix}")
        raise SystemExit(f"ENTREGA BLOQUEADA: reprovado em {', '.join(rel['reprovados'])}")
    saida.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(tmp, saida)
    shutil.copy2(trab.with_suffix(".ass"), saida.with_suffix(".ass"))   # legenda para revisão/ajuste
    return rel


def main(argv=None):
    ap = argparse.ArgumentParser(description="Entrega no layout clássico aprovado (sem bordas) + controle de qualidade")
    ap.add_argument("--bloco", type=Path, required=True, help="pasta em 02_Cortes_IA com analise.json e transcricao.json")
    ap.add_argument("--inicio", type=float, required=True, help="segundos do arquivo do bloco")
    ap.add_argument("--fim", type=float, required=True)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--plano", type=Path, default=PLANO_TONY)
    ap.add_argument("--remover-legenda", type=float, nargs="*", default=[], help="pares A B (s do bloco)")
    a = ap.parse_args(argv)
    rm = list(zip(a.remover_legenda[::2], a.remover_legenda[1::2]))
    entregar(a.bloco, a.inicio, a.fim, a.saida, a.plano, rm)


if __name__ == "__main__":
    main()
