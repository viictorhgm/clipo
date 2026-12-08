#!/bin/zsh
# CLIPØ — Fase 0: instala FFmpeg, uv, Python 3.12 isolado e as bibliotecas do motor.
# NÃO pede senha. Pré-requisito: Homebrew já instalado (esse passo, sim, pede senha).
# Não apaga nem altera nada fora de .venv/ e .clipo/.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ ! -x /opt/homebrew/bin/brew ]]; then
  echo "❌ Homebrew não encontrado."
  echo "   Rode primeiro a tarefa 'CLIPØ: 0a — Instalar Homebrew (pede senha)'."
  exit 1
fi
eval "$(/opt/homebrew/bin/brew shellenv)"

echo "==> Instalando ffmpeg, ffmpeg-full e uv pelo Homebrew…"
# ffmpeg-full (keg-only, em /opt/homebrew/opt/ffmpeg-full) traz libass e libfreetype,
# ausentes no ffmpeg padrão; o CLIPØ usa ele primeiro (ver app/clipo/config.py).
brew install ffmpeg ffmpeg-full uv

echo "==> Python 3.12 isolado em .venv/ (o Python do sistema não é tocado)…"
uv python install 3.12
[[ -d .venv ]] || uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e "app[dev]"

mkdir -p .clipo/cache
echo "==> Verificação:"
.venv/bin/clipo verificar
