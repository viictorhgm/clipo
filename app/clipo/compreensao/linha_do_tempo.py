"""Linha do tempo multimodal de um vídeo (EXPERIMENTAL, isolado; o motor v4 não usa).

Uma decodificação por vídeo (2 quadros/s, 640×360, software — VP9 1440p: ~105 s por 30 min) e, por passo de 0,5 s:
  emb       significado visual do JOGO (CLIP 512-d, webcam mascarada)            → o que está na tela
  conc      probabilidade de cada conceito visual (conceitos.py)                 → "moto", "mergulho", "celular"…
  jogo_mov  movimento no jogo (diferença entre quadros, cinza 64×36, sem a webcam)
  cam_mov   movimento na caixa da webcam (reação corporal)
  brilho    brilho médio do jogo
  rms       volume do áudio (dB)
  ataque    força de ataque sonoro (spectral flux: impacto, tiro, batida, grito)
Cache: .clipo/cache/compreensao/<slug>.npz (regenerável; nunca toca o vídeo).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from ..config import CACHE_DIR, bin_path
from . import visao

PASSO = 0.5          # s
W, H = 640, 360
VERSAO = 1
DIR = Path(CACHE_DIR) / "compreensao"


def _audio(video: Path, n: int) -> tuple[np.ndarray, np.ndarray]:
    import librosa
    sr = 16000
    raw = subprocess.run([bin_path("ffmpeg"), "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    y = np.frombuffer(raw, np.float32)
    hop = int(sr * PASSO)
    m = min(n, len(y) // hop)
    blocos = y[:m * hop].reshape(m, hop)
    rms = 20 * np.log10(np.sqrt((blocos ** 2).mean(1)) + 1e-5)
    on = librosa.onset.onset_strength(y=y[:m * hop], sr=sr, hop_length=512)
    por = (hop // 512)
    ataque = on[: m * por].reshape(m, por).max(1) if len(on) >= m * por else np.zeros(m)
    pad = lambda a: np.pad(a, (0, n - len(a)), constant_values=a.min() if len(a) else 0)  # noqa: E731
    return pad(rms).astype(np.float32), pad(ataque).astype(np.float32)


def extrair(video: str | Path, slug: str, cam: list[float] | None = None, log=print) -> dict:
    DIR.mkdir(parents=True, exist_ok=True)
    cache = DIR / f"{slug}.v{VERSAO}.npz"
    if cache.exists():
        return dict(np.load(cache))
    video = Path(video)
    p = subprocess.Popen([bin_path("ffmpeg"), "-v", "error", "-i", str(video), "-vf", f"fps={1 / PASSO},scale={W}:{H}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    mascara = np.ones((36, 64), bool)
    cx = None
    if cam:
        x, y, w, h = cam
        mascara[int(y * 36):int(np.ceil((y + h) * 36)), int(x * 64):int(np.ceil((x + w) * 64))] = False
        cx = (int(y * H), int((y + h) * H), int(x * W), int((x + w) * W))
    embs, jm, cm, br, lote = [], [], [], [], []
    ant_j = ant_c = None
    i = 0
    while True:
        buf = p.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        q = np.frombuffer(buf, np.uint8).reshape(H, W, 3)
        g = q.reshape(36, 10, 64, 10, 3).mean((1, 3, 4))
        jm.append(float(np.abs(g - ant_j)[mascara].mean()) if ant_j is not None else 0.0)
        br.append(float(g[mascara].mean()))
        ant_j = g
        if cx:
            c = q[cx[0]:cx[1], cx[2]:cx[3]].astype(np.float32).mean(2)[::4, ::4]
            cm.append(float(np.abs(c - ant_c).mean()) if ant_c is not None else 0.0)
            ant_c = c
        lote.append(visao.preparar(q, cam))
        if len(lote) == 64:
            embs.append(visao.embed_imagens(np.stack(lote))); lote = []
        i += 1
        if i % 1200 == 0:
            log(f"  {slug}: {i * PASSO / 60:.0f} min")
    p.wait()
    if lote:
        embs.append(visao.embed_imagens(np.stack(lote)))
    emb = np.concatenate(embs) if embs else np.zeros((0, 512), np.float32)
    n = len(emb)
    rms, ataque = _audio(video, n)
    d = {"t": np.arange(n) * PASSO, "emb": emb.astype(np.float16), "conc": visao.conceitos(emb).astype(np.float16),
         "jogo_mov": np.array(jm, np.float32), "cam_mov": np.array(cm if cm else [0.0] * n, np.float32),
         "brilho": np.array(br, np.float32), "rms": rms, "ataque": ataque,
         "cam": np.asarray(cam or [-1, -1, -1, -1], np.float32)}
    np.savez_compressed(cache, **d)
    return d
