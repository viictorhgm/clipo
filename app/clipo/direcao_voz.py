"""Direção vocal do narrador CLIPØ: emoção por FRASE, traduzida para cada tecnologia de voz.

Só biblioteca padrão (é importado também pelos ambientes isolados de TTS em .clipo/venvs/).

Roteiro de voz (JSON):
  {"id": "...", "frases": [{"texto": "...", "emocao": "curioso", "pausa": 0.35,
                            "variantes": ["grafia alternativa para pronúncia", ...]}]}
  - "texto" é o que deve ser OUVIDO (referência da checagem de pronúncia);
  - "variantes" são grafias que o TTS pode ler melhor (ex.: "GTA seis" × "gê tê á seis"); o seletor escolhe pela
    transcrição do Whisper;
  - "pausa" = silêncio depois da frase (s). Pausas desiguais soam humanas; iguais soam leitura.

Regras de texto (não é locutor de TV): frases curtas, 1ª pessoa/conversa ("mano", "olha isso"), reagir em vez de
descrever, reticências para hesitação, interrogação para curiosidade. Nunca narrar por cima da reação do streamer.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

# NARRAÇÃO POR IA DESATIVADA POR PADRÃO (decisão do usuário, 2026-11-20): vozes ainda robóticas e com erros
# ("GTA 6"). Modelos e integrações ficam instalados. Para um teste pontual, autorizado: CLIPO_NARRACAO=1.
NARRACAO_ATIVA = os.environ.get("CLIPO_NARRACAO") == "1"


def exigir_narracao_ativa() -> None:
    if not NARRACAO_ATIVA:
        raise SystemExit("Narração por IA está DESATIVADA no CLIPØ (padrão desde 2026-11-20). Use o áudio original "
                         "do streamer. Só para teste autorizado: CLIPO_NARRACAO=1.")

EMOCOES = ("neutro", "curioso", "surpreso", "ironico", "divertido", "suspense")

# Chatterbox: exaggeration (intensidade), cfg_weight (baixo = mais solto/rápido), temperature (variação)
CHATTERBOX = {
    "neutro":    {"exaggeration": 0.45, "cfg_weight": 0.45, "temperature": 0.75},
    "curioso":   {"exaggeration": 0.60, "cfg_weight": 0.40, "temperature": 0.80},
    "surpreso":  {"exaggeration": 0.90, "cfg_weight": 0.30, "temperature": 0.90},
    "ironico":   {"exaggeration": 0.60, "cfg_weight": 0.35, "temperature": 0.80},
    "divertido": {"exaggeration": 0.80, "cfg_weight": 0.30, "temperature": 0.90},
    "suspense":  {"exaggeration": 0.35, "cfg_weight": 0.55, "temperature": 0.70},
}

# Qwen3-TTS VoiceDesign: instrução de estilo somada à descrição FIXA da voz
QWEN_ESTILO = {
    "neutro": "Relaxed and casual, like starting to tell a story to a friend.",
    "curioso": "Curious and intrigued, rising intonation at the end of the question.",
    "surpreso": "Genuinely surprised, quick and a bit louder on the punchline, but not shouting.",
    "ironico": "Dry, ironic, amused understatement, slightly slower.",
    "divertido": "Laughing while speaking, amused and incredulous.",
    "suspense": "Low, almost whispering, slow, building light suspense.",
}

# ElevenLabs v4: tags curtas no início da frase (com moderação: no máximo uma por frase)
ELEVEN_TAG = {
    "neutro": "[casual]", "curioso": "[curious]", "surpreso": "[surprised]", "ironico": "[dry amusement]",
    "divertido": "[laughing]", "suspense": "[whispering]",
}


def carregar(caminho: str | Path) -> dict:
    r = json.loads(Path(caminho).read_text(encoding="utf-8"))
    for f in r["frases"]:
        if f["emocao"] not in EMOCOES:
            raise ValueError(f"emoção desconhecida: {f['emocao']} (use {EMOCOES})")
    return r


def texto_elevenlabs(roteiro: dict, tags: bool = True) -> str:
    """Texto único para o ElevenLabs v4 (uma geração só = prosódia contínua). Pausas viram reticências/quebras."""
    partes = []
    for f in roteiro["frases"]:
        tag = ELEVEN_TAG[f["emocao"]] + " " if tags and f["emocao"] != "neutro" else ""
        partes.append(tag + f["texto"])
    return " ".join(partes)


def variantes(f: dict) -> list[str]:
    return [f["texto"], *[v for v in f.get("variantes", []) if v != f["texto"]]]
