"""Título sobreposto (PRÉVIA de layout — não é padrão). Desenha o título como PNG transparente com Pillow:
degradê rosa (estética GTA 6 + CLIPØ), contorno escuro, sombra suave e emoji colorido (libass não desenha emoji).
O PNG é sobreposto pelo render centrado na divisão webcam|gameplay — sem faixa nem fundo."""
from __future__ import annotations

import unicodedata
from pathlib import Path

FONTE = ("/System/Library/Fonts/Supplemental/Futura.ttc", 4)       # Futura Condensed ExtraBold
EMOJI = "/System/Library/Fonts/Apple Color Emoji.ttc"
PADRAO = {"tam": 86, "espaco": 1, "fator_espaco_palavra": 0.55, "cor_topo": (255, 122, 200), "cor_meio": (255, 46, 147), "cor_base": (214, 18, 118),
          "contorno": 6, "cor_contorno": (34, 6, 38), "sombra_blur": 9, "sombra_dy": 6, "sombra_alfa": 150,
          "brilho": 70, "max_larg": 980}


def _e_emoji(ch: str) -> bool:
    return ord(ch) > 0x2600 and unicodedata.category(ch) in ("So", "Sk")


def _avanco(fonte, c: str, o: dict, k: int) -> float:
    if c == " ":
        return fonte.getlength(" ") * o["fator_espaco_palavra"]
    return fonte.getlength(c) + o["espaco"] * k


def gerar(texto: str, out_png: str | Path, **opc) -> tuple[int, int]:
    """Gera o PNG (2× e reduz para antisserrilhado). Devolve (largura, altura) finais em px."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

    o = {**PADRAO, **opc}
    k = 2
    fonte = ImageFont.truetype(FONTE[0], o["tam"] * k, index=FONTE[1])
    femoji = ImageFont.truetype(EMOJI, 160)                         # tamanho fixo do sbix; escalado depois
    pecas, buf = [], ""
    for ch in texto.upper() if texto.isascii() else "".join(c.upper() if not _e_emoji(c) else c for c in texto):
        if _e_emoji(ch) or ch == "️":
            if buf:
                pecas.append(("txt", buf)); buf = ""
            if ch != "️":
                pecas.append(("emo", ch))
        else:
            buf += ch
    if buf:
        pecas.append(("txt", buf))
    asc, desc = fonte.getmetrics()
    alt = asc + desc
    sw = o["contorno"] * k
    # mede
    larguras = []
    for tipo, s in pecas:
        if tipo == "txt":
            s = s.rstrip() if s is pecas[-1][1] else s
            w = sum(_avanco(fonte, c, o, k) for c in s)
        else:
            w = int(alt * 0.95)
        larguras.append(w)
    W = int(sum(larguras) + 2 * sw + 40 * k)
    H = int(alt + 2 * sw + 40 * k)
    # máscara do texto (para degradê) e camada de contorno
    mask = Image.new("L", (W, H), 0)
    contorno = Image.new("L", (W, H), 0)
    emojis = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dm, dc = ImageDraw.Draw(mask), ImageDraw.Draw(contorno)
    x, y0 = sw + 20 * k, sw + 20 * k
    for (tipo, s), w in zip(pecas, larguras):
        if tipo == "txt":
            for c in s:
                dc.text((x, y0), c, font=fonte, fill=255, stroke_width=sw)
                dm.text((x, y0), c, font=fonte, fill=255)
                x += _avanco(fonte, c, o, k)
        else:
            e = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
            ImageDraw.Draw(e).text((0, 0), s, font=femoji, embedded_color=True)
            e = e.crop(e.getbbox())
            lado = int(alt * 0.78)
            e = e.resize((lado, int(lado * e.height / e.width)), Image.LANCZOS)
            ey = y0 + int((asc - e.height) * 0.62)
            emojis.alpha_composite(e, (int(x + 2 * k), max(0, ey)))
            ca = e.split()[3].point(lambda a: 255 if a > 40 else 0).filter(ImageFilter.MaxFilter(2 * (sw // 2) + 1))
            contorno.paste(255, (int(x + 2 * k), max(0, ey)), ca)
            x += w
    # degradê vertical rosa (topo claro → base intensa) + brilho sutil na metade de cima
    grad = Image.new("RGBA", (1, H))
    topo, meio, base = o["cor_topo"], o["cor_meio"], o["cor_base"]
    for yy in range(H):
        t = (yy - y0) / max(1, alt)
        t = min(1.0, max(0.0, t))
        a, b, u = (topo, meio, t / 0.5) if t < 0.5 else (meio, base, (t - 0.5) / 0.5)
        grad.putpixel((0, yy), tuple(int(a[i] + (b[i] - a[i]) * u) for i in range(3)) + (255,))
    grad = grad.resize((W, H))
    texto_rgba = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    texto_rgba.paste(grad, (0, 0), mask)
    brilho = Image.new("L", (W, H), 0)
    ImageDraw.Draw(brilho).rectangle((0, 0, W, y0 + int(asc * 0.42)), fill=o["brilho"])
    brilho = ImageChops.multiply(brilho, mask).filter(ImageFilter.GaussianBlur(2 * k))
    texto_rgba = Image.alpha_composite(texto_rgba, Image.merge("RGBA", (*[Image.new("L", (W, H), 255)] * 3, brilho)))
    # contorno escuro + sombra suave
    cor = o["cor_contorno"]
    camada_contorno = Image.new("RGBA", (W, H), cor + (0,))
    camada_contorno.putalpha(contorno)
    sombra = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sa = contorno.point(lambda a: a * o["sombra_alfa"] // 255).filter(ImageFilter.GaussianBlur(o["sombra_blur"] * k))
    sombra.putalpha(ImageChops.offset(sa, 0, o["sombra_dy"] * k))
    img = Image.alpha_composite(Image.alpha_composite(Image.alpha_composite(sombra, camada_contorno), texto_rgba), emojis)
    img = img.crop(img.getbbox())
    img = img.resize((img.width // k, img.height // k), Image.LANCZOS)
    if img.width > o["max_larg"]:
        img = img.resize((o["max_larg"], int(img.height * o["max_larg"] / img.width)), Image.LANCZOS)
    Path(out_png).parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return img.size
