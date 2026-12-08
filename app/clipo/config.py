"""Configuração central do motor de análise CLIPØ."""
from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # .../CLIPO
LIVES_DIR = ROOT / "01_Lives"
CORTES_IA_DIR = ROOT / "02_Cortes_IA"
IDENTIDADE_DIR = ROOT / "05_Identidade"
CACHE_DIR = ROOT / ".clipo" / "cache"

VIDEO_EXTS = {".mp4", ".mkv", ".mov", ".webm", ".flv", ".ts", ".m4v"}


def bin_path(name: str) -> str:
    """Localiza ffmpeg/ffprobe/yt-dlp (ffmpeg-full do Homebrew primeiro — tem libass e
    libfreetype, ausentes no ffmpeg padrão —, depois Homebrew, PATH e o venv)."""
    for cand in (f"/opt/homebrew/opt/ffmpeg-full/bin/{name}", f"/opt/homebrew/bin/{name}",
                 shutil.which(name),
                 str(ROOT / ".venv" / "bin" / name)):
        if cand and os.path.exists(cand):
            return cand
    raise FileNotFoundError(f"'{name}' não encontrado. Rode a Fase 0 (Homebrew/uv).")


def _ffmpeg_no_path() -> None:
    """Põe a pasta do ffmpeg escolhido no PATH deste processo (só dele).
    Bibliotecas como yt-dlp (download parcial) e mlx-whisper procuram "ffmpeg" pelo PATH,
    e processos abertos pelo VS Code podem não ter o Homebrew nele. Roda ao importar o
    clipo, antes que o yt-dlp guarde em cache que "não há ffmpeg"."""
    try:
        ff_dir = str(Path(bin_path("ffmpeg")).parent)
    except FileNotFoundError:
        return
    atual = os.environ.get("PATH", "")
    if ff_dir not in atual.split(os.pathsep):
        os.environ["PATH"] = ff_dir + os.pathsep + atual


_ffmpeg_no_path()


@dataclass
class AnalysisConfig:
    # Transcrição (mlx-whisper, roda na GPU/Neural Engine do Apple Silicon)
    whisper_model: str = "mlx-community/whisper-large-v3-turbo"
    altura_max_download: int = 1080   # links: maior resolução baixada (só ingestão; não afeta a seleção)
    language: str = "pt"

    # Amostragem de imagem: baixa resolução e poucos quadros por segundo = pouca RAM
    frame_fps: float = 4.0
    frame_width: int = 320

    # Cortes
    min_clip: float = 15.0
    max_clip: float = 60.0
    target_clip: float = 30.0
    pre_roll: float = 8.0      # contexto antes do pico
    post_roll: float = 6.0     # reação depois do pico
    max_candidates: int = 15
    min_score: float = 35.0    # cortes abaixo disso são descartados

    # Pesos das três faixas (somam 1.0). Nenhuma decide sozinha.
    w_texto: float = 0.35
    w_audio: float = 0.35
    w_visual: float = 0.30
    agreement_bonus: float = 12.0  # bônus quando 2+ faixas concordam

    # Teste rápido: analisa só os primeiros N segundos (None = vídeo inteiro)
    limit_seconds: float | None = None

    # Perfil de duração (S1). "curto" = comportamento original (15–60 s, alvo 30 s).
    perfil: str = "curto"
    alvo_min: float = 30.0         # duração mínima desejada (abaixo disso, só se for "curto natural")
    alvo_max: float = 30.0         # até onde vale estender com conteúdo
    usar_arcos: bool = False       # S2: junta momentos do mesmo acontecimento em arcos
    max_por_minuto: float = 0.0    # S7 (não ativo): 0 = usa só max_candidates

    extra: dict = field(default_factory=dict)


PERFIS: dict[str, dict] = {
    # Original, preservado exatamente
    "curto": {"min_clip": 15.0, "target_clip": 30.0, "max_clip": 60.0, "pre_roll": 8.0, "post_roll": 6.0,
              "alvo_min": 30.0, "alvo_max": 30.0, "usar_arcos": False},
    # GTA 6: preferência 60–90 s, até 120 s se houver conteúdo; nunca esticar com trecho vazio.
    # min_clip 20 = um momento que não sustenta 60 s sai curto e marcado como "curto natural".
    "gta6": {"min_clip": 20.0, "target_clip": 30.0, "max_clip": 120.0, "pre_roll": 10.0, "post_roll": 8.0,
             "alvo_min": 60.0, "alvo_max": 90.0, "usar_arcos": True, "max_candidates": 30},
}


def aplicar_perfil(cfg: "AnalysisConfig", nome: str) -> "AnalysisConfig":
    if nome not in PERFIS:
        raise ValueError(f"Perfil desconhecido: {nome}. Opções: {', '.join(PERFIS)}")
    cfg.perfil = nome
    for k, v in PERFIS[nome].items():
        setattr(cfg, k, v)
    return cfg
