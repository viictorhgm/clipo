"""Verificação automática da marca d'água em vídeos renderizados (só leitura).

Mede, quadro a quadro, se a marca oficial está presente na posição esperada e com opacidade constante.
Modelo: na região da marca, pixel = a·logo + (1-a)·fundo. Nos pixels onde o PNG é opaco, a diferença entre o
quadro e o logo cai para ~0 quando a marca está inteira (a=1). Estimamos a "opacidade efetiva" comparando o erro
nos pixels do logo com o erro de um quadro sem marca (fundo vizinho), o que dispensa conhecer o fundo.

Uso:  python -m clipo.marca_check video.mp4 --x 415 --y 753 --largura 250 [--fps-amostra 10]
"""
from __future__ import annotations

import argparse
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from .config import ROOT

MARCA = ROOT / "05_Identidade/marca-dagua.png"


def carregar_logo(largura: int, recortar: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """Logo redimensionado (RGB float, alfa 0–1). O PNG oficial só é lido.
    recortar=True: tira as margens transparentes antes (como o renderizador clássico, clipo.render)."""
    im = Image.open(MARCA).convert("RGBA")
    if recortar:
        a = np.asarray(im)[..., 3]
        ys, xs = np.where(a > 20)
        im = im.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    alt = round(im.height * largura / im.width)
    im = im.resize((largura, alt), Image.LANCZOS)
    a = np.asarray(im).astype(np.float32)
    return a[..., :3], a[..., 3] / 255.0


@dataclass
class Medida:
    t: float
    opacidade: float      # 0 = ausente, 1 = marca inteira
    erro: float           # erro médio (0–255) nos pixels opacos do logo


def medir_quadro(quadro: np.ndarray, logo: np.ndarray, alfa: np.ndarray, x: int, y: int,
                 opacidade: float = 1.0) -> tuple[float, float]:
    h, w = alfa.shape
    roi = quadro[y:y + h, x:x + w].astype(np.float32)
    m = alfa > 0.85
    if roi.shape[:2] != (h, w) or m.sum() < 50:
        return 0.0, 255.0
    # a = projeção de (roi - fundo) sobre (logo - fundo); fundo estimado pela borda transparente vizinha
    borda = (alfa < 0.02)
    fundo = roi[borda].mean(0) if borda.sum() > 50 else roi[m].mean(0)
    num = ((roi[m] - fundo) * (logo[m] - fundo)).sum()
    den = ((logo[m] - fundo) ** 2).sum() + 1e-6
    a = float(np.clip(num / den, 0, 1.5))
    erro = float(np.abs(roi[m] - logo[m]).mean())
    # quando o logo está inteiro, o erro é pequeno independentemente do fundo → opacidade confiável
    if opacidade >= 0.999 and erro < 30:   # compressão 4:2:0 borra o rosa saturado (medido: 14–20 com a marca inteira)
        a = max(a, 1.0 - erro / 255)
    return min(a / opacidade, 1.0), erro      # 1,0 = marca presente com a opacidade de projeto


def ler_quadros(video: Path, fps_amostra: float | None):
    sonda = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
         "-of", "json", str(video)], capture_output=True, text=True, check=True).stdout)["streams"][0]
    W, H = sonda["width"], sonda["height"]
    n, d = sonda["r_frame_rate"].split("/")
    fps = float(n) / float(d)
    vf = [] if fps_amostra is None else ["-vf", f"fps={fps_amostra}"]
    passo = 1 / (fps_amostra or fps)
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), *vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         stdout=subprocess.PIPE)
    i = 0
    while True:
        buf = p.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        yield i * passo, np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        i += 1
    p.wait()


def verificar(video: Path, x: int, y: int, largura: int, fps_amostra: float | None = 10,
              minimo: float = 0.9, variacao_max: float = 0.08, recortar: bool = False, opacidade: float = 1.0) -> dict:
    """opacidade = opacidade de PROJETO da marca (clássico: 0,85); as medidas saem normalizadas por ela."""
    logo, alfa = carregar_logo(largura, recortar)
    medidas = [Medida(t, *medir_quadro(q, logo, alfa, x, y, opacidade)) for t, q in ler_quadros(video, fps_amostra)]
    ops = np.array([m.opacidade for m in medidas])
    falhas = [m for m in medidas if m.opacidade < minimo]
    return {
        "video": str(video), "quadros": len(medidas), "posicao": [x, y, largura],
        "opacidade_min": float(ops.min()) if len(ops) else 0.0,
        "opacidade_mediana": float(np.median(ops)) if len(ops) else 0.0,
        "variacao": float(ops.max() - ops.min()) if len(ops) else 0.0,
        "quadros_com_falha": len(falhas),
        "falhas_exemplo": [{"t": round(m.t, 3), "opacidade": round(m.opacidade, 3), "erro": round(m.erro, 1)}
                           for m in falhas[:15]],
        "aprovado": bool(len(ops) and not falhas and (ops.max() - ops.min()) <= variacao_max),
        "serie": [[round(m.t, 3), round(m.opacidade, 3)] for m in medidas],
    }


def procurar_duplicada(video: Path, x: int, y: int, largura: int, fps_amostra: float = 2,
                       limiar: float = 0.93, escalas=(0.6, 1.0, 1.6), min_quadros: int = 3, recortar: bool = False) -> dict:
    """Procura uma SEGUNDA marca fora da posição esperada (ex.: logo desenhado pelo editor E pelo FFmpeg em lugares
    diferentes, ou em outro tamanho). Casamento de modelo com máscara do alfa, em quadros reduzidos à metade."""
    import cv2
    achados = []
    modelos = []
    for e in escalas:
        lg, al = carregar_logo(max(24, round(largura * e / 2)), recortar)
        modelos.append((e, cv2.cvtColor(lg.astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32),
                        (al > 0.5).astype(np.float32)))
    for t, q in ler_quadros(video, fps_amostra):
        g = cv2.cvtColor(cv2.resize(q, (q.shape[1] // 2, q.shape[0] // 2), interpolation=cv2.INTER_AREA),
                         cv2.COLOR_RGB2GRAY).astype(np.float32)
        for e, lg, m in modelos:
            if lg.shape[0] >= g.shape[0] or lg.shape[1] >= g.shape[1]:
                continue
            r = cv2.matchTemplate(g, lg, cv2.TM_CCORR_NORMED, mask=m)
            r = np.nan_to_num(r, nan=0, posinf=0, neginf=0)
            # apaga a vizinhança da marca esperada (só vale para a escala 1)
            if e == 1.0:
                y0, x0 = y // 2, x // 2
                r[max(0, y0 - 12):y0 + 13, max(0, x0 - 12):x0 + 13] = 0
            _, mx_, _, loc = cv2.minMaxLoc(r)
            # o CCORR normalizado é alto em áreas lisas; exige também contraste parecido com o do logo
            if mx_ >= limiar:
                py, px = loc[1], loc[0]
                roi = g[py:py + lg.shape[0], px:px + lg.shape[1]]
                corr = np.corrcoef(roi[m > 0].ravel(), lg[m > 0].ravel())[0, 1] if roi[m > 0].std() > 3 else 0.0
                if corr >= 0.85:
                    achados.append({"t": round(t, 2), "escala": e, "x": px * 2, "y": py * 2, "corr": round(float(corr), 3)})
    # uma marca duplicada de verdade fica PARADA: exige o mesmo lugar/escala em ≥ min_quadros amostras
    # (um acerto isolado é textura do jogo — medido: prateleira de tintas num quadro da prévia A)
    grupos = []
    for a in achados:
        g = next((g for g in grupos if g[0]["escala"] == a["escala"] and abs(g[0]["x"] - a["x"]) <= 20
                  and abs(g[0]["y"] - a["y"]) <= 20), None)
        (g.append(a) if g else grupos.append([a]))
    persistentes = [g for g in grupos if len(g) >= min_quadros]
    return {"quadros_amostrados_fps": fps_amostra, "ocorrencias": [g[0] | {"amostras": len(g)} for g in grupos][:20],
            "duplicada": bool(persistentes)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Verifica a marca d'água CLIPØ quadro a quadro")
    ap.add_argument("video", type=Path)
    ap.add_argument("--x", type=int, required=True)
    ap.add_argument("--y", type=int, required=True)
    ap.add_argument("--largura", type=int, required=True)
    ap.add_argument("--fps-amostra", type=float, default=10, help="0 = todos os quadros")
    a = ap.parse_args(argv)
    r = verificar(a.video, a.x, a.y, a.largura, None if a.fps_amostra == 0 else a.fps_amostra)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    raise SystemExit(0 if r["aprovado"] else 1)


if __name__ == "__main__":
    main()
