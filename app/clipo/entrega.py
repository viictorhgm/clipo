"""Entrega final de vídeo — ÚNICA etapa responsável pela marca d'água CLIPØ.

Fluxo (vale para qualquer composição/formato):
  1. Render LIMPO no Remotion (o editor nunca desenha a marca em render) → .clipo/cache/render-limpo/
     (fora das pastas 03/04: um arquivo sem marca nunca fica onde pode ser confundido com o final).
  2. Pré-checagem: o render limpo NÃO pode ter marca (senão sairia duplicada).
  3. FFmpeg: marca oficial (cópia redimensionada do PNG, transparência preservada) em camada contínua do 1º ao
     último quadro, posição/tamanho/opacidade fixos + áudio −14 LUFS / −1,5 dBTP + H.264 60 fps.
  4. Controle de qualidade obrigatório (clipo.qualidade) no arquivo pronto.
  5. Só se TUDO passar o MP4 é movido para o destino. Se algo falhar, ele vai para .clipo/cache/reprovados/ e a
     entrega é bloqueada (código de saída 1). Nunca sobrescreve.

Uso:
  python -m clipo.entrega --composicao <id> --dados app/editor-remotion/src/dados/<id>.json --saida <final.mp4>
  python -m clipo.entrega --limpo <render-limpo.mp4> --dados ... --saida <final.mp4>
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from PIL import Image

from .config import CACHE_DIR, ROOT, bin_path
from . import marca_check, qualidade

EDITOR = ROOT / "app/editor-remotion"
LIMPOS = CACHE_DIR / "render-limpo"
TEMP = CACHE_DIR / "entrega-tmp"
REPROVADOS = CACHE_DIR / "reprovados"
QC_DIR = ROOT / ".clipo/qc"
MARCA_OFICIAL = ROOT / "05_Identidade/marca-dagua.png"


def _json_np(o):
    """numpy (bool_, float32…) → tipos nativos no relatório do QC."""
    return o.item() if hasattr(o, "item") else str(o)


def marca_para(largura: int) -> Path:
    """Cópia redimensionada (2× a largura de uso, para o lanczos final) do PNG oficial; o original só é lido."""
    destino = CACHE_DIR / "marca" / f"clipo-marca-{largura * 2}.png"
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        im = Image.open(MARCA_OFICIAL).convert("RGBA")
        im.resize((largura * 2, round(im.height * largura * 2 / im.width)), Image.LANCZOS).save(destino)
    return destino


def render_limpo(composicao: str, concorrencia: int | None = None) -> Path:
    LIMPOS.mkdir(parents=True, exist_ok=True)
    saida = LIMPOS / f"{composicao}-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
    env = {**os.environ, "PATH": "/opt/homebrew/bin:" + os.environ.get("PATH", "")}
    cmd = ["npx", "remotion", "render", composicao, str(saida), "--timeout=120000", "--log=error"]
    if concorrencia:
        cmd.append(f"--concurrency={concorrencia}")
    subprocess.run(cmd, cwd=EDITOR, env=env, check=True)
    return saida


def normalizar_audio(entrada: Path, saida_wav: Path, ss: float | None = None, t: float | None = None,
                     alvo: float = -14.0, teto_db: float = -2.5) -> float:
    """Ganho LINEAR medido + limitador de pico 4× a −2,5 dB (não o loudnorm: com LRA alto ele cai no modo dinâmico
    e estoura nos primeiros ms — medido +2,7 dBTP). Iterativo: quando efeitos do jogo ficam muito acima da fala o
    limitador "come" volume (medido −16,7 LUFS) → mede de novo e compensa até ±0,4 LU (máx. 4 passadas)."""
    ff = bin_path("ffmpeg")
    corte = (["-ss", f"{ss:.4f}"] if ss is not None else []) + (["-t", f"{t:.4f}"] if t is not None else [])
    TEMP.mkdir(parents=True, exist_ok=True)
    base = TEMP / f"{saida_wav.stem}-orig.wav"
    subprocess.run([ff, "-v", "error", "-y", *corte, "-i", str(entrada), "-vn", "-ac", "2", "-ar", "48000",
                    "-c:a", "pcm_s24le", str(base)], check=True)
    medida, _ = qualidade._ebur128(base)
    ganho = alvo - (medida["I"] if medida["I"] is not None else alvo)
    i_out = None
    for _ in range(4):
        ln = (f"volume={ganho:.2f}dB,aresample=192000,"
              f"alimiter=limit={10 ** (teto_db / 20):.4f}:attack=1:release=60:level=false,aresample=48000")
        subprocess.run([ff, "-v", "error", "-y", "-i", str(base), "-af", ln, "-c:a", "pcm_s24le", str(saida_wav)],
                       check=True)
        i_out = qualidade._ebur128(saida_wav)[0]["I"]
        if i_out is None or abs(i_out - alvo) <= 0.4:
            break
        ganho += alvo - i_out
    base.unlink(missing_ok=True)
    return i_out


def aplicar_marca(limpo: Path, saida: Path, x: int, y: int, l: int, fps: int = 60, teto_db: float = -2.5):
    ff = bin_path("ffmpeg")
    # Ganho LINEAR medido (não o loudnorm: com LRA de entrada > alvo ele cai no modo dinâmico e estoura nos
    # primeiros ms — medido: +2,7 dBTP). Depois, limitador de pico com sobreamostragem 4× (≈ pico real) a −2,5 dB.
    audio = TEMP / f"{Path(saida).stem}-audio.wav"
    normalizar_audio(Path(limpo), audio, teto_db=teto_db)
    # overlay sem enable/fade → presente em todo quadro; eof_action=repeat garante a marca até o último quadro
    subprocess.run([ff, "-v", "error", "-i", str(limpo), "-i", str(audio), "-loop", "1", "-i", str(marca_para(l)),
                    "-filter_complex",
                    f"[2:v]scale={l}:-1:flags=lanczos,format=rgba[m];"
                    f"[0:v]scale=out_range=tv,format=yuv420p[b];"
                    f"[b][m]overlay={x}:{y}:format=auto:shortest=1:eof_action=repeat,format=yuv420p[v]",
                    "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-color_range", "tv", "-crf", "16", "-preset", "slow", "-r", str(fps),
                    "-ar", "48000", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(saida)],
                   check=True)
    audio.unlink(missing_ok=True)


def entregar(saida: Path, dados_json: Path | None = None, composicao: str | None = None, limpo: Path | None = None,
             legendas: bool = True, outros: list[Path] = (), concorrencia: int | None = None) -> dict:
    saida = Path(saida)
    if saida.exists():
        raise SystemExit(f"já existe, não sobrescrevo: {saida}")
    if not (composicao or limpo):
        raise SystemExit("informe --composicao (render no Remotion) ou --limpo (render limpo já feito)")
    if limpo is None:
        limpo = render_limpo(composicao, concorrencia)
    info = qualidade.sonda(limpo)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    x, y, l = qualidade.posicao_marca(v["width"], v["height"])

    pre = marca_check.verificar(limpo, x, y, l, fps_amostra=5)
    if pre["opacidade_mediana"] > 0.3:
        raise SystemExit(f"BLOQUEADO: o render limpo já tem marca (mediana {pre['opacidade_mediana']:.2f}) → "
                         "sairia duplicada. Renderize sem a marca.")

    TEMP.mkdir(parents=True, exist_ok=True)
    tmp = TEMP / saida.name
    if tmp.exists():
        tmp.unlink()  # sobra de tentativa anterior dentro do cache (nunca um arquivo do usuário)
    aplicar_marca(limpo, tmp, x, y, l)
    # Fala já estourada na fonte (onda cortada) faz o AAC passar do pico mesmo com limitador (medido +0,5 dBTP no
    # Pé Grande): mede o arquivo final e, se passar de −1 dBTP, refaz com teto mais baixo (até 3 tentativas).
    teto = -2.5
    for _ in range(3):
        pico = qualidade.checar_audio(tmp)[0].get("pico_real_dbtp")
        if pico is None or pico <= -1.2:
            break
        teto -= (pico + 1.4)
        print(f"pico real {pico:+.1f} dBTP > −1 → refazendo com teto {teto:.1f} dB")
        tmp.unlink()
        aplicar_marca(limpo, tmp, x, y, l, teto_db=teto)

    rel = qualidade.controlar(tmp, dados_json, legendas, outros, (x, y, l))
    rel.update({"limpo": str(limpo), "saida": str(saida)})
    QC_DIR.mkdir(parents=True, exist_ok=True)
    qc = QC_DIR / f"{saida.stem}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    qc.write_text(json.dumps(rel, ensure_ascii=False, indent=2, default=_json_np))
    print(qualidade.resumo(rel))
    print(f"relatório: {qc}")
    if not rel["aprovado"]:
        REPROVADOS.mkdir(parents=True, exist_ok=True)
        dest = REPROVADOS / saida.name
        shutil.move(tmp, dest if not dest.exists() else REPROVADOS / f"{saida.stem}-{int(time.time())}{saida.suffix}")
        raise SystemExit(f"ENTREGA BLOQUEADA: reprovado em {', '.join(rel['reprovados'])}")
    saida.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(tmp, saida)
    return rel


def main(argv=None):
    ap = argparse.ArgumentParser(description="Entrega final CLIPØ: marca única (FFmpeg) + controle de qualidade")
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--dados", type=Path)
    ap.add_argument("--composicao")
    ap.add_argument("--limpo", type=Path)
    ap.add_argument("--outros", type=Path, nargs="*", default=[])
    ap.add_argument("--sem-legendas", action="store_true")
    ap.add_argument("--concorrencia", type=int)
    a = ap.parse_args(argv)
    entregar(a.saida, a.dados, a.composicao, a.limpo, not a.sem_legendas, a.outros, a.concorrencia)


if __name__ == "__main__":
    main()
