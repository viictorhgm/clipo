"""Narrador via ElevenLabs Eleven v4 (serviço PAGO/COTA) — preparado, mas NUNCA chamado sem chave e confirmação.

Segurança:
  - A chave nunca é escrita em arquivo, log ou saída. Busca: variável ELEVENLABS_API_KEY ou Keychain do macOS
    (serviço "clipo-elevenlabs", conta "clipo"). Para guardar (você digita a chave; ela não aparece na tela):
        security add-generic-password -a clipo -s clipo-elevenlabs -w
  - "verificar" só CONSULTA (modelos disponíveis e saldo de caracteres) — não gasta créditos.
  - "gerar" gasta caracteres: exige --confirmar-gasto em CADA uso.
  - A voz (voice_id) deve ser da biblioteca da ElevenLabs com uso permitido ou desenhada por texto (Voice Design).
    Nunca clonar pessoa real sem consentimento.

Eleven v4 (doc oficial, nov/2026): model_id "eleven_v4"; português (pt); tags de áudio livres entre colchetes
([casual], [curious], [whispering], [laughing]…); só Estabilidade e Similaridade (sem "style"/"speed"); estabilidade
mais baixa = mais expressivo. O texto inteiro vai numa geração só (prosódia contínua entre frases).

Uso:
  python -m clipo.voz_elevenlabs verificar
  python -m clipo.voz_elevenlabs texto <roteiro_voz.json>                 # mostra o texto com tags (não envia)
  python -m clipo.voz_elevenlabs gerar <roteiro_voz.json> <voice_id> <saida.wav> --confirmar-gasto
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path

from . import direcao_voz as dv
from .config import bin_path

API = "https://api.elevenlabs.io"
MODELO = "eleven_v4"


def chave() -> str | None:
    k = os.environ.get("ELEVENLABS_API_KEY")
    if k:
        return k.strip()
    r = subprocess.run(["security", "find-generic-password", "-a", "clipo", "-s", "clipo-elevenlabs", "-w"],
                       capture_output=True, text=True)
    return r.stdout.strip() or None


def _get(caminho: str, k: str) -> dict:
    req = urllib.request.Request(API + caminho, headers={"xi-api-key": k})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def verificar() -> dict:
    k = chave()
    if not k:
        return {"chave": False, "o_que_fazer": "guardar a chave no Keychain: "
                "security add-generic-password -a clipo -s clipo-elevenlabs -w   (não pede senha de administrador)"}
    try:
        modelos = _get("/v1/models", k)
        sub = _get("/v1/user/subscription", k)
    except urllib.error.HTTPError as e:
        return {"chave": True, "erro_http": e.code, "nota": "chave recusada ou sem permissão (nada foi gerado)"}
    ids = [m.get("model_id") for m in modelos]
    return {"chave": True, "eleven_v4_disponivel": MODELO in ids, "modelos": ids, "plano": sub.get("tier"),
            "caracteres_usados": sub.get("character_count"), "caracteres_limite": sub.get("character_limit")}


def gerar(roteiro: dict, voz: str, saida: Path, estabilidade: float = 0.4, confirmar_gasto: bool = False) -> dict:
    dv.exigir_narracao_ativa()
    if not confirmar_gasto:
        raise SystemExit("Gera custo na ElevenLabs: rode de novo com --confirmar-gasto. Nada foi enviado.")
    k = chave()
    if not k:
        raise SystemExit("ElevenLabs: nenhuma chave configurada. Nada foi enviado.")
    texto = dv.texto_elevenlabs(roteiro)
    corpo = {"text": texto, "model_id": MODELO, "language_code": "pt",
             "voice_settings": {"stability": estabilidade, "similarity_boost": 0.8}}
    req = urllib.request.Request(f"{API}/v1/text-to-speech/{voz}/with-timestamps?output_format=mp3_44100_192",
                                 data=json.dumps(corpo).encode(), method="POST",
                                 headers={"xi-api-key": k, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read())
    mp3 = saida.with_suffix(".mp3")
    mp3.write_bytes(base64.b64decode(d["audio_base64"]))
    subprocess.run([bin_path("ffmpeg"), "-v", "error", "-n", "-i", str(mp3), "-ac", "1", "-ar", "48000", str(saida)],
                   check=True)
    return {"saida": str(saida), "caracteres_enviados": len(texto), "alinhamento": d.get("alignment")}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Narrador ElevenLabs v4 (pago; só com confirmação)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verificar")
    s = sub.add_parser("texto"); s.add_argument("roteiro")
    s = sub.add_parser("gerar"); s.add_argument("roteiro"); s.add_argument("voz"); s.add_argument("saida", type=Path)
    s.add_argument("--estabilidade", type=float, default=0.4); s.add_argument("--confirmar-gasto", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "verificar":
        print(json.dumps(verificar(), ensure_ascii=False, indent=1))
    elif a.cmd == "texto":
        t = dv.texto_elevenlabs(dv.carregar(a.roteiro))
        print(t, f"\n({len(t)} caracteres)")
    else:
        r = gerar(dv.carregar(a.roteiro), a.voz, a.saida, a.estabilidade, a.confirmar_gasto)
        print(json.dumps({k: v for k, v in r.items() if k != "alinhamento"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
