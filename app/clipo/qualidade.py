"""Controle de qualidade OBRIGATÓRIO antes de qualquer exportação final (só leitura: não altera o vídeo).

Verificações (cada uma vira um item aprovado/reprovado no relatório; uma reprovação bloqueia a entrega):
  formato     1080×1920 (ou o informado), vertical, 60 fps, H.264 + AAC
  duracao     vídeo × áudio × roteiro (dados do Remotion), tolerância de 0,15 s
  marca       marca oficial em TODOS os quadros, na posição/tamanho esperados, opacidade constante (sem piscar)
  marca_dupla nenhuma segunda marca em outro lugar/tamanho (amostra 2 quadros/s)
  pretas      nenhuma tela preta acidental (≥ 0,1 s)
  audio       sem saturação (amostras cortadas), pico real ≤ −1 dBTP, −14 LUFS ± 1,5
  voz         narração audível e no mesmo nível do resto; nunca por cima de um clipe (reação do streamer)
  legendas    palavras da legenda × palavras ouvidas pelo Whisper no áudio final (deslocamento mediano ≤ 0,25 s)
  duplicados  nenhum trecho da fonte usado duas vezes no vídeo (o teaser pode repetir de propósito)
  direitos    toda fonte pertence a criador marcado como autorizado em memoria/criadores.json

Uso:  python -m clipo.qualidade video.mp4 [--dados app/editor-remotion/src/dados/<id>.json] [--sem-legendas]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import unicodedata
from pathlib import Path

import numpy as np

from .config import ROOT, bin_path
from . import marca_check

# Posição da marca por formato (px no quadro final). 9:16 dividido = costura webcam/jogo, centro-esquerdo.
# Outros tamanhos: proporcional à referência do mesmo formato.
POSICOES = {
    (1080, 1920): (415, 753, 250),
    (1920, 1080): (1640, 40, 240),
}

# pasta em 01_Lives → nome do criador em memoria/criadores.json
PASTA_CRIADOR = {
    "tony-": "Tonyboy",
    "tonyboy-": "Tonyboy",          # modo produção (pastas pelo nome do canal)
    "davyjones-": "Davy Jones (GameplayRJ)",
    "paulinho-": "Paulinho o LOKO",
    "kosky-": "Kosky",
    "blackoutz-": "BlackoutZ",
}
# compilações autorizadas com VÁRIOS criadores: pasta → id em criadores.json["criadores"]["_fontes_compilacao"];
# o criador de cada trecho vem do próprio clipe ("criador") e também precisa estar autorizado (CLIPØ Stories)
COMPILACOES = {"snakegta6-": "WfaH3xD1lSY"}


def posicao_marca(w: int, h: int) -> tuple[int, int, int]:
    if (w, h) in POSICOES:
        return POSICOES[(w, h)]
    ref = (1080, 1920) if h > w else (1920, 1080)
    x, y, l = POSICOES[ref]
    k = w / ref[0]
    return round(x * k), round(y * k), round(l * k)


def _item(nome, ok, **det):
    return {"nome": nome, "ok": bool(ok), **det}


def sonda(video: Path) -> dict:
    out = subprocess.run([bin_path("ffprobe"), "-v", "error", "-show_entries",
                          "stream=codec_type,codec_name,width,height,r_frame_rate,pix_fmt,sample_rate,channels,duration"
                          ":format=duration", "-of", "json", str(video)], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def checar_formato(info: dict, largura=1080, altura=1920, fps=60.0) -> dict:
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = [s for s in info["streams"] if s["codec_type"] == "audio"]
    n, d = v["r_frame_rate"].split("/")
    f = float(n) / float(d)
    ok = (v["width"], v["height"]) == (largura, altura) and v["height"] > v["width"] and abs(f - fps) < 0.01 \
        and v["codec_name"] == "h264" and v.get("pix_fmt") == "yuv420p" and len(a) == 1 and a[0]["codec_name"] == "aac"
    return _item("formato", ok, resolucao=f"{v['width']}x{v['height']}", fps=round(f, 3), video=v["codec_name"],
                 pix_fmt=v.get("pix_fmt"), audio=[s["codec_name"] for s in a],
                 esperado=f"{largura}x{altura} vertical, {fps:g} fps, h264/yuv420p + 1 faixa aac")


def checar_duracao(info: dict, dados: dict | None, tol=0.15) -> dict:
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dv = float(v.get("duration") or info["format"]["duration"])
    da = float(a["duration"]) if a and a.get("duration") else 0.0
    esperado = dados["duracao"] / dados["fps"] if dados else None
    ok = abs(dv - da) <= tol and (esperado is None or abs(dv - esperado) <= tol)
    return _item("duracao", ok, video_s=round(dv, 3), audio_s=round(da, 3),
                 roteiro_s=round(esperado, 3) if esperado else None)


def checar_marca(video: Path, x, y, l, recortar: bool = False, opacidade: float = 1.0) -> list[dict]:
    # Marca semitransparente (clássico, 85%): o fundo vaza na medição. Calibrado no Pé Grande publicado (marca
    # presente em todos os quadros): mínimo medido 0,861, p1 0,892 → limite 0,80 e variação 0,20. Sumiço (~0) e
    # meia opacidade (~0,5) continuam reprovados.
    lim = {"minimo": 0.9, "variacao_max": 0.08} if opacidade >= 0.999 else {"minimo": 0.8, "variacao_max": 0.2}
    r = marca_check.verificar(video, x, y, l, fps_amostra=None, recortar=recortar, opacidade=opacidade, **lim)
    d = marca_check.procurar_duplicada(video, x, y, l, recortar=recortar)
    return [
        _item("marca", r["aprovado"], quadros_verificados=r["quadros"], quadros_com_falha=r["quadros_com_falha"],
              opacidade_min=round(r["opacidade_min"], 3), variacao=round(r["variacao"], 3), posicao=[x, y, l],
              falhas_exemplo=r["falhas_exemplo"]),
        _item("marca_dupla", not d["duplicada"], ocorrencias=d["ocorrencias"]),
    ]


def checar_marca_rosto(video: Path, x: int, y: int, l: int, fps: float = 2.0, max_frac: float = 0.02) -> dict:
    """A marca d'água nunca pode cobrir o rosto do streamer (erro real do 1º teste do layout 'webcam grande': o rosto
    grande no meio da tela ficava sob a marca). Procura rostos GRANDES (≥120 px, tamanho de webcam ampliada — rosto
    pequeno de personagem do jogo não conta) numa faixa larga em volta da marca, a 2 qps; reprova se > 2% das amostras
    tiverem rosto encostando na marca."""
    from .video_signals import _detect_faces, _face_detector
    h = int(l * 0.45)
    zx, zy, zw, zh = 0, max(0, y - 420), 1080, 840
    esc = 0.5
    sw, sh = int(zw * esc), int(zh * esc)
    raw = subprocess.run([bin_path("ffmpeg"), "-v", "error", "-i", str(video), "-vf",
                          f"fps={fps},crop={zw}:{zh}:{zx}:{zy},scale={sw}:{sh},format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    n = len(raw) // (sw * sh)
    front, prof = _face_detector()
    ruins = []
    for i in range(n):
        g = np.frombuffer(raw[i * sw * sh:(i + 1) * sw * sh], np.uint8).reshape(sh, sw)
        for fx, fy, fw, fh in _detect_faces(g, front, prof):
            ax, ay, aw, ah = fx * zw + zx, fy * zh + zy, fw * zw, fh * zh
            if aw >= 120 and ax < x + l - 20 and ax + aw > x + 20 and y - 40 < ay + ah / 2 < y + h + ah / 2:
                ruins.append(round(i / fps, 1))
                break
    # erro real = rosto PERSISTENTE sob a marca (≥ 2 amostras seguidas = ≥ 1 s); amostra isolada = rosto do jogo/outdoor
    seguidos = [t for t in ruins if round(t + 1 / fps, 1) in ruins or round(t - 1 / fps, 1) in ruins]
    return _item("marca_rosto", not seguidos, amostras=n, com_rosto_sob_marca=len(ruins), persistentes_s=seguidos[:12],
                 regra="marca d'água nunca sobre o rosto do streamer (rosto ≥120 px sob a marca por ≥1 s reprova)")


def checar_pretas(video: Path, permitidas: list[tuple[float, float]] = ()) -> dict:
    err = subprocess.run([bin_path("ffmpeg"), "-hide_banner", "-i", str(video), "-vf",
                          "blackdetect=d=0.1:pic_th=0.98:pix_th=0.06", "-an", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    trechos = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", err)]
    acidentais = [t for t in trechos if not any(p0 <= t[0] and t[1] <= p1 for p0, p1 in permitidas)]
    return _item("pretas", not acidentais, trechos=[[round(a, 2), round(b, 2)] for a, b in acidentais])


def _pcm(video: Path, sr=48000) -> np.ndarray:
    raw = subprocess.run([bin_path("ffmpeg"), "-v", "error", "-i", str(video), "-vn", "-ac", "2", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)


def _ebur128(video: Path) -> tuple[dict, np.ndarray]:
    """Resumo (I, LRA, pico real) + loudness momentânea (M) a cada 100 ms."""
    err = subprocess.run([bin_path("ffmpeg"), "-hide_banner", "-nostats", "-v", "verbose", "-i", str(video), "-vn", "-af",
                          "ebur128=peak=true:framelog=verbose", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    m = np.array([[float(t), float(v)] for t, v in re.findall(r"t:\s*([\d.]+)\s+TARGET:[^M]*M:\s*(-?[\d.inf]+)", err)
                  if v not in ("-inf", "inf")]) if "M:" in err else np.zeros((0, 2))
    resumo = err[err.rfind("Summary:"):]
    g = lambda pat: float(re.search(pat, resumo).group(1)) if re.search(pat, resumo) else None  # noqa: E731
    return {"I": g(r"I:\s+(-?[\d.]+) LUFS"), "LRA": g(r"LRA:\s+([\d.]+) LU"), "pico": g(r"Peak:\s+(-?[\d.]+) dBFS")}, m


def checar_audio(video: Path, alvo=-14.0, tol=1.5, pico_max=-1.0) -> tuple[dict, np.ndarray]:
    x = _pcm(video)
    cheio = np.abs(x) >= 0.999
    # saturação = 3+ amostras seguidas no teto (um pico isolado no teto não é corte audível)
    seq = 0
    if cheio.any():
        c = cheio.any(1).astype(np.int8)
        borda = np.diff(np.concatenate([[0], c, [0]]))
        ini, fim = np.where(borda == 1)[0], np.where(borda == -1)[0]
        seq = int(((fim - ini) >= 3).sum())
    r, mom = _ebur128(video)
    ok = seq == 0 and r["pico"] is not None and r["pico"] <= pico_max and r["I"] is not None and abs(r["I"] - alvo) <= tol
    return _item("audio", ok, lufs=r["I"], pico_real_dbtp=r["pico"], lra=r["LRA"], trechos_saturados=seq,
                 esperado=f"{alvo:g} ± {tol:g} LUFS, pico ≤ {pico_max:g} dBTP, 0 saturações"), mom


def _cenas_clipe(dados: dict) -> list[tuple[float, float]]:
    f = dados["fps"]
    return [(c["inicio"] / f, (c["inicio"] + c["duracao"]) / f) for c in dados["cenas"] if c["tipo"] in ("clipe", "gancho")]


NUMEROS = {"0": "zero", "1": "um", "2": "dois", "3": "tres", "4": "quatro", "5": "cinco", "6": "seis", "7": "sete",
           "8": "oito", "9": "nove", "10": "dez"}


TERMOS_CRITICOS = ("gta",)


def _palavras(txt: str) -> list[str]:
    out = []
    for w in re.findall(r"[\wÀ-ÿ]+", txt):
        n = _norm(w)
        out.append(NUMEROS.get(n, n))
    return [w for w in out if w]


def _wer(ref: list[str], hip: list[str]) -> float:
    d = np.zeros((len(ref) + 1, len(hip) + 1), int)
    d[:, 0], d[0, :] = range(len(ref) + 1), range(len(hip) + 1)
    for i in range(1, len(ref) + 1):
        for j in range(1, len(hip) + 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1, d[i - 1, j - 1] + (ref[i - 1] != hip[j - 1]))
    return d[-1, -1] / max(1, len(ref))


def ouvir(video: Path) -> dict:
    """Transcrição (Whisper, com tempo por palavra) do áudio FINAL — usada para pronúncia e legendas."""
    from .config import AnalysisConfig
    from .transcribe import transcribe
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / f"qc-{video.stem}-{video.stat().st_mtime_ns}.wav"
        subprocess.run([bin_path("ffmpeg"), "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                       check=True)
        return transcribe(wav, AnalysisConfig().whisper_model)


def checar_voz(dados: dict | None, mom: np.ndarray, ouvido: dict | None = None, faixa=(-24.0, -10.0), dif_max=6.0,
               erro_max=0.15) -> dict:
    """Narração: volume (absoluto e relativo aos clipes), pronúncia (Whisper × texto) e nunca por cima de clipe."""
    if not dados or not dados.get("falas"):
        return _item("voz", True, nota="vídeo sem narração")
    f = dados["fps"]
    clipes = _cenas_clipe(dados)
    det, ok = [], True
    em_clipe = np.array([any(a <= t < b for a, b in clipes) for t in mom[:, 0]], bool) if len(mom) else None
    ref = float(np.median(mom[em_clipe, 1])) if em_clipe is not None and em_clipe.any() else None
    palavras = [(w["w"], w["s"]) for s in (ouvido or {}).get("segmentos", []) for w in s["words"]]
    for fl in dados["falas"]:
        a, b = fl["inicio"] / f, (fl["inicio"] + fl["dur"]) / f
        sel = mom[(mom[:, 0] >= a + 0.4) & (mom[:, 0] <= b)][:, 1] if len(mom) else np.array([])
        nivel = float(np.median(sel)) if len(sel) else None
        sobre = [round(max(a, c0), 2) for c0, c1 in clipes if a < c1 - 0.05 and c0 + 0.05 < b]
        hip = " ".join(w for w, t in palavras if a - 0.3 <= t <= b + 0.3)
        # nomes próprios que a transcrição escreve diferente ("Cellbit" → "Selbit"): o roteiro declara as grafias
        for certo, variantes in (dados.get("aliases_pronuncia") or {}).items():
            for v in variantes:
                hip = re.sub(rf"\b{re.escape(v)}\b", certo, hip, flags=re.I)
        erro = _wer(_palavras(fl.get("texto", "")), _palavras(hip)) if ouvido is not None and fl.get("texto") else None
        # termos que NÃO podem sair errados mesmo com erro geral baixo (medido: "GTA" → "Geta"/"Reta")
        faltando = [w for w in TERMOS_CRITICOS if ouvido is not None and w in _palavras(fl.get("texto", ""))
                    and w not in _palavras(hip)]
        bom = nivel is not None and faixa[0] <= nivel <= faixa[1] and (ref is None or abs(nivel - ref) <= dif_max) \
            and not sobre and (erro is None or erro <= erro_max) and not faltando
        ok &= bom
        det.append({"texto": fl.get("texto", ""), "ouvido": hip if ouvido is not None else None,
                    "erro_pronuncia": erro if erro is None else round(erro, 3), "termos_errados": faltando, "inicio_s": round(a, 2),
                    "lufs_momentaneo": nivel if nivel is None else round(nivel, 1), "sobre_clipe_em_s": sobre, "ok": bom})
    return _item("voz", ok, nivel_clipes_lufs=ref if ref is None else round(ref, 1), falas=det,
                 regra=f"narração entre {faixa[0]:g} e {faixa[1]:g} LUFS, até {dif_max:g} LU do nível dos clipes, "
                       f"pronúncia com erro ≤ {erro_max:.0%} (Whisper), nunca durante um clipe")


def _norm(w: str) -> str:
    w = unicodedata.normalize("NFKD", w.lower())
    return re.sub(r"[^a-z0-9]", "", "".join(ch for ch in w if not unicodedata.combining(ch)))


def legendas_esperadas(dados: dict) -> list[tuple[str, float]]:
    """(palavra, instante em s no vídeo final) para cada palavra de legenda das cenas de clipe."""
    f, out = dados["fps"], []
    for c in dados["cenas"]:
        if c["tipo"] not in ("clipe", "gancho"):
            continue
        desloc = c.get("inicioClipe", 0) or 0
        for bloco in c["clipe"].get("legendas", []):
            for p in bloco["palavras"]:
                t = (c["inicio"] + p["s"] - desloc) / f
                if c["inicio"] / f <= t < (c["inicio"] + c["duracao"]) / f and _norm(p["w"]):
                    out.append((_norm(p["w"]), t))
    return out


def _envelope(y: np.ndarray, sr: int, hop: float = 0.01) -> np.ndarray:
    h = int(sr * hop)
    n = len(y) // h
    e = np.log10(np.sqrt((y[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-4)
    d = np.maximum(np.diff(e, prepend=e[:1]), 0)          # ataques (início de sílabas, tiros, risadas)
    return (d - d.mean()) / (d.std() + 1e-9)


def _audio(arquivo: Path, ini: float, dur: float, sr: int = 16000) -> np.ndarray:
    raw = subprocess.run([bin_path("ffmpeg"), "-v", "error", "-ss", f"{ini:.3f}", "-t", f"{dur:.3f}", "-i", str(arquivo),
                          "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def alinhamento_clipes(video: Path, dados: dict, busca=0.5) -> list[dict]:
    """Para cada cena de clipe: atraso entre o áudio no vídeo final e o áudio do sub-clipe de origem (que é a régua
    de tempo das legendas). Atraso ≈ 0 → legendas no lugar."""
    f, out = dados["fps"], []
    pub = ROOT / "app/editor-remotion/public"
    for c in dados["cenas"]:
        if c["tipo"] not in ("clipe", "gancho") or not c["clipe"].get("src"):
            continue
        dur = min(c["duracao"] / f, 12.0)
        ini_v, ini_s = c["inicio"] / f + 0.3, (c.get("inicioClipe", 0) or 0) / f + 0.3
        ev = _envelope(_audio(video, ini_v, dur - 0.3), 16000)
        es = _envelope(_audio(pub / c["clipe"]["src"], ini_s, dur - 0.3), 16000)
        n = min(len(ev), len(es))
        if n < 100:
            continue
        ev, es = ev[:n], es[:n]
        L = int(busca / 0.01)
        cors = [(k, float(np.dot(ev[max(0, k):n + min(0, k)], es[max(0, -k):n - max(0, k)]) / n)) for k in range(-L, L + 1)]
        k, cor = max(cors, key=lambda x: x[1])
        out.append({"clipe": c["clipe"].get("id"), "inicio_s": round(c["inicio"] / f, 2), "atraso_s": round(k * 0.01, 3),
                    "correlacao": round(cor, 3)})
    return out


def checar_legendas(video: Path, dados: dict | None, ouvido: dict | None = None, atraso_max=0.05, cor_min=0.25,
                    janela=1.0, mediana_max=0.25) -> dict:
    """Bloqueante: o áudio de cada clipe precisa estar alinhado ao sub-clipe de origem (régua das legendas).
    Complementar: palavras da legenda × palavras que o Whisper ouve no áudio final (só bloqueia com ≥ 8 casadas)."""
    if not dados:
        return _item("legendas", True, nota="sem roteiro: legendas não verificadas")
    esperadas = legendas_esperadas(dados)
    if not esperadas:
        return _item("legendas", True, nota="vídeo sem legendas")
    alin = alinhamento_clipes(video, dados)
    ok_alin = bool(alin) and all(abs(a["atraso_s"]) <= atraso_max and a["correlacao"] >= cor_min for a in alin)
    difs = []
    if ouvido is not None:
        ouvidas = [(_norm(w["w"]), w["s"]) for s in ouvido["segmentos"] for w in s["words"] if _norm(w["w"])]
        for w, t in esperadas:
            cand = [abs(s - t) for ww, s in ouvidas if ww == w and abs(s - t) <= janela]
            if cand:
                difs.append(min(cand))
    med = float(np.median(difs)) if difs else None
    ok_pal = len(difs) < 8 or med <= mediana_max
    return _item("legendas", ok_alin and ok_pal, palavras_legenda=len(esperadas), alinhamento=alin,
                 palavras_casadas=len(difs), desloc_mediano_s=med if med is None else round(med, 3),
                 regra=f"áudio de cada clipe a ≤ {atraso_max * 1000:.0f} ms da origem (correlação ≥ {cor_min:g}); "
                       f"com ≥ 8 palavras casadas pelo Whisper, deslocamento mediano ≤ {mediana_max:g} s")


def _hms(x) -> float:
    if isinstance(x, (int, float)):
        return float(x)
    h, r = x.split("h") if "h" in x else ("0", x)
    m, s = r.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def fontes(dados: dict) -> list[dict]:
    """Trechos de fonte usados por cena de clipe (teaser marcado como repetição permitida)."""
    out = []
    for c in dados["cenas"]:
        clips = [(c["clipe"], False)] if c["tipo"] in ("clipe", "gancho") else \
            [(fl["clipe"], True) for fl in c.get("flashes", [])] if c["tipo"] == "teaser" else []
        for cl, teaser in clips:
            trs = cl.get("trechos_abs") or [[a, b] for a, b in cl.get("trechos", [])]
            for a, b in trs:
                out.append({"id": cl.get("id"), "fonte": cl.get("fonte", ""), "a": _hms(a), "b": _hms(b),
                            "teaser": teaser or bool(cl.get("repeticao")), "criador": cl.get("criador")})
    return out


def checar_duplicados(dados: dict | None, outros: list[dict] = ()) -> dict:
    if not dados:
        return _item("duplicados", True, nota="sem roteiro: não verificado")
    us = [u for u in fontes(dados) if not u["teaser"]]
    conflitos = []
    for i, u in enumerate(us):
        for v in us[i + 1:]:
            if u["fonte"] == v["fonte"] and u["a"] < v["b"] and v["a"] < u["b"] and u["id"] != v["id"]:
                conflitos.append(f"{u['id']} × {v['id']}")
        for od in outros:
            for v in fontes(od):
                if not v["teaser"] and u["fonte"] == v["fonte"] and u["a"] < v["b"] and v["a"] < u["b"]:
                    conflitos.append(f"{u['id']} × {od['id']}:{v['id']}")
    return _item("duplicados", not conflitos, trechos=len(us), conflitos=sorted(set(conflitos)))


def checar_direitos(dados: dict | None) -> dict:
    if not dados:
        return _item("direitos", False, nota="sem roteiro não há como provar a origem do material → bloqueado")
    trechos = fontes(dados)
    if not trechos:
        return _item("direitos", True, fontes=[])
    cadastro = ROOT / "memoria/criadores.json"
    if not cadastro.is_file():
        return _item("direitos", False, nota="cadastro local de criadores indisponível", fontes=[])
    cad = json.loads(cadastro.read_text())["criadores"]
    det, ok = [], True
    for u in trechos:
        pasta = Path(u["fonte"]).parts[1] if len(Path(u["fonte"]).parts) > 1 else u["fonte"]
        nome = next((n for p, n in PASTA_CRIADOR.items() if pasta.startswith(p)), None)
        comp = next((i for p, i in COMPILACOES.items() if pasta.startswith(p)), None)
        comp_ok = bool(comp and cad.get("_fontes_compilacao", {}).get(comp, {}).get("autorizado"))
        if nome is None and comp_ok:
            nome = u.get("criador")
        # usuário autorizou TODOS os streamers da compilação: sem nome confirmado ainda, vale a autorização da fonte
        aut = bool(nome and cad.get(nome, {}).get("autorizado")) or (comp_ok and not u.get("criador"))
        nome = nome or ("não identificado (autorizado pela compilação)" if comp_ok else None)
        ok &= aut
        det.append({"id": u["id"], "pasta": pasta, "criador": nome, "autorizado": aut})
    unicos = {d["id"]: d for d in det}
    return _item("direitos", ok, fontes=list(unicos.values()))


def controlar(video: Path, dados_json: Path | None = None, legendas: bool = True, outros: list[Path] = (),
              posicao: tuple[int, int, int] | None = None, marca_cfg: dict | None = None) -> dict:
    video = Path(video)
    dados = json.loads(Path(dados_json).read_text()) if dados_json else None
    info = sonda(video)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    larg, alt = (dados["largura"], dados["altura"]) if dados else (1080, 1920)
    x, y, l = posicao or posicao_marca(v["width"], v["height"])
    itens = [checar_formato(info, larg, alt, dados["fps"] if dados else 60.0), checar_duracao(info, dados)]
    itens += checar_marca(video, x, y, l, **(marca_cfg or {}))
    itens.append(checar_marca_rosto(video, x, y, l))
    itens.append(checar_pretas(video))
    au, mom = checar_audio(video)
    ouvido = ouvir(video) if dados and legendas and (dados.get("falas") or legendas_esperadas(dados)) else None
    itens += [au, checar_voz(dados, mom, ouvido)]
    itens.append(checar_legendas(video, dados, ouvido) if legendas else
                 _item("legendas", True, nota="pulado (--sem-legendas)"))
    itens += [checar_duplicados(dados, [json.loads(Path(o).read_text()) for o in outros]), checar_direitos(dados)]
    from .direcao_voz import NARRACAO_ATIVA
    if dados and dados.get("falas") and not NARRACAO_ATIVA:
        itens.append(_item("narracao", False, nota="vídeo tem narração por IA, que está DESATIVADA no CLIPØ"))
    return {"video": str(video), "dados": str(dados_json) if dados_json else None,
            "aprovado": all(i["ok"] for i in itens), "reprovados": [i["nome"] for i in itens if not i["ok"]],
            "itens": itens}


def resumo(r: dict) -> str:
    linhas = [f"{'APROVADO' if r['aprovado'] else 'REPROVADO'} — {Path(r['video']).name}"]
    for i in r["itens"]:
        extra = {k: v for k, v in i.items() if k not in ("nome", "ok", "falas", "fontes", "falhas_exemplo", "regra",
                                                          "esperado", "ocorrencias")}
        linhas.append(f"  {'✔' if i['ok'] else '✘'} {i['nome']:<11} {json.dumps(extra, ensure_ascii=False, default=lambda o: o.item() if hasattr(o, "item") else str(o))}")
    return "\n".join(linhas)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Controle de qualidade obrigatório (CLIPØ)")
    ap.add_argument("video", type=Path)
    ap.add_argument("--dados", type=Path, help="JSON do roteiro do Remotion (src/dados/<id>.json)")
    ap.add_argument("--outros", type=Path, nargs="*", default=[], help="outros roteiros para checar trechos repetidos")
    ap.add_argument("--sem-legendas", action="store_true")
    ap.add_argument("--json", type=Path, help="salvar o relatório completo neste arquivo")
    a = ap.parse_args(argv)
    r = controlar(a.video, a.dados, not a.sem_legendas, a.outros)
    print(resumo(r))
    if a.json:
        a.json.write_text(json.dumps(r, ensure_ascii=False, indent=2, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    raise SystemExit(0 if r["aprovado"] else 1)


if __name__ == "__main__":
    main()
