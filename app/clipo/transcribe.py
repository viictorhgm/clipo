"""Transcrição com Whisper via MLX (otimizado para Apple Silicon)."""
from __future__ import annotations

import json
from pathlib import Path

from .config import CACHE_DIR

PROMPT = "Transmissão ao vivo de gameplay em português do Brasil. Risadas escritas como kkkk."


def transcribe(wav: Path, model: str, language: str = "pt") -> dict:
    cache = CACHE_DIR / f"{wav.stem}.{model.split('/')[-1]}.transcricao.json"
    if cache.exists():
        return json.loads(cache.read_text())

    import mlx_whisper
    import soundfile as sf

    # O WAV já sai do ingest em mono 16 kHz; carregá-lo aqui evita que o mlx_whisper
    # chame "ffmpeg" pelo PATH (que pode não ter o Homebrew em processos do VS Code).
    audio, _sr = sf.read(str(wav), dtype="float32", always_2d=False)

    raw = mlx_whisper.transcribe(
        audio,
        path_or_hf_repo=model,
        language=language,
        word_timestamps=True,
        condition_on_previous_text=False,  # evita loops de alucinação em lives longas
        initial_prompt=PROMPT,
        verbose=None,
    )
    segments = []
    last_text = None
    for s in raw.get("segments", []):
        text = s.get("text", "").strip()
        # Descarta trechos que o próprio Whisper marca como provável silêncio/alucinação
        if not text or (s.get("no_speech_prob", 0) > 0.6 and s.get("avg_logprob", 0) < -1.0):
            continue
        if text == last_text and len(text) < 40:  # repetição típica de alucinação
            continue
        last_text = text
        segments.append({
            "start": round(s["start"], 2),
            "end": round(s["end"], 2),
            "text": text,
            "words": [
                {"w": w["word"].strip(), "s": round(w["start"], 2), "e": round(w["end"], 2),
                 "p": round(w.get("probability", 1.0), 3)}
                for w in s.get("words", []) if w.get("word", "").strip()
            ],
        })
    result = {"modelo": model, "idioma": raw.get("language", language), "segmentos": segments}
    cache.write_text(json.dumps(result, ensure_ascii=False))
    return result


def _ts(t: float) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def to_srt(transcript: dict) -> str:
    lines = []
    for i, s in enumerate(transcript["segmentos"], 1):
        lines += [str(i), f"{_ts(s['start'])} --> {_ts(s['end'])}", s["text"], ""]
    return "\n".join(lines)
