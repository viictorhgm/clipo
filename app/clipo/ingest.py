"""Entrada de vídeos: arquivos locais e links autorizados do YouTube."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import unicodedata
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Iterator

import numpy as np

from .config import CACHE_DIR, LIVES_DIR, VIDEO_EXTS, bin_path

YOUTUBE_RE = re.compile(r"^https?://(www\.|m\.)?(youtube\.com|youtu\.be)/", re.I)


class LiveEmAndamento(RuntimeError):
    """A live ainda está no ar: não existe arquivo final para analisar."""


LIVE_MSG = """Esta live ainda está acontecendo. Limitações:
  • O YouTube só libera o vídeo completo (VOD) depois que a live termina — e o processamento pode levar horas.
  • Gravar ao vivo depende do DVR do canal e pode falhar com quedas de conexão.
Opções:
  A) (recomendado) Esperar a live terminar e rodar novamente com o mesmo link.
  B) Gravar a partir de agora e analisar em blocos — previsto para uma fase futura.
  C) Analisar só o trecho já transmitido (janela de DVR) — previsto para uma fase futura."""


@dataclass
class VideoInfo:
    path: str
    slug: str
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool
    source: str  # "local" ou URL

    def to_dict(self) -> dict:
        return asdict(self)


def slugify(text: str, extra: str = "") -> str:
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()[:50] or "video"
    h = hashlib.sha1((extra or text).encode()).hexdigest()[:6]
    return f"{t}-{h}"


def is_youtube(src: str) -> bool:
    return bool(YOUTUBE_RE.match(src.strip()))


def youtube_status(url: str) -> dict:
    """Consulta metadados sem baixar nada (título, duração, se está ao vivo)."""
    import yt_dlp

    with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True, "noplaylist": True}) as ydl:
        info = ydl.extract_info(url, download=False)
    return {
        "id": info.get("id"),
        "titulo": info.get("title"),
        "canal": info.get("channel") or info.get("uploader"),
        "duracao": info.get("duration"),
        "live_status": info.get("live_status"),  # is_live, is_upcoming, was_live, not_live, post_live
    }


def _ydl_opts(name: str, limit: float | None = None, altura_max: int = 1080) -> dict:
    """Opções do yt-dlp. Com `limit`, baixa só os primeiros N segundos (teste rápido).
    `altura_max`: maior resolução aceita (1080 padrão; 1440 dá webcam mais nítida no vertical)."""
    H = int(altura_max)
    opts = {
        "quiet": False,
        "noplaylist": True,
        "format": f"bv*[height<={H}][ext=mp4]+ba[ext=m4a]/bv*[height<={H}]+ba/b[height<={H}]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(LIVES_DIR / f"{name}.%(ext)s"),
        "ffmpeg_location": str(Path(bin_path("ffmpeg")).parent),
    }
    if limit:
        from yt_dlp.utils import download_range_func

        opts["download_ranges"] = download_range_func(None, [(0, float(limit))])
    return opts


def download_youtube(url: str, autorizado: bool, limit: float | None = None,
                     altura_max: int = 1080) -> Path:
    if not autorizado:
        raise PermissionError(
            "Confirme que o vídeo é seu ou que você tem autorização (use --autorizado).")
    st = youtube_status(url)
    if st["live_status"] in ("is_live", "is_upcoming", "post_live"):
        raise LiveEmAndamento(f"{st['titulo']!r} — status: {st['live_status']}\n{LIVE_MSG}")

    import yt_dlp

    LIVES_DIR.mkdir(exist_ok=True)
    name = slugify(st["titulo"] or st["id"], st["id"])
    if limit and st.get("duracao") and limit < st["duracao"]:
        name += f"-primeiros{int(limit)}s"   # trecho parcial nunca se confunde com o vídeo inteiro
    if altura_max != 1080:
        name += f"-{int(altura_max)}p"
    else:
        limit = None
    out = LIVES_DIR / f"{name}.mp4"
    if out.exists():
        return out
    with yt_dlp.YoutubeDL(_ydl_opts(name, limit, altura_max)) as ydl:
        ydl.download([url])
    if not out.exists():
        found = sorted(LIVES_DIR.glob(f"{name}.*"))
        if not found:
            raise RuntimeError("Download terminou sem gerar arquivo.")
        out = found[0]
    return out


def resolve_source(src: str, autorizado: bool = False, limit: float | None = None,
                   altura_max: int = 1080) -> tuple[Path, str]:
    """`limit` (segundos) só vale para links: baixa apenas o começo do vídeo."""
    if is_youtube(src):
        return download_youtube(src, autorizado, limit, altura_max), src
    p = Path(src).expanduser()
    if not p.is_absolute() and not p.exists():
        p = LIVES_DIR / src
    if not p.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {src}")
    if p.suffix.lower() not in VIDEO_EXTS:
        raise ValueError(f"Formato não suportado: {p.suffix}")
    return p.resolve(), "local"


def probe(path: Path, source: str = "local") -> VideoInfo:
    cmd = [bin_path("ffprobe"), "-v", "error", "-print_format", "json",
           "-show_format", "-show_streams", str(path)]
    data = json.loads(subprocess.run(cmd, capture_output=True, check=True, text=True).stdout)
    v = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if v is None:
        raise ValueError("O arquivo não tem faixa de vídeo.")
    num, den = (v.get("avg_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den) if float(den) else 0.0
    return VideoInfo(
        path=str(path),
        slug=slugify(path.stem, str(path)),
        duration=float(data["format"].get("duration") or v.get("duration") or 0),
        width=int(v["width"]), height=int(v["height"]), fps=round(fps, 3),
        has_audio=any(s["codec_type"] == "audio" for s in data["streams"]),
        source=source,
    )


def extract_audio(info: VideoInfo, limit: float | None = None) -> Path:
    """Áudio mono 16 kHz (formato do Whisper), em cache."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    suffix = f"-{int(limit)}s" if limit else ""
    out = CACHE_DIR / f"{info.slug}{suffix}.wav"
    if out.exists() and out.stat().st_size > 0:
        return out
    cmd = [bin_path("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y", "-i", info.path]
    if limit:
        cmd += ["-t", str(limit)]
    cmd += ["-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(out)]
    subprocess.run(cmd, check=True)
    return out


def frame_size(info: VideoInfo, width: int) -> tuple[int, int]:
    h = int(round(width * info.height / info.width / 2) * 2)
    return width, max(h, 2)


def iter_frames(info: VideoInfo, fps: float, width: int,
                limit: float | None = None) -> Iterator[tuple[float, np.ndarray]]:
    """Lê quadros pequenos em streaming (decodificação por hardware VideoToolbox).
    Nunca carrega o vídeo inteiro na memória."""
    w, h = frame_size(info, width)
    cmd = [bin_path("ffmpeg"), "-hide_banner", "-loglevel", "error",
           "-hwaccel", "videotoolbox", "-i", info.path]
    if limit:
        cmd += ["-t", str(limit)]
    cmd += ["-an", "-vf", f"fps={fps},scale={w}:{h}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=w * h * 3 * 8)
    size = w * h * 3
    i = 0
    try:
        while True:
            buf = proc.stdout.read(size)
            if len(buf) < size:
                break
            yield i / fps, np.frombuffer(buf, np.uint8).reshape(h, w, 3)
            i += 1
    finally:
        proc.stdout.close()
        proc.wait()
