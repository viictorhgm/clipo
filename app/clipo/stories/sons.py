"""CLIPØ Stories — trilha e efeitos sonoros SINTETIZADOS aqui (sem amostras de terceiros → sem problema de licença).

Tudo determinístico (semente fixa), 48 kHz estéreo, 24 bits. Gera em <pasta>/sons/:
  trilha-misterio.wav   pad grave em lá menor com "ar" filtrado e pulso lento (fica BAIXO, só nas pontes)
  whoosh.wav            varredura de ruído (entrada de rótulo/episódio)
  impacto.wav           batida grave com queda de afinação (título)
  placar.wav            batida + acorde brilhante curto (placar final)
  congela.wav           "parada de fita" (congelamento)
Uso: python -m clipo.stories.sons <pasta_saida> [duracao_trilha_s]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt

SR = 48000
RNG = np.random.default_rng(20261209)


def _t(dur: float) -> np.ndarray:
    return np.arange(int(dur * SR)) / SR


def _bp(x, lo, hi, ordem=2):
    return sosfilt(butter(ordem, [lo, hi], btype="band", fs=SR, output="sos"), x)


def _lp(x, fc, ordem=2):
    return sosfilt(butter(ordem, fc, btype="low", fs=SR, output="sos"), x)


def _norm(x, pico_db=-3.0):
    return x / (np.abs(x).max() + 1e-9) * 10 ** (pico_db / 20)


def _estereo(m, larg=0.004):
    d = int(larg * SR)
    return np.stack([m, np.r_[np.zeros(d), m[:-d]]], 1)


def trilha(dur: float) -> np.ndarray:
    t = _t(dur)
    notas = [110.0, 164.81, 220.0, 261.63, 392.0]          # lá menor com 9ª (A2 E3 A3 C4 G4)
    pad = np.zeros_like(t)
    for i, f in enumerate(notas):
        for det in (-0.12, 0.0, 0.11):                       # leve desafinação = largura
            ph = RNG.uniform(0, 2 * np.pi)
            tri = 2 / np.pi * np.arcsin(np.sin(2 * np.pi * (f * (1 + det / 100)) * t + ph))
            pad += tri * (0.55 if i < 2 else 0.32)
    pad *= 0.75 + 0.25 * np.sin(2 * np.pi * 0.07 * t)        # respiração lenta
    pad = _lp(pad, 1400)
    ar = _bp(RNG.standard_normal(len(t)), 900, 3800) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.05 * t + 1.3))
    pulso = np.sin(2 * np.pi * 55 * t) * np.exp(-((t % (60 / 68)) / 0.12)) * 0.9  # batida grave a 68 bpm
    m = pad + 0.10 * ar + 0.6 * pulso
    fade = np.minimum(1, np.minimum(t / 1.5, (dur - t) / 1.5))
    return _estereo(_norm(m * fade, -6.0))


def whoosh() -> np.ndarray:
    d = 0.55
    t = _t(d)
    n = RNG.standard_normal(len(t))
    out = np.zeros_like(t)
    passo = 1024
    for k in range(0, len(t), passo):                         # varredura 350 → 4200 Hz
        fc = 350 * (12 ** (k / len(t)))
        seg = n[max(0, k - 2048):k + passo]
        out[k:k + passo] = _bp(seg, fc * 0.7, min(fc * 1.4, 20000))[-len(out[k:k + passo]):]
    env = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 1.5
    return _estereo(_norm(out * env, -6.0), 0.006)


def impacto() -> np.ndarray:
    d = 1.1
    t = _t(d)
    f = 70 * np.exp(-t * 3.2) + 38
    corpo = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3.0)
    estalo = _bp(RNG.standard_normal(len(t)), 120, 2500) * np.exp(-t * 28)
    return _estereo(_norm(corpo + 0.45 * estalo, -2.0))


def placar() -> np.ndarray:
    d = 1.3
    t = _t(d)
    imp = impacto()[:, 0]
    base = np.r_[imp, np.zeros(max(0, len(t) - len(imp)))][: len(t)] * 0.8
    acorde = sum(np.sin(2 * np.pi * f * t) for f in (523.25, 659.25, 783.99)) * np.exp(-t * 3.5) * 0.35
    return _estereo(_norm(base + acorde, -2.0))


def congela() -> np.ndarray:
    d = 0.6
    t = _t(d)
    f = 240 * np.exp(-t * 4.5)
    tom = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.4
    return _estereo(_norm(_lp(tom, 1800) * np.exp(-t * 3.5), -8.0))


def riser(d: float = 2.0) -> np.ndarray:
    """Tensão crescente (ruído filtrado + tom subindo) que termina num corte seco — antes de um desastre."""
    t = _t(d)
    f = 180 * (4 ** (t / d))
    tom = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.35
    ar = _bp(RNG.standard_normal(len(t)), 600, 6000) * 0.6
    env = (t / d) ** 2.2
    return _estereo(_norm((tom + ar) * env, -4.0))


def gerar(pasta: Path, dur_trilha: float = 110.0) -> dict:
    pasta = Path(pasta) / "sons"
    pasta.mkdir(parents=True, exist_ok=True)
    feitos = {}
    for nome, fn in (("trilha-misterio", lambda: trilha(dur_trilha)), ("whoosh", whoosh), ("impacto", impacto),
                     ("placar", placar), ("congela", congela), ("riser", riser)):
        arq = pasta / f"{nome}.wav"
        if not arq.exists():
            sf.write(arq, fn(), SR, subtype="PCM_24")
        feitos[nome] = arq
    return feitos


if __name__ == "__main__":
    print(gerar(Path(sys.argv[1]), float(sys.argv[2]) if len(sys.argv) > 2 else 110.0))
