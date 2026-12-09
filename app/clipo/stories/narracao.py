"""CLIPØ Stories — narração (uma fala por arquivo, para encaixar cada uma na sua ponte).

Motores:
  provisoria  Edge TTS (grátis). SÓ para acertar tempo/ritmo durante a montagem — nunca vai para a entrega final.
  elevenlabs  ElevenLabs (chave no Keychain "clipo-elevenlabs"; nunca exibida). Gasta caracteres → confirmar_gasto.
A narração por IA no CLIPØ fica desligada por padrão (direcao_voz.NARRACAO_ATIVA); o modo Stories liga explicitamente
(CLIPO_NARRACAO=1) porque o usuário pediu narração para este formato (2026-12-09).
"""
from __future__ import annotations

import json
import subprocess
import urllib.request
from pathlib import Path

from ..config import bin_path

VOZ_CFG = Path(__file__).resolve().parents[3] / "05_Identidade" / "voz-stories.json"


def _wav(src: Path, dst: Path):
    subprocess.run([bin_path("ffmpeg"), "-v", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "48000",
                    "-af", "silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
                           "silenceremove=start_periods=1:start_threshold=-50dB,areverse",
                    str(dst)], check=True)


def duracao(arq: Path) -> float:
    r = subprocess.run([bin_path("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        str(arq)], capture_output=True, text=True, check=True)
    return float(r.stdout)


def provisoria(textos: dict[str, str], pasta: Path, voz: str = "en-US-BrianMultilingualNeural") -> dict[str, Path]:
    pasta.mkdir(parents=True, exist_ok=True)
    out = {}
    edge = Path(__file__).resolve().parents[3] / ".venv/bin/edge-tts"
    for k, txt in textos.items():
        wav = pasta / f"{k}.wav"
        if not wav.exists():
            mp3 = pasta / f"{k}.mp3"
            subprocess.run([str(edge), "--voice", voz, "--rate=+6%", "--text", txt, "--write-media", str(mp3)], check=True)
            _wav(mp3, wav)
            mp3.unlink()
        out[k] = wav
    (pasta / "PROVISORIA_NAO_ENTREGAR.txt").write_text("Narração provisória (Edge) só para montagem. Não usar na entrega.\n")
    return out


def elevenlabs(textos: dict[str, str], pasta: Path, voice_id: str, modelo: str, ajustes: dict,
               confirmar_gasto: bool = False) -> dict[str, Path]:
    from ..voz_elevenlabs import API, chave
    if not confirmar_gasto:
        raise SystemExit("ElevenLabs gasta caracteres: passe confirmar_gasto=True. Nada foi enviado.")
    k = chave()
    if not k:
        raise SystemExit("ElevenLabs: sem chave no Keychain (clipo-elevenlabs). Nada foi enviado.")
    pasta.mkdir(parents=True, exist_ok=True)
    out = {}
    for nome, txt in textos.items():
        wav = pasta / f"{nome}.wav"
        if not wav.exists():
            corpo = {"text": txt, "model_id": modelo, "language_code": "pt", "voice_settings": ajustes}
            req = urllib.request.Request(f"{API}/v1/text-to-speech/{voice_id}?output_format=mp3_44100_192",
                                         data=json.dumps(corpo).encode(), method="POST",
                                         headers={"xi-api-key": k, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=180) as r:
                mp3 = pasta / f"{nome}.mp3"
                mp3.write_bytes(r.read())
            _wav(mp3, wav)
        out[nome] = wav
    return out


def carregar_cfg() -> dict | None:
    return json.loads(VOZ_CFG.read_text()) if VOZ_CFG.exists() else None
