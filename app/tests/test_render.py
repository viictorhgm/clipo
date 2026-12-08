"""Testes da Fase 2 mínima: blocos de legenda e arquivo ASS."""
from clipo.render import OUT_H, OUT_W, build_ass, caption_chunks


def _tr():
    ws = [(0.0, 0.3, "Fala,"), (0.4, 0.7, "bebê."), (1.2, 1.4, "Por"), (1.4, 1.6, "que"), (1.6, 1.8, "seu"),
          (1.8, 2.3, "personagem"), (2.3, 2.9, "diferente?")]
    seg2 = [(3.0, 3.4, "Você"), (3.4, 3.6, "é"), (3.6, 4.0, "louco")]
    seg3 = [(4.1, 4.4, "Ah")]
    mk = lambda xs: {"start": xs[0][0], "end": xs[-1][1], "text": " ".join(w for *_, w in xs),
                     "words": [{"w": w, "s": a, "e": b} for a, b, w in xs]}
    return {"segmentos": [mk(ws), mk(seg2), mk(seg3)]}


def test_legenda_em_blocos_curtos_que_respeitam_frase_e_segmento():
    ch = caption_chunks(_tr(), 0, 10)
    textos = [" ".join(w["w"] for w in c) for c in ch]
    assert textos[0] == "Fala," and textos[1] == "bebê."          # quebra na pontuação
    assert all(len(c) <= 3 for c in ch)                            # no máximo 3 palavras
    assert "louco Ah" not in " | ".join(textos)                    # não mistura segmentos do Whisper


def test_ass_valido_com_palavra_em_destaque_e_tempos_relativos():
    ass = build_ass(_tr(), 1.0, 10.0)
    assert f"PlayResX: {OUT_W}" in ass and f"PlayResY: {OUT_H}" in ass
    linhas = [l for l in ass.splitlines() if l.startswith("Dialogue:")]
    assert linhas and all("\\pos(" in l for l in linhas)
    assert "PERSONAGEM" in ass and "\\c&H00FF5BC6" in ass         # maiúsculas + destaque roxo-rosa #C65BFF
    assert linhas[0].split(",")[1].startswith("0:00:00")           # tempo relativo ao início do corte


def test_marca_dagua_centralizada_abaixo_da_divisao_com_25_por_cento():
    from clipo.render import TOP_H, WATERMARK, watermark_geometry

    g = watermark_geometry(WATERMARK)
    assert abs(g["w"] - 0.25 * OUT_W) <= 2                        # parte visível ≈ 25% da largura
    assert abs(g["x"] + g["w"] / 2 - OUT_W / 2) <= 1               # centralizada
    assert 12 <= g["y"] - TOP_H <= 20                              # 12–20 px abaixo da divisão
    cw, ch, cx, cy = g["crop"]
    assert abs(g["h"] / g["w"] - ch / cw) < 0.02                   # proporção original preservada


def test_marca_dagua_sem_fundo_escuro():
    """Preset v3: a logo vai direto sobre o gameplay — sem caixa, véu ou desfoque atrás."""
    from clipo.render import WATERMARK, watermark_filter

    f = watermark_filter("cat", "9:v", "wmk", WATERMARK)
    for proibido in ("drawbox", "gblur", "black@", "brightness"):
        assert proibido not in f
    assert "overlay" in f and "colorchannelmixer=aa=" in f
