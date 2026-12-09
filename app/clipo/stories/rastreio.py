"""CLIPØ Stories — rastreio DINÂMICO da webcam pelo rosto (para fontes cujo editor original dá zoom/move a webcam).

Procura o rosto só dentro de uma região de busca (a área onde a webcam fica — nunca o jogo inteiro, para não pegar
rosto de personagem), a 6 amostras/s; mantém o rosto mais próximo do anterior; suaviza (mediana + média móvel) e
devolve quadros-chave [t_rel, x, y, w, h] (frações do quadro da fonte) de uma caixa com proporção 1,5 (faixa da
webcam 1080×720) centrada no rosto, com tamanho proporcional ao rosto — então um zoom do editor original vira só
um enquadramento um pouco mais fechado, sem perder o rosto.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from ..config import bin_path
from ..video_signals import _detect_faces, _face_detector

W_F, H_F = 2560, 1440


def rastrear(fonte: Path, a: float, b: float, regiao: list[int], fps: float = 10.0, k: float = 3.3,
             aspecto: float = 1.5, minimo: float = 460.0) -> list[list[float]]:
    rx, ry, rw, rh = regiao
    p = subprocess.Popen([bin_path("ffmpeg"), "-v", "error", "-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", str(fonte),
                          "-vf", f"fps={fps},crop={rw}:{rh}:{rx}:{ry},format=gray", "-f", "rawvideo", "-"],
                         stdout=subprocess.PIPE)
    front, prof = _face_detector()
    brutos, ultimo, i = [], None, 0
    while True:
        buf = p.stdout.read(rw * rh)
        if len(buf) < rw * rh:
            break
        g = np.frombuffer(buf, np.uint8).reshape(rh, rw)
        faces = [[rx + f[0] * rw, ry + f[1] * rh, f[2] * rw, f[3] * rh] for f in _detect_faces(g, front, prof)]
        faces = [f for f in faces if f[2] >= min(95, minimo / 4)]  # rosto da webcam, não NPC/ruído
        if faces:
            if ultimo is None:
                f = max(faces, key=lambda q: q[2])
            else:
                f = min(faces, key=lambda q: abs(q[0] + q[2] / 2 - ultimo[0]) + abs(q[1] + q[3] / 2 - ultimo[1]))
            cx, cy = f[0] + f[2] / 2, f[1] + f[3] / 2
            if ultimo is None or abs(cx - ultimo[0]) < 260:
                ultimo = (cx, cy, f[2])
                brutos.append((i / fps, cx, cy, f[2]))
        i += 1
    p.wait()
    if not brutos:
        return []
    arr = np.array(brutos)
    # preenche a linha do tempo inteira (instantes sem rosto repetem o último valor) e suaviza
    ts = np.arange(0, b - a + 1e-6, 1 / fps)
    cols = [np.interp(ts, arr[:, 0], arr[:, j]) for j in (1, 2, 3)]
    def suave(v, n=5):
        pad = np.pad(v, (n // 2, n // 2), mode="edge")
        med = np.array([np.median(pad[j:j + n]) for j in range(len(v))])
        return np.convolve(np.pad(med, (2, 2), mode="edge"), np.ones(5) / 5, "valid")
    cx, cy, fw = (suave(c) for c in cols)
    out = []
    for t, x, y, f in zip(ts, cx, cy, fw):
        x0, y0, w, h = caixa_do_rosto(x, y, f, regiao, k, minimo, aspecto)
        out.append([round(float(t), 3), round(x0 / W_F, 5), round(y0 / H_F, 5), round(w / W_F, 5), round(h / H_F, 5)])
    return out


def caixa_do_rosto(x: float, y: float, f: float, regiao: list[int], k: float = 3.3, minimo: float = 460.0,
                   aspecto: float = 1.5) -> tuple[float, float, float, float]:
    """Caixa (px) da faixa da webcam para um rosto de centro (x, y) e largura f: ∝ rosto, ≥ mínimo, NUNCA maior que
    a região (senão o recorte sai da webcam — erro real) e sempre inteira dentro dela; rosto a 58% da altura."""
    rx, ry, rw, rh = regiao
    w = min(rw, rh * aspecto, max(minimo, f * k))
    h = w / aspecto
    x0 = float(np.clip(x - w / 2, rx, rx + rw - w))
    y0 = float(np.clip(y - h * 0.58, ry, ry + rh - h))
    return x0, y0, float(w), float(h)
