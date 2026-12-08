"""Fase 2 (versão mínima): render de UM corte vertical 1080×1920.

Layout por cena (vídeos editados trocam o formato da webcam no meio do corte):
  • "webcam": webcam em cima (1080×720, inteira, sem cortar o rosto, com fundo desfocado)
              e gameplay embaixo (1080×1200, recorte central que evita a webcam).
  • "rosto":  câmera em tela cheia/ampliada → recorte vertical 9:16 centrado no rosto.
  • "jogo":   cena sem webcam → quadro inteiro 16:9 no meio, sobre fundo desfocado (nada é cortado).
Legenda ASS palavra a palavra (palavra falada em destaque), marca d'água oficial (R4),
áudio original com loudnorm −14 LUFS, H.264/AAC.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import numpy as np

from .config import IDENTIDADE_DIR, bin_path
from .ingest import VideoInfo
from .webcam import detect_webcam, face_key

OUT_W, OUT_H = 1080, 1920
TOP_H = 720                     # faixa da webcam
BOT_H = OUT_H - TOP_H           # faixa da gameplay (1200)
SUB_Y = 1400                    # centro vertical da legenda (fora dos 20% inferiores dos apps)
PLAN_FPS = 8.0                  # amostragem para planejar o layout
PLAN_W = 320

WATERMARK = IDENTIDADE_DIR / "marca-dagua.png"
# Preset v3 (feedback do 1º corte publicado, 2026-11-18): mesmo tamanho e posição do v2 (~25% da
# largura, centralizada, 16 px abaixo da divisão), mas SEM fundo: nada de caixa escura, véu ou
# desfoque — a logo vai direto sobre o gameplay, usando o alfa do PNG original (que já é transparente;
# o fundo escuro vinha só deste filtro). O PNG original nunca é alterado: as margens transparentes
# são recortadas só no filtro do FFmpeg.
WM_WIDTH_FRAC = 0.25            # largura da parte VISÍVEL da logo
WM_GAP = 16                     # px abaixo da divisão (pedido: 12–20 px)
WM_OPACITY = 0.85

FONT = "Avenir Next"

#: PRÉVIA (2026-11-19, pedido do usuário) — elementos SOBREPOSTOS apenas; webcam/gameplay não mudam.
#: Título rosa sobre a divisão webcam|gameplay; marca ~22% menor e um pouco à esquerda; legenda ~12% menor e mais baixa.
#: Só vale quando `estilo` é passado a render_clip; sem ele, o render é idêntico ao aprovado (visual v3).
ESTILO_TITULO_V1 = {"titulo_fonte": "Futura Condensed ExtraBold", "titulo_bold": True, "titulo_tam": 96, "titulo_cor": "&H00A53EFF",
                    "titulo_contorno": 6, "titulo_sombra": 4, "titulo_max_chars": 18, "titulo_condensado": 100,
                    "sub_tam": 74, "sub_y": 1460, "wm_escala": 0.78, "wm_dx": 110, "wm_gap_titulo": 14}


#: Prévia 2 (feedback 2026-11-19): título desenhado em PNG (clipo.titulo — degradê rosa, contorno, sombra, emoji),
#: ~10% menor; marca 20% menor que o v3, mais à esquerda, opaca e com sombra suave NO FORMATO da logo (sem caixa);
#: legenda Avenir Next Demi Bold, contorno fino, um pouco menor e mais baixa.
ESTILO_TITULO_V2 = {**ESTILO_TITULO_V1, "titulo_modo": "png", "sub_tam": 70, "sub_y": 1480,
                    "sub_fonte": "Avenir Next Demi Bold", "sub_bold": False, "sub_contorno": 4.5, "sub_sombra": 2,
                    "sub_espaco": 1, "wm_escala": 0.80, "wm_dx": 130, "wm_gap_titulo": 6, "wm_opacidade": 1.0,
                    "wm_sombra": (0.55, 5)}


#: Prévia 4 (layout v3 APROVADO pelo usuário + 2 ajustes): marca 70 px mais à esquerda; legenda em Poppins SemiBold
#: (OFL, `05_Identidade/fontes/`, carregada via fontsdir — nada instalado no sistema), espaçamento e contorno refinados.
ESTILO_TITULO_V3 = {**ESTILO_TITULO_V2, "wm_dx": 200, "sub_fonte": "Poppins SemiBold", "sub_bold": False,
                    "sub_tam": 66, "sub_espaco": 1.5, "sub_contorno": 4, "sub_sombra": 2.5, "sub_blur": 0.7,
                    "sub_fontsdir": str(IDENTIDADE_DIR / "fontes")}


def _quebrar_titulo(txt: str, max_chars: int) -> list[str]:
    palavras, linhas, cur = txt.upper().split(), [], ""
    for w in palavras:
        if cur and len(cur) + 1 + len(w) > max_chars and len(linhas) < 1:
            linhas.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    return linhas + [cur]


def titulo_caixa(estilo: dict | None) -> tuple[int, int] | None:
    """(topo, base) aproximados do título em px, centrado na divisão (TOP_H)."""
    if estilo and estilo.get("titulo_png_h"):
        return TOP_H - estilo["titulo_png_h"] // 2, TOP_H + estilo["titulo_png_h"] // 2
    if not estilo or not estilo.get("titulo"):
        return None
    n = len(_quebrar_titulo(estilo["titulo"], estilo["titulo_max_chars"]))
    meia = int(n * estilo["titulo_tam"] * 1.08 / 2) + estilo["titulo_contorno"]
    return TOP_H - meia, TOP_H + meia
COR_TEXTO = "&H00FFFFFF"        # branco (ASS: &HAABBGGRR)
COR_DESTAQUE = "&H00FF5BC6"     # roxo-rosa GTA 6/CLIPØ #C65BFF na palavra falada (antes: amarelo &H0033D4FF)
COR_CONTORNO = "&H00000000"


# ------------------------------------------------------------------ planejamento do layout
def _frames(path: str, start: float, dur: float, fps: float, width: int, height: int):
    cmd = [bin_path("ffmpeg"), "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}",
           "-i", path, "-t", f"{dur:.3f}", "-an", "-vf", f"fps={fps},scale={width}:{height}",
           "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (width * height * 3)
    return np.frombuffer(raw[: n * width * height * 3], np.uint8).reshape(n, height, width, 3)


def _refine_cut(path: str, t0: float, t1: float, fps: float) -> float:
    """Acha o quadro exato da troca de cena entre t0 e t1 (decodifica só esse trecho)."""
    fr = _frames(path, t0, max(t1 - t0, 1.0 / fps) + 1.0 / fps, fps, 160, 90).astype(np.float32)
    if len(fr) < 2:
        return t1
    d = np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2, 3))
    return t0 + (int(np.argmax(d)) + 1) / fps


def plan_layout(info: VideoInfo, start: float, end: float) -> list[dict]:
    """Divide o corte em cenas e escolhe o layout de cada uma. Tempos relativos ao início."""
    import cv2

    from .video_signals import _CutDetector, _detect_faces, _face_detector

    ph = int(round(PLAN_W * info.height / info.width / 2) * 2)
    frames = _frames(info.path, start, end - start, PLAN_FPS, PLAN_W, ph)
    front, prof = _face_detector()
    cutdet = _CutDetector(PLAN_FPS)
    cuts, faces, edges = [0.0], [], []
    for i, rgb in enumerate(frames):
        t = i / PLAN_FPS
        if i and cutdet(i, rgb) and t - cuts[-1] >= 0.5:
            cuts.append(t)
        elif i == 0:
            cutdet(i, rgb)
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        faces.append(_detect_faces(gray, front, prof))
        edges.append(cv2.Canny(gray, 60, 150) > 0)
    dur = end - start
    # posição exata das trocas de cena (no fps real do vídeo)
    fps_real = info.fps or 30.0
    bounds = [0.0] + [_refine_cut(info.path, start + c - 1 / PLAN_FPS, start + c, fps_real) - start
                      for c in cuts[1:]] + [dur]

    cenas = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        i0, i1 = int(a * PLAN_FPS), max(int(a * PLAN_FPS) + 1, int(b * PLAN_FPS))
        fl = [{"t": i / PLAN_FPS, "boxes": faces[i]} for i in range(i0, min(i1, len(faces)))]
        acc: dict = {}
        for i in range(i0, min(i1, len(faces))):
            for k in {face_key(bx) for bx in faces[i]}:
                s = acc.setdefault(k, [np.zeros(edges[i].shape, np.uint16), 0])
                s[0] += edges[i]; s[1] += 1
        ed = {"keys": np.array(list(acc.keys()), np.int32).reshape(-1, 2),
              "sums": np.stack([v[0] for v in acc.values()]) if acc else np.zeros((0, 1, 1), np.uint16),
              "counts": np.array([v[1] for v in acc.values()], np.int32)}
        cam = detect_webcam(fl, info.width / info.height, ed)
        cena = {"inicio": round(a, 3), "fim": round(b, 3), "deteccao": cam}
        if cam["tipo"] == "sobreposta":
            cena.update(modo="webcam", webcam=[cam["x"], cam["y"], cam["w"], cam["h"]])
        elif cam["tipo"] == "tela_cheia":
            fx, fy, fw, fh = cam["rosto"]
            cena.update(modo="rosto", foco_x=round(fx + fw / 2, 4))
        else:
            cena.update(modo="jogo")
        cenas.append(cena)
    # junta cenas vizinhas com o mesmo layout (evita "pulos" sem necessidade)
    out: list[dict] = []
    for c in cenas:
        p = out[-1] if out else None
        if p and p["modo"] == c["modo"] and (
                c["modo"] == "jogo"
                or (c["modo"] == "rosto" and abs(p["foco_x"] - c["foco_x"]) < 0.05)
                or (c["modo"] == "webcam" and max(abs(u - v) for u, v in zip(p["webcam"], c["webcam"])) < 0.03)):
            p["fim"] = c["fim"]
        else:
            out.append(c)
    return out


# ------------------------------------------------------------------ filtros de vídeo
def _even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


def _layout_filter(c: dict, info: VideoInfo, src: str, dst: str) -> str:
    W, H = info.width, info.height
    blur = "gblur=sigma=28,eq=brightness=-0.12:saturation=1.1"
    if c["modo"] == "webcam":
        x, y, w, h = c["webcam"]
        cx, cy, cw, ch = _even(x * W), _even(y * H), _even(w * W), _even(h * H)
        cw, ch = min(cw, W - cx), min(ch, H - cy)
        # gameplay: recorte central 0,9:1 de altura total, empurrado para longe da webcam
        gw = _even(H * OUT_W / BOT_H)
        gx = (W - gw) / 2
        if cx < W / 2 and cx + cw > gx:
            gx = min(cx + cw, gx + 0.15 * W)
        elif cx >= W / 2 and cx < gx + gw:
            gx = max(cx - gw, gx - 0.15 * W)
        gx = _even(min(max(gx, 0), W - gw))
        game = f"[g{dst}]crop={gw}:{H}:{gx}:0,scale={OUT_W}:{BOT_H}:flags=lanczos,unsharp=5:5:0.3[bot{dst}];"
        perda = 1 - min(cw / ch, OUT_W / TOP_H) / max(cw / ch, OUT_W / TOP_H)
        if perda <= 0.16:
            # formato parecido com a faixa: preenche (corta só as laterais/bordas da webcam, rosto no centro)
            return (f"[{src}]split=2[c{dst}][g{dst}];"
                    f"[c{dst}]crop={cw}:{ch}:{cx}:{cy},scale={OUT_W}:{TOP_H}:force_original_aspect_ratio=increase:"
                    f"flags=lanczos,crop={OUT_W}:{TOP_H},unsharp=5:5:0.5[top{dst}];" + game +
                    f"[top{dst}][bot{dst}]vstack=inputs=2,setsar=1[{dst}]")
        # formato bem diferente (ex.: webcam redonda): inteira, sobre fundo desfocado
        return (f"[{src}]split=3[c1{dst}][c2{dst}][g{dst}];"
                f"[c1{dst}]crop={cw}:{ch}:{cx}:{cy},scale={OUT_W}:{TOP_H}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={OUT_W}:{TOP_H},{blur}[cb{dst}];"
                f"[c2{dst}]crop={cw}:{ch}:{cx}:{cy},scale={OUT_W}:{TOP_H}:force_original_aspect_ratio=decrease:flags=lanczos,"
                f"unsharp=5:5:0.5[cf{dst}];"
                f"[cb{dst}][cf{dst}]overlay=(W-w)/2:(H-h)/2[top{dst}];" + game +
                f"[top{dst}][bot{dst}]vstack=inputs=2,setsar=1[{dst}]")
    if c["modo"] == "rosto":
        # "altura": fração do quadro (a partir do topo) ocupada pela câmera ampliada pela edição
        ch = _even(min(1.0, c.get("altura", 1.0)) * H)
        cw = _even(ch * OUT_W / OUT_H)
        fx = c["foco_x"]
        if isinstance(fx, (list, tuple)):  # rosto se movendo: o recorte acompanha (desliza suave)
            a, b = fx
            d = max(c["fim"] - c["inicio"], 0.01)
            x = f"clip({W}*({a}+({b - a})*min(t/{d:.4f},1))-{cw / 2},0,{W - cw})"
        else:
            x = str(_even(min(max(fx * W - cw / 2, 0), W - cw)))
        return (f"[{src}]crop={cw}:{ch}:x='{x}':y=0,scale={OUT_W}:{OUT_H}:flags=lanczos,"
                f"unsharp=5:5:0.4,setsar=1[{dst}]")
    # jogo: 16:9 inteiro no meio, fundo desfocado
    return (f"[{src}]split=2[b{dst}][f{dst}];"
            f"[b{dst}]scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,crop={OUT_W}:{OUT_H},{blur}[bb{dst}];"
            f"[f{dst}]scale={OUT_W}:-2:flags=lanczos[ff{dst}];"
            f"[bb{dst}][ff{dst}]overlay=0:(H-h)/2,setsar=1[{dst}]")


# ------------------------------------------------------------------ legenda ASS
_PONT_FINAL = re.compile(r"[.!?…]$")


def _ass_time(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def _clean(w: str) -> str:
    w = w.strip().strip("\"“”«»")
    w = re.sub(r"[,;:.…]+$", "", w)          # mantém ? e ! (dão o tom), tira o resto
    return w.upper()


def caption_chunks(transcript: dict, start: float, end: float,
                   max_words: int = 3, max_chars: int = 18) -> list[list[dict]]:
    """Agrupa as palavras em blocos curtos (≤3 palavras / 18 letras), quebrando em
    pontuação e pausas — leitura confortável no celular."""
    words = [dict(w, seg=si) for si, s in enumerate(transcript["segmentos"]) for w in s.get("words", [])
             if w["e"] > start and w["s"] < end and w["w"].strip()]
    chunks, cur = [], []
    for i, w in enumerate(words):
        txt = _clean(w["w"])
        if not txt:
            continue
        if cur:
            n_chars = sum(len(_clean(x["w"])) + 1 for x in cur) + len(txt)
            pausa = w["s"] - cur[-1]["e"]
            if len(cur) >= max_words or n_chars > max_chars or pausa > 0.45 \
                    or w["seg"] != cur[-1]["seg"] \
                    or re.search(r"[.!?…,]$", cur[-1]["w"].strip()):
                chunks.append(cur)
                cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return chunks


def build_ass(transcript: dict, start: float, end: float, estilo: dict | None = None) -> str:
    sub_tam, sub_y = (estilo["sub_tam"], estilo["sub_y"]) if estilo else (84, SUB_Y)
    e0 = estilo or {}
    sub_fonte, sub_bold = e0.get("sub_fonte", FONT), (-1 if e0.get("sub_bold", True) else 0)
    sub_esp, sub_cont, sub_somb = e0.get("sub_espaco", 1), e0.get("sub_contorno", 7), e0.get("sub_sombra", 3)
    sub_blur = f"\\blur{e0['sub_blur']}" if e0.get("sub_blur") else ""
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {OUT_W}
PlayResY: {OUT_H}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: CLIPO,{sub_fonte},{sub_tam},{COR_TEXTO},{COR_TEXTO},{COR_CONTORNO},&H80000000,{sub_bold},0,0,0,100,100,{sub_esp},0,1,{sub_cont},{sub_somb},5,90,90,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    chunks = caption_chunks(transcript, start, end)
    for ci, ch in enumerate(chunks):
        nxt = chunks[ci + 1][0]["s"] - start if ci + 1 < len(chunks) else end - start
        c_end = min(max(ch[-1]["e"] - start + 0.25, ch[0]["s"] - start + 0.6), nxt, end - start)
        for wi, w in enumerate(ch):
            t0 = max(0.0, w["s"] - start) if wi else max(0.0, ch[0]["s"] - start)
            t1 = (ch[wi + 1]["s"] - start) if wi + 1 < len(ch) else c_end
            if t1 - t0 < 0.04:
                continue
            parts = []
            for wj, x in enumerate(ch):
                txt = _clean(x["w"]).replace("{", "(").replace("}", ")")
                parts.append(f"{{\\c{COR_DESTAQUE}}}{txt}{{\\c{COR_TEXTO}}}" if wj == wi else txt)
            pop = "{\\fscx108\\fscy108\\t(0,90,\\fscx100\\fscy100)}" if wi == 0 else ""
            lines.append(f"Dialogue: 0,{_ass_time(t0)},{_ass_time(t1)},CLIPO,,0,0,0,,"
                         f"{{\\pos({OUT_W // 2},{sub_y}){sub_blur}}}{pop}{' '.join(parts)}")
    if estilo and estilo.get("titulo") and estilo.get("titulo_modo") != "png":
        e = estilo
        txt = "\\N".join(_quebrar_titulo(e["titulo"], e["titulo_max_chars"])).replace("{", "(").replace("}", ")")
        head = head.replace("\n[Events]", f"\nStyle: TITULO,{e['titulo_fonte']},{e['titulo_tam']},{e['titulo_cor']},"
                            f"{e['titulo_cor']},&H00000000,&HA0000000,{-1 if e['titulo_bold'] else 0},0,0,0,"
                            f"{e['titulo_condensado']},100,1,0,1,{e['titulo_contorno']},{e['titulo_sombra']},5,40,40,0,1\n"
                            "\n[Events]", 1)
        lines.append(f"Dialogue: 1,{_ass_time(0)},{_ass_time(end - start)},TITULO,,0,0,0,,"
                     f"{{\\pos({OUT_W // 2},{TOP_H})}}{txt}")
    return head + "\n".join(lines) + "\n"


# ------------------------------------------------------------------ áudio
def _loudnorm_params(path: str, start: float, dur: float) -> dict | None:
    cmd = [bin_path("ffmpeg"), "-hide_banner", "-nostats", "-ss", f"{start:.3f}", "-i", path,
           "-t", f"{dur:.3f}", "-vn", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
           "-f", "null", "-"]
    err = subprocess.run(cmd, capture_output=True, text=True).stderr
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", err, re.S)
    return json.loads(m.group(0)) if m else None


# ------------------------------------------------------------------ marca d'água
def _alpha_bbox(png: Path) -> tuple[int, int, int, int]:
    """Área visível (alfa > 20) do PNG: x, y, largura, altura. Só leitura."""
    import cv2

    im = cv2.imread(str(png), cv2.IMREAD_UNCHANGED)
    if im is None or im.ndim < 3 or im.shape[2] < 4:
        h, w = (im.shape[:2] if im is not None else (1, 1))
        return 0, 0, w, h
    ys, xs = np.where(im[:, :, 3] > 20)
    return int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)


def watermark_geometry(png: Path = WATERMARK, estilo: dict | None = None) -> dict:
    bx, by, bw, bh = _alpha_bbox(png)
    w = _even(OUT_W * WM_WIDTH_FRAC * (estilo["wm_escala"] if estilo else 1.0))
    h = _even(w * bh / bw)
    x = (OUT_W - w) // 2 - (estilo["wm_dx"] if estilo else 0)
    y = TOP_H + WM_GAP
    caixa = titulo_caixa(estilo)
    if caixa:                                     # nunca sobrepor o título: logo logo abaixo dele
        y = max(y, caixa[1] + estilo["wm_gap_titulo"])
    return {"crop": (bw, bh, bx, by), "w": w, "h": h, "x": x, "y": y}


def watermark_filter(src: str, wm_in: str, dst: str, png: Path = WATERMARK, estilo: dict | None = None) -> str:
    g = watermark_geometry(png, estilo)
    cw, ch, cx, cy = g["crop"]
    opac = (estilo or {}).get("wm_opacidade", WM_OPACITY)
    sombra = (estilo or {}).get("wm_sombra")
    if sombra:      # sombra suave com o FORMATO da logo (alfa borrado) — não é caixa nem fundo
        alfa, blur = sombra
        return (f"[{wm_in}]crop={cw}:{ch}:{cx}:{cy},scale={g['w']}:{g['h']}:flags=lanczos,format=rgba,"
                f"colorchannelmixer=aa={opac},pad=iw+40:ih+40:20:20:color=black@0,split[wm][ws];"
                f"[ws]colorchannelmixer=rr=0:gg=0:bb=0:aa={alfa},gblur=sigma={blur}[wsh];"
                f"[{src}][wsh]overlay=x={g['x'] - 20}:y={g['y'] - 17}:format=auto[{dst}s];"
                f"[{dst}s][wm]overlay=x={g['x'] - 20}:y={g['y'] - 20}:format=auto[{dst}]")
    return (f"[{wm_in}]crop={cw}:{ch}:{cx}:{cy},scale={g['w']}:{g['h']}:flags=lanczos,format=rgba,"
            f"colorchannelmixer=aa={opac}[wm];"
            f"[{src}][wm]overlay=x={g['x']}:y={g['y']}:format=auto[{dst}]")


def _esc(caminho: str) -> str:
    return str(caminho).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")


# ------------------------------------------------------------------ render
def render_clip(info: VideoInfo, transcript: dict, start: float, end: float, out_mp4: Path,
                plano: list[dict] | None = None, log=print, estilo: dict | None = None) -> dict:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    fps = info.fps or 30.0
    # alinha o corte à grade de quadros para áudio e vídeo baterem
    start = round(start * fps) / fps
    end = round(end * fps) / fps
    dur = end - start
    if plano is None:
        log("Planejando o layout cena a cena…")
        plano = plan_layout(info, start, end)
    for c in plano:  # trocas de cena também na grade de quadros
        c["inicio"], c["fim"] = round(c["inicio"] * fps) / fps, round(c["fim"] * fps) / fps
    plano[-1]["fim"] = dur

    ass_path = out_mp4.with_suffix(".ass")
    ass_path.write_text(build_ass(transcript, start, end, estilo), encoding="utf-8")
    (out_mp4.with_suffix(".layout.json")).write_text(json.dumps(
        [{k: v for k, v in c.items() if k != "deteccao"} for c in plano], ensure_ascii=False, indent=1))

    log("Medindo o volume (loudnorm −14 LUFS)…")
    ln = _loudnorm_params(info.path, start, dur)
    if ln:
        af = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={ln['input_i']}:measured_TP={ln['input_tp']}:"
              f"measured_LRA={ln['input_lra']}:measured_thresh={ln['input_thresh']}:"
              f"offset={ln['target_offset']}:linear=true,aresample=48000")
    else:
        af = "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000"

    ff = bin_path("ffmpeg")
    cmd = [ff, "-hide_banner", "-loglevel", "error", "-stats", "-y"]
    for c in plano:  # uma entrada por cena (busca exata), evita guardar quadros na memória
        cmd += ["-ss", f"{start + c['inicio']:.4f}", "-t", f"{c['fim'] - c['inicio']:.4f}", "-i", info.path]
    ia = len(plano)
    cmd += ["-ss", f"{start:.4f}", "-t", f"{dur:.4f}", "-i", info.path]
    iw = ia + 1
    cmd += ["-i", str(WATERMARK)]
    it = None
    if estilo and estilo.get("titulo_png"):
        it = iw + 1
        cmd += ["-i", str(estilo["titulo_png"])]

    parts = []
    for i, c in enumerate(plano):
        parts.append(_layout_filter(c, info, f"{i}:v", f"s{i}") + f";[s{i}]fps={fps},format=yuv420p[n{i}]")
    concat = "".join(f"[n{i}]" for i in range(len(plano)))
    ass_esc = str(ass_path).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
    graph = ";".join(parts) + (
        f";{concat}concat=n={len(plano)}:v=1:a=0[cat];"
        + watermark_filter("cat", f"{iw}:v", "wmk", estilo=estilo) + ";"
        f"[wmk]subtitles=filename='{ass_esc}'" + (f":fontsdir='{_esc(estilo['sub_fontsdir'])}'"
                                                   if estilo and estilo.get("sub_fontsdir") else "") + (f"[sub];[sub][{it}:v]overlay=x=(W-w)/2:y={TOP_H}-h/2:"
                                                   f"eof_action=repeat:format=auto" if it is not None else "")
        + ",format=yuv420p[v];"
        f"[{ia}:a]{af}[a]")
    cmd += ["-filter_complex", graph, "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-profile:v", "high", "-level", "4.2",
            "-pix_fmt", "yuv420p", "-r", f"{fps}", "-g", f"{int(fps * 2)}",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", "-t", f"{dur:.4f}", str(out_mp4)]
    log(f"Renderizando {len(plano)} cena(s) → {out_mp4.name}…")
    subprocess.run(cmd, check=True)
    return {"mp4": str(out_mp4), "inicio": start, "fim": end, "duracao": dur, "plano": plano,
            "loudnorm_medido": ln}


def plan_preview(info: VideoInfo, start: float, plano: list[dict], out_jpg: Path) -> Path:
    """Folha de conferência: um quadro do meio de cada cena com a webcam marcada."""
    import cv2

    tiles = []
    for c in plano:
        t = start + (c["inicio"] + c["fim"]) / 2
        fr = _frames(info.path, t, 0.05, 20, 480, 270)
        if not len(fr):
            continue
        img = cv2.cvtColor(fr[0], cv2.COLOR_RGB2BGR).copy()
        if c["modo"] == "webcam":
            x, y, w, h = c["webcam"]
            cv2.rectangle(img, (int(x * 480), int(y * 270)), (int((x + w) * 480) - 1, int((y + h) * 270) - 1),
                          (136, 46, 255), 2)
        label = f"{c['inicio']:.2f}-{c['fim']:.2f}s {c['modo']}"
        cv2.putText(img, label, (6, 262), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 0), 4, cv2.LINE_AA)
        cv2.putText(img, label, (6, 262), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (198, 224, 0), 1, cv2.LINE_AA)
        tiles.append(img)
    rows = [np.hstack(tiles[i:i + 3] + [np.zeros_like(tiles[0])] * (3 - len(tiles[i:i + 3])))
            for i in range(0, len(tiles), 3)]
    cv2.imwrite(str(out_jpg), np.vstack(rows))
    return out_jpg


def focus_x(info: VideoInfo, start: float, a: float, b: float) -> float | None:
    """Centro horizontal (0–1) do maior rosto da cena — para o recorte vertical 9:16."""
    import cv2

    from .video_signals import _detect_faces, _face_detector

    front, prof = _face_detector()
    xs = []
    for f in _frames(info.path, start + a, max(b - a, 0.2), 6, 640, 360):
        bx = _detect_faces(cv2.cvtColor(f, cv2.COLOR_RGB2GRAY), front, prof)
        if bx:
            x, y, w, h = max(bx, key=lambda r: r[2] * r[3])
            xs.append(x + w / 2)
    return round(float(np.median(xs)), 4) if xs else None
