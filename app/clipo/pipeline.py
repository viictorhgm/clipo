"""Orquestra a análise completa de um vídeo e grava tudo em 02_Cortes_IA/<video>/."""
from __future__ import annotations

import json
import math
import resource
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable

import numpy as np

from . import arcos, audio_signals, fontes, scoring, text_signals, transcribe, video_signals, webcam
from .config import CACHE_DIR, CORTES_IA_DIR, PERFIS, AnalysisConfig
from .ingest import extract_audio, probe, resolve_source


def _log(msg: str):
    print(f"[CLIPØ] {msg}", flush=True)


def _fmt(t: float) -> str:
    t = int(t)
    return f"{t // 3600:d}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


VERSAO_MOTOR = 4


class ResultadoProtegido(RuntimeError):
    """A pasta já tem resultados de outra versão/perfil — não sobrescrevemos testes anteriores."""


def output_dir(slug: str, limit: float | None, perfil: str = "curto", rotulo: str | None = None,
               sobrescrever: bool = False) -> Path:
    name = f"{slug}-teste{int(limit)}s" if limit else slug
    if perfil != "curto":
        name += f"-{perfil}"
    if rotulo:
        name += f"-{rotulo}"
    d = CORTES_IA_DIR / name
    a = d / "analise.json"
    if a.exists() and not sobrescrever:
        old = json.loads(a.read_text())
        old_perfil = (old.get("config") or {}).get("perfil", "curto")
        if old.get("versao") != VERSAO_MOTOR or old_perfil != perfil:
            raise ResultadoProtegido(
                f"{d.name} já tem resultados do motor v{old.get('versao')} / perfil '{old_perfil}'. "
                "Para não sobrescrever o teste anterior, use --rotulo <nome> (nova pasta) "
                "ou --sobrescrever se for intencional.")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _scan_cached(info, cfg: AnalysisConfig, limit):
    key = f"{info.slug}-{int(limit or 0)}-{cfg.frame_fps}-{cfg.frame_width}.scan-v2.npz"
    p = CACHE_DIR / key
    if p.exists():
        z = np.load(p, allow_pickle=False)
        faces = json.loads(str(z["faces"]))
        return {"fps": float(z["fps"]), "grid_motion": z["grid_motion"], "brightness": z["brightness"],
                "cuts": z["cuts"], "faces": faces, "cut_backend": str(z["cut_backend"]),
                "edges": {"keys": z["edge_keys"], "sums": z["edge_sums"], "counts": z["edge_counts"]}}
    scan = video_signals.scan_video(info, cfg.frame_fps, cfg.frame_width, limit)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(p, fps=scan["fps"], grid_motion=scan["grid_motion"],
                        brightness=scan["brightness"], cuts=scan["cuts"],
                        faces=json.dumps(scan["faces"]), cut_backend=scan["cut_backend"],
                        edge_keys=scan["edges"]["keys"], edge_sums=scan["edges"]["sums"],
                        edge_counts=scan["edges"]["counts"])
    return scan


def analyze(src: str, cfg: AnalysisConfig | None = None, autorizado: bool = False,
            log: Callable[[str], None] = _log, rotulo: str | None = None,
            sobrescrever: bool = False) -> Path:
    cfg = cfg or AnalysisConfig()
    tempos: dict[str, float] = {}
    t0 = time.perf_counter()

    def etapa(nome):
        tempos[nome] = round(time.perf_counter() - etapa.t, 2)
        etapa.t = time.perf_counter()
    etapa.t = t0

    path, origem = resolve_source(src, autorizado, cfg.limit_seconds, cfg.altura_max_download)
    # download (links) é medido à parte: depende da internet, não do motor
    tempos["download"] = round(time.perf_counter() - etapa.t, 2)
    etapa.t = time.perf_counter()
    info = probe(path, origem)
    limit = cfg.limit_seconds if cfg.limit_seconds and cfg.limit_seconds < info.duration else None
    dur = min(info.duration, limit) if limit else info.duration
    n = int(math.ceil(dur))
    out = output_dir(info.slug, limit, cfg.perfil, rotulo, sobrescrever)
    log(f"Vídeo: {path.name} · {info.width}×{info.height} · {_fmt(info.duration)}"
        + (f" · teste rápido: primeiros {int(limit)} s" if limit else ""))
    etapa("entrada")

    # 1) Transcrição
    if info.has_audio:
        log("Extraindo áudio (16 kHz)…")
        wav = extract_audio(info, limit)
        log(f"Transcrevendo com Whisper ({cfg.whisper_model.split('/')[-1]})…")
        tr = transcribe.transcribe(wav, cfg.whisper_model, cfg.language)
    else:
        wav, tr = None, {"modelo": None, "idioma": None, "segmentos": []}
    etapa("transcricao")
    # S3: quem fala (streamer × personagem do jogo), só com o Whisper já instalado; cache separado
    if wav and tr["segmentos"]:
        log("Separando fala do streamer e diálogos do jogo (idioma por trecho)…")
        tr = fontes.classificar(tr, fontes.detector_whisper(wav, cfg.whisper_model),
                                CACHE_DIR / f"{wav.stem}.fontes.json")
    (out / "transcricao.json").write_text(json.dumps(tr, ensure_ascii=False, indent=1))
    (out / "transcricao.srt").write_text(transcribe.to_srt(tr))
    etapa("fontes")

    # 2) Áudio
    log("Analisando áudio (volume, gritos, risadas, sustos)…")
    if wav:
        aud = audio_signals.analyze_audio(wav, n, text_signals.word_coverage(tr, n))
    else:
        z = [0.0] * n
        aud = {k: z for k in ("loud_db", "loud_rel", "energia", "grito", "risada", "susto", "silencio")}
        aud["pitch_rel"] = [1.0] * n
    etapa("audio")

    # 3) Imagem + webcam
    log("Analisando imagem (movimento, flashes, cortes de cena, rostos)…")
    scan = _scan_cached(info, cfg, limit)
    cam_file = out / "webcam.json"
    cam = webcam.load_webcam(cam_file)
    if not cam or cam.get("metodo") != "manual":
        cam = webcam.detect_webcam(scan["faces"], info.width / info.height, scan.get("edges"))
        cam_file.write_text(json.dumps(cam, ensure_ascii=False, indent=1))
    face_ts = [f["t"] for f in scan["faces"] if f["boxes"]]
    if cam.get("x") is not None:  # prévia num quadro em que o rosto está dentro da webcam
        dentro = [f["t"] for f in scan["faces"] for b in f["boxes"]
                  if cam["x"] <= b[0] + b[2] / 2 <= cam["x"] + cam["w"]
                  and cam["y"] <= b[1] + b[3] / 2 <= cam["y"] + cam["h"]]
        face_ts = sorted(set(dentro)) or face_ts
    try:
        webcam.save_preview(info.path, face_ts[len(face_ts) // 2] if face_ts else dur / 2, cam,
                            out / "webcam_preview.jpg", info.width, info.height)
    except Exception as e:  # prévia é só conferência; não derruba a análise
        log(f"Aviso: não consegui salvar a prévia da webcam ({e})")
    vis = video_signals.per_second_visual(scan, n, cam if cam.get("x") is not None else None)
    etapa("imagem")

    # 4) Texto + fusão + seleção
    log("Combinando transcrição, áudio e imagem…")
    txt = text_signals.analyze_text(tr, n)
    txt["por_segundo"]["operacional_frase"] = scoring.operacional_por_segundo(tr, txt["ocorrencias"], n).tolist()
    fused = scoring.fuse(aud, vis, txt, n, cfg)
    if cfg.usar_arcos:
        # momentos = mesmos candidatos do perfil curto (preserva o que já funcionava) → arcos
        cfg_m = AnalysisConfig(**{**asdict(cfg), **{k: v for k, v in PERFIS["curto"].items()},
                                  "max_candidates": 500})
        momentos = scoring.select_clips(fused, aud, vis, txt, tr, dur, cfg_m)
        clips = arcos.construir(momentos, tr, txt, fused, dur, cfg)
    else:
        momentos = None
        clips = scoring.select_clips(fused, aud, vis, txt, tr, dur, cfg)
    etapa("pontuacao")

    tempos["total"] = round(time.perf_counter() - t0, 2)
    tempos["analise"] = round(tempos["total"] - tempos["download"], 2)
    pico_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024  # macOS: bytes

    analise = {
        "versao": VERSAO_MOTOR,
        "video": info.to_dict(),
        "teste_rapido_s": limit,
        "duracao_analisada": round(dur, 2),
        "config": asdict(cfg),
        "webcam": cam,
        "deteccao_cenas": scan["cut_backend"],
        "desempenho": {"tempos_s": tempos, "memoria_pico_mb": round(pico_mb),
                       "velocidade": f"{dur / max(tempos['analise'], 0.01):.1f}× tempo real"},
        "linha_do_tempo": {k: np.round(fused[k], 3).tolist() for k in ("hype", "texto", "audio", "visual")},
        "sinais": {"audio": aud, "visual": vis, "texto": txt["por_segundo"]},
        "ocorrencias_fala": txt["ocorrencias"],
        "fontes_fala": tr.get("fontes_resumo"),
        "momentos": momentos,
        "cortes": clips,
    }
    (out / "analise.json").write_text(json.dumps(analise, ensure_ascii=False))
    (out / "cortes.json").write_text(json.dumps(clips, ensure_ascii=False, indent=1))
    (out / "relatorio.md").write_text(report(analise))
    log(f"Pronto: análise em {tempos['analise']:.0f} s"
        + (f" (+ download {tempos['download']:.0f} s)" if tempos["download"] >= 1 else "")
        + f" · {len(clips)} cortes sugeridos · {out}")
    return out


def report(a: dict) -> str:
    v = a["video"]
    lines = [f"# CLIPØ — Análise de `{Path(v['path']).name}`", ""]
    lines.append(f"- Duração analisada: {_fmt(a['duracao_analisada'])}"
                 + (" (teste rápido)" if a["teste_rapido_s"] else ""))
    d = a["desempenho"]
    ts = d["tempos_s"]
    if ts.get("download", 0) >= 1:
        lines.append(f"- Download: {ts['download']:.0f} s (depende da internet; não entra na velocidade)")
    analise_s = ts.get("analise", ts["total"])
    etapas = " · ".join(f"{k} {ts[k]:.0f} s" for k in ("transcricao", "fontes", "audio", "imagem", "pontuacao") if k in ts)
    lines.append(f"- Análise: {analise_s:.0f} s ({d['velocidade']}), memória de pico {d['memoria_pico_mb']} MB"
                 + (f" — {etapas}" if etapas else ""))
    cfgr = a.get("config") or {}
    if cfgr.get("perfil", "curto") != "curto":
        lines.append(f"- Perfil: **{cfgr['perfil']}** — preferência {cfgr.get('alvo_min', 60):.0f}–"
                     f"{cfgr.get('alvo_max', 90):.0f} s, máximo {cfgr.get('max_clip', 120):.0f} s; "
                     "momentos do mesmo acontecimento viram um arco; nada é esticado com tempo vazio")
    ff = a.get("fontes_fala")
    if ff:
        lines.append("- Quem fala (estimativa v0): streamer provável "
                     f"{ff['streamer_provavel']['fracao'] * 100:.0f}% · personagem do jogo provável "
                     f"{ff['personagem_provavel']['fracao'] * 100:.0f}% · incerto {ff['incerto']['fracao'] * 100:.0f}% "
                     "do tempo de fala")
    c = a["webcam"]
    if c.get("x") is not None:
        lines.append(f"- Webcam ({c['metodo']}, confiança {int(c['confianca'] * 100)}%): "
                     f"x={c['x']:.2f} y={c['y']:.2f} w={c['w']:.2f} h={c['h']:.2f} — ver `webcam_preview.jpg`")
    else:
        lines.append(f"- Webcam: {c.get('observacao')}")
    lines += ["", "> **Nota** = intensidade combinada de sinais (fala, áudio, imagem). Não mede graça nem "
              "contexto e **não é previsão de viralidade** — revise cada corte assistindo.",
              "", "| # | Nota | Início | Fim | Duração | Tipo | Texto / Áudio / Imagem |",
              "|---|---|---|---|---|---|---|"]
    for k in a["cortes"]:
        fx = k["faixas"]
        lines.append(f"| {k['id']} | **{k['pontuacao']}** | {_fmt(k['inicio'])} | {_fmt(k['fim'])} | "
                     f"{k['duracao']:.0f} s | {k['categoria_rotulo']} | "
                     f"{fx['texto']:.2f} / {fx['audio']:.2f} / {fx['visual']:.2f} |")
    for k in a["cortes"]:
        lines += ["", f"## {k['id']} — {k['categoria_rotulo']} ({k['pontuacao']}/100)",
                  f"{_fmt(k['inicio'])} → {_fmt(k['fim'])}", ""]
        lines += [f"- {m}" for m in k["motivos"]] or ["- (sem motivo forte isolado)"]
        if k["trecho"]:
            lines += ["", f"> {k['trecho']}"]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- revisão manual
def review(out: Path, clip_id: str, status: str | None = None, inicio: float | None = None,
           fim: float | None = None, nota: str | None = None) -> dict:
    cf = out / "cortes.json"
    clips = json.loads(cf.read_text())
    c = next((c for c in clips if c["id"] == clip_id), None)
    if c is None:
        raise KeyError(f"Corte {clip_id} não existe.")
    if status:
        if status not in ("pendente", "aprovado", "rejeitado"):
            raise ValueError("status deve ser pendente, aprovado ou rejeitado")
        c["status"] = status
    if inicio is not None or fim is not None:
        a = c["inicio"] if inicio is None else float(inicio)
        b = c["fim"] if fim is None else float(fim)
        cfgd = json.loads((out / "analise.json").read_text()).get("config", {}) \
            if (out / "analise.json").exists() else {}
        lo, hi = float(cfgd.get("min_clip", 15)), float(cfgd.get("max_clip", 60))
        if not (min(lo, 15) <= b - a <= hi):
            raise ValueError(f"O corte precisa ter entre {min(lo, 15):.0f} e {hi:.0f} s (ficaria com {b - a:.1f} s).")
        c["ajuste_manual"] = {"inicio_original": c["inicio"], "fim_original": c["fim"]}
        c["inicio"], c["fim"], c["duracao"] = a, b, round(b - a, 2)
    if nota is not None:
        c["nota_usuario"] = nota
    cf.write_text(json.dumps(clips, ensure_ascii=False, indent=1))
    return c
