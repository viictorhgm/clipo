"""Sinais de áudio por segundo: volume relativo, gritos, risadas, sustos, silêncio.

Tudo é medido em relação ao "normal" do próprio streamer (mediana móvel), então
funciona tanto para quem fala baixo quanto para quem grita o tempo todo.
Processa em blocos para manter o uso de memória baixo em lives longas.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

SR = 16000
HOP = 800          # 50 ms -> 20 quadros por segundo
WIN = 2048
FPS = SR // HOP    # 20
CHUNK_S = 300      # processa 5 min por vez
SILENCIO_DB = -40.0


def squash(x, center: float, scale: float):
    return 1.0 / (1.0 + np.exp(-(np.asarray(x, float) - center) / scale))


def rolling_median(x: np.ndarray, win: int) -> np.ndarray:
    """Mediana móvel (janela centrada) — calculada a cada 5 s e interpolada, para ser barata."""
    n = len(x)
    if n == 0:
        return x
    step = 5
    idx = np.arange(0, n, step)
    half = win // 2
    vals = np.array([np.median(x[max(0, i - half): i + half + 1]) for i in idx])
    return np.interp(np.arange(n), idx, vals)


def rolling_median_active(x: np.ndarray, active: np.ndarray, win: int) -> np.ndarray:
    """Mediana móvel usando só os segundos "ativos" (com som). Assim, minutos de silêncio
    não puxam o "normal" para baixo e fala comum não vira "grito de +40 dB"."""
    n = len(x)
    if n == 0 or not active.any():
        return rolling_median(x, win)
    fallback = float(np.median(x[active]))
    step = 5
    idx = np.arange(0, n, step)
    half = win // 2
    vals = []
    for i in idx:
        sl = slice(max(0, i - half), i + half + 1)
        xs = x[sl][active[sl]]
        vals.append(float(np.median(xs)) if len(xs) >= 5 else fallback)
    return np.interp(np.arange(n), idx, np.array(vals))


def _frame_features(y: np.ndarray):
    import librosa

    rms = librosa.feature.rms(y=y, frame_length=WIN, hop_length=HOP, center=True)[0]
    db = 20 * np.log10(rms + 1e-6)
    cent = librosa.feature.spectral_centroid(y=y, sr=SR, n_fft=WIN, hop_length=HOP)[0]
    onset = librosa.onset.onset_strength(y=y, sr=SR, hop_length=HOP)
    f0 = librosa.yin(y, fmin=80, fmax=1000, sr=SR, frame_length=WIN, hop_length=HOP)
    n = min(len(db), len(cent), len(onset), len(f0))
    return db[:n], cent[:n], onset[:n], f0[:n]


def _laugh_ratio(db_frames: np.ndarray) -> float:
    """Risada = rajadas rítmicas de energia (ha-ha-ha) a ~3–8 por segundo.
    Mede a fração da modulação do envelope nessa faixa."""
    if len(db_frames) < FPS:
        return 0.0
    env = db_frames - db_frames.mean()
    spec = np.abs(np.fft.rfft(env * np.hanning(len(env)))) ** 2
    freqs = np.fft.rfftfreq(len(env), d=1.0 / FPS)
    band = spec[(freqs >= 3) & (freqs <= 8)].sum()
    total = spec[(freqs >= 0.5)].sum() + 1e-9
    return float(band / total)


def analyze_audio(wav: Path, n_seconds: int, fala: np.ndarray | None = None) -> dict:
    """`fala`: fração de cada segundo coberta por palavras transcritas (0–1). Risada de
    verdade quase nunca vira palavra no Whisper; fala comum tem o mesmo ritmo de sílabas
    (3–8 Hz) que o "ha-ha-ha", então segundos cheios de palavras não contam como risada."""
    import soundfile as sf

    db_all, cent_all, onset_all, f0_all = [], [], [], []
    with sf.SoundFile(str(wav)) as f:
        assert f.samplerate == SR, "áudio deve estar em 16 kHz"
        while True:
            y = f.read(CHUNK_S * SR, dtype="float32")
            if len(y) == 0:
                break
            db, cent, onset, f0 = _frame_features(y)
            db_all.append(db); cent_all.append(cent); onset_all.append(onset); f0_all.append(f0)
    db = np.concatenate(db_all) if db_all else np.zeros(0)
    cent = np.concatenate(cent_all) if cent_all else np.zeros(0)
    onset = np.concatenate(onset_all) if onset_all else np.zeros(0)
    f0 = np.concatenate(f0_all) if f0_all else np.zeros(0)

    N = n_seconds
    per = {k: np.zeros(N) for k in ("loud_db", "pitch", "centroid", "onset", "laugh")}
    for s in range(N):
        a, b = s * FPS, (s + 1) * FPS
        if a >= len(db):
            per["loud_db"][s] = -80
            continue
        seg = db[a:b]
        top = np.sort(seg)[-max(1, len(seg) // 3):]
        per["loud_db"][s] = top.mean()
        voiced = seg > (seg.max() - 12)
        per["pitch"][s] = np.median(f0[a:b][voiced]) if voiced.any() else 0
        per["centroid"][s] = cent[a:b].mean()
        per["onset"][s] = onset[a:b].max()
        w0, w1 = max(0, a - FPS // 2), min(len(db), b + FPS // 2)
        per["laugh"][s] = _laugh_ratio(db[w0:w1])

    # segundos com som de verdade: acima de -40 dB (silêncio digital/ambiente fica ~-55 a -60).
    # Limite fixo de propósito: em vídeos com som o tempo todo, todos contam e o "normal" é a mediana.
    ativo = per["loud_db"] > SILENCIO_DB
    base = rolling_median_active(per["loud_db"], ativo, 120)
    loud_rel = per["loud_db"] - base                        # dB acima do normal
    speech = per["loud_db"] > (base - 10)
    pitch_med = np.median(per["pitch"][speech & (per["pitch"] > 0)]) if (speech & (per["pitch"] > 0)).any() else 180
    pitch_rel = np.where(per["pitch"] > 0, per["pitch"] / pitch_med, 1.0)
    cent_med = np.median(per["centroid"][speech]) if speech.any() else 1500
    cent_rel = per["centroid"] / (cent_med + 1e-6)
    onset_n = per["onset"] / (np.percentile(per["onset"], 95) + 1e-6)
    jump = np.zeros(N)
    for s in range(N):
        prev = per["loud_db"][max(0, s - 3): s]
        if len(prev):
            jump[s] = per["loud_db"][s] - prev.mean()

    energia = squash(loud_rel, 6, 2.0)
    grito = energia * squash(pitch_rel, 1.3, 0.12) * squash(cent_rel, 1.15, 0.12)
    cobertura = np.zeros(N) if fala is None else np.clip(np.asarray(fala, float)[:N], 0, 1)
    if len(cobertura) < N:
        cobertura = np.pad(cobertura, (0, N - len(cobertura)))
    sem_palavras = 1 - np.clip(cobertura * 1.4, 0, 1)
    risada = squash(per["laugh"], 0.45, 0.06) * squash(loud_rel, -2, 2.0) * sem_palavras
    susto = squash(jump, 12, 2.5) * squash(onset_n, 0.9, 0.15)
    silencio = (per["loud_db"] < base - 15).astype(float)

    return {
        "loud_db": per["loud_db"].round(2).tolist(),
        "loud_rel": loud_rel.round(2).tolist(),
        "pitch_rel": np.round(pitch_rel, 3).tolist(),
        "energia": energia.round(3).tolist(),
        "grito": grito.round(3).tolist(),
        "risada": risada.round(3).tolist(),
        "susto": susto.round(3).tolist(),
        "silencio": silencio.tolist(),
    }
