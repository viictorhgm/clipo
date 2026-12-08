"""S3 — "quem fala", versão 0 (sem modelos novos).

Problema: o Whisper roda com idioma fixo em português e "traduz" à força os diálogos dos personagens do
jogo (em inglês), com confiança baixa por palavra. Esses trechos eram tratados como fala do streamer.

Estratégia v0, só com o Whisper já instalado:
  • trecho com confiança média ≥ 0,75 → "streamer_provavel" (fala clara em português);
  • trecho suspeito (< 0,75) → o próprio Whisper detecta o idioma daquele pedaço de áudio:
      – idioma ≠ pt → "personagem_provavel" (guarda o texto ORIGINAL, ex.: inglês);
      – pt, mas confiança < 0,5 → "incerto";
      – pt → "streamer_provavel".
Limitações conhecidas: outros jogadores falando português (GTA Online/RP) e personagens dublados em
português não são separados aqui (precisa de assinatura de voz ou de legenda na tela — etapas futuras).
Nada é descartado: diálogos de personagens continuam na transcrição, marcados, e podem ser narrativa.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

import numpy as np

LIMIAR_SUSPEITO = 0.75
LIMIAR_INCERTO = 0.5
MIN_DUR_DETECCAO = 0.6     # trechos muito curtos não dão para detectar idioma

FONTES = ("streamer_provavel", "personagem_provavel", "incerto")


def _confianca(seg: dict) -> float:
    ws = seg.get("words") or []
    return float(np.mean([w.get("p", 1.0) for w in ws])) if ws else 1.0


def detector_whisper(wav: Path, model: str) -> Callable[[float, float], dict]:
    """Detecta idioma (e texto no idioma original) de um pedaço do WAV 16 kHz já extraído."""
    import mlx_whisper
    import soundfile as sf

    audio, sr = sf.read(str(wav), dtype="float32", always_2d=False)

    def detectar(a: float, b: float) -> dict:
        i0, i1 = max(0, int((a - 0.1) * sr)), min(len(audio), int((b + 0.1) * sr))
        r = mlx_whisper.transcribe(audio[i0:i1], path_or_hf_repo=model, language=None, verbose=None,
                                   condition_on_previous_text=False, word_timestamps=False)
        return {"lingua": r.get("language") or "?", "texto": (r.get("text") or "").strip()}

    return detectar


def classificar(transcript: dict, detectar: Callable[[float, float], dict] | None,
                cache_path: Path | None = None) -> dict:
    """Devolve uma CÓPIA da transcrição com, em cada segmento: fonte, confianca, lingua e,
    quando o idioma não é português, texto_original. A transcrição em cache não é alterada."""
    cache = json.loads(cache_path.read_text()) if cache_path and cache_path.exists() else {}
    novo = json.loads(json.dumps(transcript))
    detectados = 0
    for seg in novo.get("segmentos", []):
        p = _confianca(seg)
        seg["confianca"] = round(p, 3)
        seg["lingua"] = "pt"
        if p >= LIMIAR_SUSPEITO:
            seg["fonte"] = "streamer_provavel"
            continue
        info = None
        if detectar is not None and seg["end"] - seg["start"] >= MIN_DUR_DETECCAO:
            key = f"{seg['start']:.2f}-{seg['end']:.2f}"
            if key not in cache:
                cache[key] = detectar(seg["start"], seg["end"])
                detectados += 1
            info = cache[key]
        if info and info.get("lingua") not in (None, "?", "pt"):
            seg["fonte"] = "personagem_provavel"
            seg["lingua"] = info["lingua"]
            seg["texto_original"] = info.get("texto", "")
        else:
            seg["fonte"] = "incerto" if p < LIMIAR_INCERTO else "streamer_provavel"
    if cache_path and detectados:
        cache_path.write_text(json.dumps(cache, ensure_ascii=False))
    novo["fontes_resumo"] = resumo(novo)
    return novo


def resumo(transcript: dict) -> dict:
    tot = {f: 0.0 for f in FONTES}
    for s in transcript.get("segmentos", []):
        tot[s.get("fonte", "streamer_provavel")] += s["end"] - s["start"]
    soma = sum(tot.values()) or 1.0
    return {f: {"segundos": round(v, 1), "fracao": round(v / soma, 3)} for f, v in tot.items()}


def fonte_em(transcript: dict, t: float) -> str:
    for s in transcript.get("segmentos", []):
        if s["start"] - 0.05 <= t <= s["end"] + 0.05:
            return s.get("fonte", "streamer_provavel")
    return "streamer_provavel"
