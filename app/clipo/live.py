"""Captura de trechos de uma live do YouTube EM ANDAMENTO, em blocos (DVR).

O YouTube serve a live como fragmentos DASH numerados (`&sq=N`), cada um com `target_duration`
segundos (normalmente 5 s) contados desde o início da transmissão. Para um intervalo [início, fim]
baixamos só os fragmentos que o cobrem (vídeo + áudio), juntamos com o ffmpeg (cópia, sem
recompressão) e gravamos um .json ao lado com a posição do bloco na live.

Regras: nunca baixa a live inteira; nunca sobrescreve um arquivo existente; não altera o motor.
Lives com restrição de idade exigem a sessão do navegador (`cookies_navegador="chrome"`), usada
somente para LER a live.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from .config import bin_path

AUDIO_ITAG = "140"   # AAC 128–144 kbps, presente em todas as lives


def fragmentos(inicio: float, fim: float, dur_frag: float) -> range:
    """Índices `sq` que cobrem [inicio, fim) — o fragmento N começa em N·dur_frag."""
    a = int(inicio // dur_frag)
    b = int(-(-fim // dur_frag))
    return range(max(0, a), max(a, b))


def _opts(cookies_navegador: str | None) -> dict:
    o = {"quiet": True, "no_warnings": True, "live_from_start": True, "noplaylist": True}
    if cookies_navegador:
        o["cookiesfrombrowser"] = (cookies_navegador,)
    return o


def _formatos(info: dict) -> dict:
    return {f["format_id"]: f for f in info.get("formats", [])
            if f.get("protocol") == "http_dash_segments_generator" and f.get("url")}


def escolher_video(fmts: dict, altura_max: int) -> dict:
    vids = [f for f in fmts.values() if f.get("vcodec") not in (None, "none") and (f.get("height") or 0) <= altura_max]
    if not vids:
        raise RuntimeError("Nenhum formato de vídeo da live disponível.")
    # maior resolução, depois maior fps, depois maior taxa
    return max(vids, key=lambda f: (f.get("height") or 0, f.get("fps") or 0, f.get("tbr") or 0))


def status(url: str, cookies_navegador: str | None = "chrome") -> dict:
    import yt_dlp
    from yt_dlp.networking import HEADRequest

    with yt_dlp.YoutubeDL(_opts(cookies_navegador)) as y:
        info = y.extract_info(url, download=False)
        fmts = _formatos(info)
        transmitido = None
        if AUDIO_ITAG in fmts:
            h = y.urlopen(HEADRequest(fmts[AUDIO_ITAG]["url"]))
            transmitido = int(h.headers["X-Head-Seqnum"]) * fmts[AUDIO_ITAG]["target_duration"]
            h.close()
    return {"id": info.get("id"), "titulo": info.get("title"), "canal": info.get("channel"),
            "live_status": info.get("live_status"), "inicio_unix": info.get("release_timestamp"),
            "transmitido_s": transmitido,
            "formatos": [f"{k} {f.get('height') or 'áudio'}{'p' + str(int(f['fps'])) if f.get('fps') else ''}"
                         for k, f in fmts.items()]}


def _baixar(y, base: str, sqs: range, destino: Path, log, rotulo: str, tentativas: int = 4) -> int:
    from yt_dlp.utils import update_url_query

    total, t0 = 0, time.time()
    with open(destino, "wb") as out:
        for i, sq in enumerate(sqs):
            for k in range(tentativas):
                try:
                    r = y.urlopen(update_url_query(base, {"sq": str(sq)}))
                    data = r.read()
                    r.close()
                    if not data:
                        raise RuntimeError("fragmento vazio")
                    break
                except Exception as e:  # rede instável: tenta de novo com espera crescente
                    if k == tentativas - 1:
                        raise RuntimeError(f"{rotulo}: fragmento {sq} falhou {tentativas}x: {e}") from e
                    time.sleep(2 * (k + 1))
            out.write(data)
            total += len(data)
            if (i + 1) % 60 == 0 or i + 1 == len(sqs):
                log(f"  {rotulo}: {i + 1}/{len(sqs)} fragmentos, {total / 1e6:.0f} MB, {time.time() - t0:.0f} s")
    return total


def capturar(url: str, inicio: float, fim: float, saida: Path, altura_max: int = 1440,
             cookies_navegador: str | None = "chrome", log=print) -> Path:
    """Baixa [inicio, fim] (segundos desde o começo da live) para `saida` (.mp4). Não sobrescreve."""
    import yt_dlp

    saida = Path(saida)
    if saida.exists():
        raise FileExistsError(f"{saida} já existe — não vou sobrescrever.")
    if fim <= inicio:
        raise ValueError("fim deve ser maior que início.")
    saida.parent.mkdir(parents=True, exist_ok=True)
    tmp_v = saida.with_name(saida.stem + ".parte-video")
    tmp_a = saida.with_name(saida.stem + ".parte-audio")
    with yt_dlp.YoutubeDL(_opts(cookies_navegador)) as y:
        info = y.extract_info(url, download=False)
        fmts = _formatos(info)
        if AUDIO_ITAG not in fmts:
            raise RuntimeError("A live não oferece fragmentos de áudio (DVR desativado ou live encerrada).")
        fv, fa = escolher_video(fmts, altura_max), fmts[AUDIO_ITAG]
        dur_frag = float(fv["target_duration"])
        sqs = fragmentos(inicio, fim, dur_frag)
        log(f"Bloco {inicio:.0f}–{fim:.0f} s: {len(sqs)} fragmentos de {dur_frag:.0f} s, "
            f"vídeo {fv['format_id']} ({fv.get('height')}p{int(fv.get('fps') or 0)} {fv.get('vcodec')})")
        _baixar(y, fv["url"], sqs, tmp_v, log, "vídeo")
        _baixar(y, fa["url"], sqs, tmp_a, log, "áudio")
    subprocess.run([bin_path("ffmpeg"), "-hide_banner", "-loglevel", "error", "-n",
                    "-i", str(tmp_v), "-i", str(tmp_a), "-map", "0:v:0", "-map", "1:a:0",
                    "-c", "copy", "-movflags", "+faststart", str(saida)], check=True)
    real_ini = sqs.start * dur_frag
    meta = {"url": url, "id": info.get("id"), "titulo": info.get("title"), "canal": info.get("channel"),
            "inicio_live_s": real_ini, "fim_live_s": sqs.stop * dur_frag,
            "pedido": [inicio, fim], "formato_video": fv["format_id"], "altura": fv.get("height"),
            "fps": fv.get("fps"), "vcodec": fv.get("vcodec"), "capturado_em": time.strftime("%Y-%m-%d %H:%M:%S")}
    saida.with_suffix(".json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    tmp_v.unlink()   # partes temporárias criadas por esta mesma função
    tmp_a.unlink()
    return saida
