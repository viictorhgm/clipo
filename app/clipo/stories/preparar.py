"""CLIPØ Stories — prepara um roteiro (EDL em segundos da fonte) para o Remotion.

Faz: (1) corta cada cena da fonte em H.264 1440p60 de alta qualidade em app/editor-remotion/public/stories/<id>/
(nunca reencoda o que já existe); (2) quadro congelado (PNG) para título/fim; (3) narração (provisória ou ElevenLabs)
com tempo por palavra (Whisper) para a legenda; (4) trilha/efeitos sintetizados; (5) JSON da composição em
src/dados/stories/<id>.json no formato que o QC (clipo.qualidade) entende: cenas "clipe"/"gancho" = fala do streamer
(legendas conferidas contra o áudio), "ponte"/"titulo"/"fim" = onde a narração pode entrar.

Uso: python -m clipo.stories.preparar <roteiro.json> [--voz provisoria|elevenlabs] [--confirmar-gasto]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

from ..config import ROOT, bin_path
from . import narracao, rastreio, sons

FPS = 60
W_FONTE, H_FONTE = 2560, 1440
EDITOR = ROOT / "app/editor-remotion"
PUB = EDITOR / "public"
DADOS = EDITOR / "src/dados/stories"
PAD_NARRA = 0.15          # s de respiro antes da narração na ponte
MAX_PAL, MAX_CHARS = 3, 18


def fr(s: float) -> int:
    return int(round(s * FPS))


def cortar(fonte: Path, a: float, b: float, dst: Path):
    if dst.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp.mp4")
    subprocess.run([bin_path("ffmpeg"), "-v", "error", "-y", "-ss", f"{a:.3f}", "-i", str(fonte), "-t", f"{b - a:.3f}",
                    "-c:v", "libx264", "-crf", "12", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", str(FPS),
                    "-g", "30", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-movflags", "+faststart", str(tmp)],
                   check=True)
    tmp.rename(dst)


def cortar_audio(fonte: Path, a: float, b: float, dst: Path):
    if dst.exists():
        return
    subprocess.run([bin_path("ffmpeg"), "-v", "error", "-y", "-ss", f"{a:.3f}", "-i", str(fonte), "-t", f"{b - a:.3f}",
                    "-vn", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", str(dst)], check=True)


def congelar(fonte: Path, t: float, dst: Path):
    if dst.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([bin_path("ffmpeg"), "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(fonte), "-frames:v", "1",
                    str(dst)], check=True)


def norm_caixa(c: list[float]) -> list[float]:
    x, y, w, h = c
    return [round(x / W_FONTE, 5), round(y / H_FONTE, 5), round(w / W_FONTE, 5), round(h / H_FONTE, 5)]


def palavras_da_fala(txt: str, s: float, e: float, inicios: list[float] | None) -> list[tuple[str, float, float]]:
    ws = txt.split()
    if inicios and len(inicios) >= len(ws):
        st = inicios[:len(ws)]
    else:
        # distribui o resto pelo tamanho das palavras
        dados = list(inicios or [])
        resto = ws[len(dados):]
        t0 = dados[-1] + 0.25 if dados else s
        tot = sum(len(w) + 1 for w in resto) or 1
        acc = 0.0
        for w in resto:
            dados.append(t0 + (e - t0) * acc / tot)
            acc += len(w) + 1
        st = dados
    out = []
    for i, w in enumerate(ws):
        fim = st[i + 1] if i + 1 < len(ws) else e
        out.append((w, st[i], max(fim, st[i] + 0.12)))
    return out


def blocos(pals: list[tuple[str, float, float]], base: float, dur_cena: float) -> list[dict]:
    """Blocos ≤3 palavras/18 letras, quebrando em pontuação e pausas — mesma regra do render clássico."""
    grupos, cur = [], []
    for w, s, e in pals:
        if cur:
            n = sum(len(x[0]) + 1 for x in cur) + len(w)
            if len(cur) >= MAX_PAL or n > MAX_CHARS or s - cur[-1][2] > 0.45 or re.search(r"[.!?…,]$", cur[-1][0]):
                grupos.append(cur); cur = []
        cur.append((w, s, e))
    if cur:
        grupos.append(cur)
    out = []
    for i, g in enumerate(grupos):
        ini = max(0.0, g[0][1] - base)
        prox = grupos[i + 1][0][1] - base if i + 1 < len(grupos) else dur_cena
        ini = min(ini, max(0.0, dur_cena - 0.3))
        fim = max(min(max(g[-1][2] - base + 0.25, ini + 0.6), prox, dur_cena), ini + 0.2)
        out.append({"ini": fr(ini), "fim": fr(fim),
                    "palavras": [{"w": w, "s": fr(max(0.0, s - base)), "e": fr(e - base)} for w, s, e in g]})
    return out


def palavras_narracao(wav: Path, texto: str) -> list[tuple[str, float, float]]:
    """Tempo por palavra da narração: Whisper no arquivo de voz; o TEXTO exibido é o do roteiro (não o ouvido)."""
    cache = wav.with_suffix(".palavras.json")
    if cache.exists() and cache.stat().st_mtime > wav.stat().st_mtime:
        ouvido = json.loads(cache.read_text())
    else:
        from ..transcribe import transcribe
        tr = transcribe(wav, "mlx-community/whisper-large-v3-turbo")
        ouvido = [[w["w"].strip(), w["s"], w["e"]] for s in tr["segmentos"] for w in s.get("words", [])]
        cache.write_text(json.dumps(ouvido, ensure_ascii=False))
    ws = texto.split()
    dur = narracao.duracao(wav)
    ok = (len(ouvido) == len(ws) and ouvido and all(0 <= o[1] <= o[2] <= dur + 0.2 for o in ouvido))
    if ok:
        return [(w, o[1], o[2]) for w, o in zip(ws, ouvido)]
    # Whisper não confiável aqui (alucina em áudio curto): distribui pelo trecho com voz (energia), por tamanho da palavra
    a, b = faixa_de_voz(wav, dur)
    tot = sum(len(w) + 1 for w in ws)
    out, acc = [], 0
    for w in ws:
        s0 = a + (b - a) * acc / tot
        acc += len(w) + 1
        out.append((w, s0, a + (b - a) * acc / tot))
    return out


def faixa_de_voz(wav: Path, dur: float, limiar_db: float = -38.0) -> tuple[float, float]:
    import numpy as np
    import soundfile as sf
    y, sr = sf.read(str(wav), dtype="float32")
    if y.ndim > 1:
        y = y.mean(1)
    h = int(sr * 0.02)
    n = len(y) // h
    db = 20 * np.log10(np.sqrt((y[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-6)
    v = np.where(db > max(limiar_db, db.max() - 35))[0]
    return (float(v[0] * 0.02), float(min(dur, (v[-1] + 1) * 0.02))) if len(v) else (0.0, dur)


def preparar(roteiro_json: Path, voz: str = "provisoria", confirmar_gasto: bool = False) -> Path:
    r = json.loads(Path(roteiro_json).read_text())
    rid = r["id"]
    fonte = ROOT / r["fonte"]
    pasta_pub = PUB / "stories" / rid
    rel = lambda p: str(Path(p).relative_to(PUB))  # noqa: E731
    caixas = r["caixas"]

    # narração
    if voz == "provisoria":
        vozes = narracao.provisoria(r["narracao"], pasta_pub / "voz-provisoria")
    else:
        cfg = narracao.carregar_cfg()
        if not cfg:
            raise SystemExit("sem 05_Identidade/voz-stories.json (voz escolhida) — rode a comparação de vozes primeiro")
        vozes = narracao.elevenlabs(r["narracao"], pasta_pub / f"voz-{cfg['nome']}", cfg["voice_id"], cfg["modelo"],
                                    cfg["ajustes"], confirmar_gasto)
    sns = sons.gerar(pasta_pub, 110.0)

    cenas, falas, sfx, trilha = [], [], [], []
    t = 0  # frames
    ultimo_cam = None
    for c in r["cenas"]:
        tipo = c["tipo"]
        item = {"id": c["id"], "tipo": tipo, "inicio": t}
        if c.get("cam") == "anterior":                        # título/fim congelado: mesma webcam da cena anterior
            cam = ultimo_cam
        else:
            cam = norm_caixa(caixas[c["cam"]]) if c.get("cam") and not str(c["cam"]).startswith("auto") else None
        cam_track = None
        if str(c.get("cam", "")).startswith("auto"):         # "auto:<nome da região de busca>"
            reg = caixas[c["cam"].split(":", 1)[1]]
            import hashlib
            chave = hashlib.md5(json.dumps([reg, c["a"], c["b"], c.get("cam_k", 3.3), c.get("cam_min", 460.0)]).encode()).hexdigest()[:8]
            cache = pasta_pub / f"{c['id']}.cam-{chave}.json"            # muda a região/parâmetro → refaz o rastreio
            if cache.exists():
                cam_track = json.loads(cache.read_text())
            else:
                cam_track = rastreio.rastrear(fonte, c["a"], c["b"], reg, k=c.get("cam_k", 3.3),
                                              minimo=c.get("cam_min", 460.0))
                cache.write_text(json.dumps(cam_track))
            if not cam_track:
                # sem rosto detectado (trecho curto/rosto de perfil): caixa fixa = a própria região, recortada em 1,5:1
                rx, ry, rw, rh = reg
                w = min(rw, rh * 1.5); h = w / 1.5
                cam_track = [[0.0, *norm_caixa([rx + (rw - w) / 2, ry + (rh - h) * 0.3, w, h])]]
                print(f"aviso: {c['id']}: rosto não detectado → caixa fixa da região {reg}")
            if c.get("velocidade", 1.0) != 1.0:                 # replay: tempo da cena = tempo da fonte / velocidade
                cam_track = [[round(k[0] / c["velocidade"], 3), *k[1:]] for k in cam_track]
            cam = cam_track[0][1:]
        jogo = norm_caixa(caixas[c["jogo"]]) if c.get("jogo") else None
        narr = c.get("narra")
        dnarr = narracao.duracao(vozes[narr]) if narr else 0.0
        if tipo in ("titulo", "fim"):
            png = pasta_pub / f"{c['id']}.png"
            congelar(fonte, c["congelar"], png)
            dur = max(c["dur"], dnarr + 0.8)
            item.update({"still": rel(png), "cam": cam, "jogo": jogo, "texto": c.get("texto"), "destaque": c.get("destaque"),
                         "placar": c.get("placar")})
        else:
            a, b = c["a"], c["b"]
            vel = c.get("velocidade", 1.0)
            dur = (b - a) / vel
            if narr and dur < dnarr + PAD_NARRA + 0.1:
                raise SystemExit(f"{c['id']}: ponte de {dur:.2f}s é curta para a narração de {dnarr:.2f}s")
            mp4 = pasta_pub / f"{c['id']}.mp4"
            cortar(fonte, a, b, mp4)
            leg = []
            base_fala = c["audio"][0] if c.get("audio") else a       # replay: falas no tempo do ÁUDIO usado
            for fl in c.get("falas", []):
                leg += blocos(palavras_da_fala(fl[0], fl[1], fl[2], fl[3] if len(fl) > 3 else None), base_fala, dur)
            audio_ext = None
            if c.get("audio"):
                wav = pasta_pub / f"{c['id']}.audio.wav"
                cortar_audio(fonte, c["audio"][0], c["audio"][1], wav)
                audio_ext = rel(wav)
            legj = [{"ini": fr(max(0, s - a)), "fim": fr(min(e, b) - a), "texto": txt} for txt, s, e in c.get("falas_jogo", [])]
            item["clipe"] = {"id": c["id"], "src": rel(mp4), "fonte": r["fonte"], "trechos_abs": [[a, b]],
                             "legendas": leg, "legendasJogo": legj, "cam": cam, "jogo": jogo,
                             "layout": c.get("layout", "dividido"), "zooms": c.get("zoom", []),
                             "criador": c.get("criador", r.get("criador", "")), "camTrack": cam_track,
                             "velocidade": vel, "audioExterno": audio_ext,
                             "mudo": [[round(x - a, 3), round(y - a, 3)] for x, y in c.get("mudo", [])],
                             "selo": c.get("selo"),
                             "repeticao": bool(c.get("repeticao")), "largura_fonte": W_FONTE, "altura_fonte": H_FONTE}
        item["duracao"] = fr(dur)
        if tipo in ("gancho", "clipe", "ponte") and c.get("texto"):
            item.update({"texto": c["texto"], "destaque": c.get("destaque")})
        for nome, quando, vol in c.get("sfx", []):                 # efeitos pedidos pela cena (s da cena)
            sfx.append({"src": rel(sns[nome]), "inicio": t + fr(quando), "volume": vol})
        if c.get("rotulo"):
            item["rotulo"] = c["rotulo"]
            # o whoosh termina ANTES da narração começar (no 1º teste ele mascarava a 1ª palavra da fala)
            sfx.append({"src": rel(sns["whoosh"]), "inicio": max(0, t - 16), "volume": 0.32})
        if narr:
            ini_n = t + fr(PAD_NARRA if tipo == "ponte" else 0.35)
            pals = palavras_narracao(vozes[narr], r["narracao"][narr])
            falas.append({"id": narr, "src": rel(vozes[narr]), "inicio": ini_n, "dur": fr(dnarr), "texto": r["narracao"][narr],
                          # no título o texto grande já diz a frase → sem legenda duplicada
                          "legendas": [] if tipo == "titulo" else blocos(pals, 0.0, dnarr)})
        if tipo in ("ponte", "titulo", "fim"):
            trilha.append([t, t + fr(dur)])
        if tipo == "titulo" or (tipo == "gancho" and c.get("texto")):
            sfx.append({"src": rel(sns["impacto"]), "inicio": t, "volume": 0.9 if tipo == "titulo" else 0.6})
        if tipo == "fim":
            sfx.append({"src": rel(sns["congela"]), "inicio": t, "volume": 0.6})
            sfx.append({"src": rel(sns["placar"]), "inicio": t + fr(0.45), "volume": 0.8})
        cenas.append(item)
        cl_ = item.get("clipe") or {}
        if cl_.get("camTrack"):
            ultimo_cam = cl_["camTrack"][-1][1:]
        elif cl_.get("cam"):
            ultimo_cam = cl_["cam"]
        t += fr(dur)

    dados = {"id": rid, "titulo": r["titulo"], "fps": FPS, "largura": 1080, "altura": 1920, "duracao": t,
             "voz": voz, "aliases_pronuncia": r.get("aliases_pronuncia", {}), "cenas": cenas, "falas": falas, "sfx": sfx,
             "trilha": {"src": rel(sns["trilha-misterio"]), "janelas": trilha}}
    DADOS.mkdir(parents=True, exist_ok=True)
    saida = DADOS / f"{rid}.json"
    saida.write_text(json.dumps(dados, ensure_ascii=False, indent=1))
    print(f"{saida}  {t / FPS:.1f}s  {len(cenas)} cenas  narração={voz}")
    return saida


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("roteiro", type=Path)
    ap.add_argument("--voz", default="provisoria", choices=["provisoria", "elevenlabs"])
    ap.add_argument("--confirmar-gasto", action="store_true")
    a = ap.parse_args(argv)
    preparar(a.roteiro, a.voz, a.confirmar_gasto)


if __name__ == "__main__":
    main()
