"""Sinais VISUAIS extras para o motor de histórias (EXPERIMENTAL — não usado pelo v4).

Uma decodificação por vídeo, 1 quadro/s em 160×90 (≈ 170 s para 30 min de VP9 1440p; ~200 MB de RAM).
Por segundo, só na região do JOGO (a caixa da webcam é mascarada):
  • novidade   — distância do histograma de cor (HSV) para a média dos 10 s anteriores: "a cena mudou"
                 (morte, lugar novo, cutscene, menu, ragdoll, explosão);
  • saturacao  — saturação média (telas de morte/flashback costumam dessaturar);
  • brilho     — brilho médio.
E na caixa da WEBCAM (se conhecida), a partir da varredura existente (grade 8×8, 4 fps):
  • cam_mov    — movimento do streamer (reação corporal), relativo à mediana dos 120 s em volta.
Cache: `.clipo/cache/<slug>.historias-visual-v1.npz` (arquivo novo; regenerável).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from .audio_signals import rolling_median
from .config import CACHE_DIR, bin_path

W, H = 160, 90
VERSAO = "v1"


def _hist(hsv: np.ndarray, mask: np.ndarray) -> np.ndarray:
    h = (hsv[..., 0][mask].astype(int) * 12 // 180).clip(0, 11)
    s = (hsv[..., 1][mask].astype(int) * 4 // 256).clip(0, 3)
    hist = np.bincount(h * 4 + s, minlength=48).astype(np.float32)
    return hist / max(1.0, hist.sum())


def _mascara(cam: list[float] | None) -> np.ndarray:
    m = np.ones((H, W), bool)
    if cam:
        x, y, w, h = cam
        m[int(y * H):int(np.ceil((y + h) * H)), int(x * W):int(np.ceil((x + w) * W))] = False
    return m


def extrair(path: str | Path, n: int, slug: str, cam: list[float] | None = None) -> dict:
    """Sinais por segundo (listas de tamanho n). Usa o cache se existir."""
    cache = Path(CACHE_DIR) / f"{slug}.historias-visual-{VERSAO}.npz"
    if cache.exists():
        z = np.load(cache)
        if int(z["n"]) == n and np.allclose(z["cam"], np.asarray(cam or [-1, -1, -1, -1], float)):
            return {k: z[k] for k in ("novidade", "saturacao", "brilho")}
    import cv2

    proc = subprocess.Popen([bin_path("ffmpeg"), "-v", "error", "-i", str(path), "-t", str(n), "-vf",
                             f"fps=1,scale={W}:{H}", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            stdout=subprocess.PIPE)
    mask = _mascara(cam)
    hists, sat, bri = [], [], []
    while True:
        raw = proc.stdout.read(W * H * 3)
        if len(raw) < W * H * 3:
            break
        rgb = np.frombuffer(raw, np.uint8).reshape(H, W, 3)
        hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)
        hists.append(_hist(hsv, mask))
        sat.append(float(hsv[..., 1][mask].mean()))
        bri.append(float(hsv[..., 2][mask].mean()))
    proc.wait()
    k = len(hists)
    nov = np.zeros(n, np.float32)
    for t in range(1, min(k, n)):
        ref = np.mean(hists[max(0, t - 10):t], axis=0)
        nov[t] = 0.5 * float(np.abs(hists[t] - ref).sum())          # distância L1/2 ∈ [0, 1]
    pad = lambda x: np.pad(np.asarray(x, np.float32)[:n], (0, max(0, n - len(x))), mode="edge" if len(x) else "constant")
    out = {"novidade": nov, "saturacao": pad(sat), "brilho": pad(bri)}
    np.savez_compressed(cache, n=n, cam=np.asarray(cam or [-1, -1, -1, -1], float), **out)
    return out


def cam_movimento(scan_npz: str | Path, n: int, cam: list[float] | None) -> np.ndarray:
    """Movimento na caixa da webcam (grade 8×8 da varredura existente), relativo à vizinhança de 120 s."""
    if not cam or not Path(scan_npz).exists():
        return np.zeros(n, np.float32)
    z = np.load(scan_npz, allow_pickle=True)
    gm, fps = z["grid_motion"], float(z["fps"])
    x, y, w, h = cam
    cols = slice(int(x * 8), max(int(x * 8) + 1, int(np.ceil((x + w) * 8))))
    rows = slice(int(y * 8), max(int(y * 8) + 1, int(np.ceil((y + h) * 8))))
    m = gm[:, rows, cols].mean(axis=(1, 2)) if len(gm) else np.zeros(0)
    out = np.zeros(n, np.float32)
    for s in range(n):
        a, b = int(s * fps), int((s + 1) * fps)
        if a < len(m):
            out[s] = m[a:b].mean()
    return out / (rolling_median(out, 120) + 0.5)
