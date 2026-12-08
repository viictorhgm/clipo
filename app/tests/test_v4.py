"""Motor v4: perfis de duração (S1), arcos (S2), quem fala (S3), conversa operacional (S5), métricas (S8)."""
import json

import numpy as np
import pytest

from clipo import arcos, avaliacao as av, fontes
from clipo.config import PERFIS, AnalysisConfig, aplicar_perfil
from clipo.scoring import fuse, select_clips
from clipo.text_signals import analyze_text, find_hits, tokens


# ------------------------------------------------------------ S1 perfis
def test_perfil_curto_preserva_valores_originais_e_gta6_existe():
    c = aplicar_perfil(AnalysisConfig(), "curto")
    assert (c.min_clip, c.target_clip, c.max_clip, c.pre_roll, c.post_roll, c.usar_arcos) == (15, 30, 60, 8, 6, False)
    g = aplicar_perfil(AnalysisConfig(), "gta6")
    assert (g.alvo_min, g.alvo_max, g.max_clip, g.usar_arcos) == (60, 90, 120, True)
    with pytest.raises(ValueError):
        aplicar_perfil(AnalysisConfig(), "longo")


def test_nao_sobrescreve_resultado_de_outra_versao(tmp_path, monkeypatch):
    from clipo import pipeline

    monkeypatch.setattr(pipeline, "CORTES_IA_DIR", tmp_path)
    antigo = tmp_path / "video-teste300s"
    antigo.mkdir()
    (antigo / "analise.json").write_text(json.dumps({"versao": 3, "config": {"perfil": "curto"}}))
    with pytest.raises(pipeline.ResultadoProtegido):
        pipeline.output_dir("video", 300)
    assert pipeline.output_dir("video", 300, "gta6").name == "video-teste300s-gta6"
    assert pipeline.output_dir("video", 300, rotulo="v4").name == "video-teste300s-v4"
    assert pipeline.output_dir("video", 300, sobrescrever=True) == antigo


# ------------------------------------------------------------ S3 quem fala
def _seg(a, b, txt, p):
    ws = txt.split()
    return {"start": a, "end": b, "text": txt,
            "words": [{"w": w, "s": a + i * (b - a) / len(ws), "e": a + (i + 1) * (b - a) / len(ws), "p": p}
                      for i, w in enumerate(ws)]}


def test_classifica_streamer_personagem_e_incerto_com_cache(tmp_path):
    tr = {"segmentos": [_seg(0, 3, "Olha que maravilha, rapaz.", 0.97),
                        _seg(4, 7, "O cara Simeon não é uma coisa", 0.30),
                        _seg(8, 10, "Que revolta", 0.29)]}
    chamadas = []

    def detectar(a, b):
        chamadas.append(a)
        return {"lingua": "en", "texto": "You boy Simeon wasn't bullshit."} if a == 4 else {"lingua": "pt", "texto": "x"}

    cache = tmp_path / "f.json"
    out = fontes.classificar(tr, detectar, cache)
    assert [s["fonte"] for s in out["segmentos"]] == ["streamer_provavel", "personagem_provavel", "incerto"]
    assert out["segmentos"][1]["texto_original"].startswith("You boy Simeon")
    assert "fonte" not in tr["segmentos"][0]                      # a transcrição original não é alterada
    fontes.classificar(tr, detectar, cache)
    assert len(chamadas) == 2                                      # 2ª vez vem do cache


def test_fala_de_personagem_nao_conta_como_reacao_do_streamer():
    tr = {"segmentos": [dict(_seg(10, 13, "Meu Deus, que susto!", 0.3), fonte="personagem_provavel")]}
    txt = analyze_text(tr, 30)
    assert max(txt["por_segundo"]["susto"]) == 0
    assert max(txt["por_segundo"]["fala_personagem"]) > 0
    assert max(txt["por_segundo"]["cobertura_personagem"]) > 0     # preservada como possível narrativa


# ------------------------------------------------------------ S5 conversa operacional
def test_lexico_reconhece_conversa_operacional():
    tr = {"segmentos": [_seg(0, 6, "Um salve pro chat, como tá o FPS no PC?", 0.95)]}
    cats = [h["cat"] for h in find_hits(tokens(tr))]
    assert cats.count("operacional") >= 3


def _sinais(n):
    z = [0.0] * n
    aud = {k: list(z) for k in ("loud_db", "loud_rel", "energia", "grito", "risada", "susto", "silencio")}
    aud["pitch_rel"] = [1.0] * n
    vis = {k: list(z) for k in ("movimento", "movimento_rel", "flash", "corte_cena", "acao", "explosao", "reacao_cam")}
    return aud, vis


def test_conversa_operacional_reduz_a_nota():
    n = 120
    base = [_seg(i, i + 4, f"palavra{i}a palavra{i}b palavra{i}c.", 0.95) for i in range(0, 120, 5) if not 55 <= i <= 65]
    evento = [_seg(56, 59, "Meu Deus, que susto!", 0.95), _seg(60, 63, "Não acredito nisso!", 0.95)]
    salve = [_seg(64, 69, "Um salve pro chat, salve pros membros da live, FPS ok?", 0.95)]
    notas = []
    for extra in ([], salve):
        tr = {"segmentos": sorted(base + evento + extra, key=lambda s: s["start"])}
        aud, vis = _sinais(n)
        for s in range(56, 60):
            aud["susto"][s] = 0.8; aud["energia"][s] = 0.6
        txt = analyze_text(tr, n)
        c = select_clips(fuse(aud, vis, txt, n, AnalysisConfig()), aud, vis, txt, tr, n, AnalysisConfig())
        notas.append(max((x["pontuacao"] for x in c if x["inicio"] <= 58 <= x["fim"]), default=0))
    assert notas[1] < notas[0]


# ------------------------------------------------------------ S2 arcos
def _cenario(n, falas, ops=()):
    """falas: [(ini, fim)] com fala contínua; ops: [(ini, fim)] de conversa operacional."""
    segs = []
    for i, (a, b) in enumerate(falas):
        t = a
        while t < b - 0.1:
            e = min(b, t + 3.0)
            segs.append(_seg(t, e, f"frase{i}x{int(t)} tem palavras aqui.", 0.95))
            t = e + 0.3
    for a, b in ops:
        segs.append(_seg(a, b, "um salve pro chat salve pros membros da live", 0.95))
    tr = {"segmentos": sorted(segs, key=lambda s: s["start"])}
    txt = analyze_text(tr, n)
    fused = {"hype": np.full(n, 0.05)}
    return tr, txt, fused


def _momento(a, b, pico, nota=60):
    return {"inicio": a, "fim": b, "pico": pico, "pontuacao": nota, "categoria": "susto",
            "categoria_rotulo": "Susto", "categorias": {}, "faixas": {}, "faixas_concordando": 2,
            "motivos": [f"momento {pico}"]}


CFG6 = aplicar_perfil(AnalysisConfig(), "gta6")


def test_momentos_proximos_do_mesmo_acontecimento_viram_um_arco_de_60_a_120():
    n = 400
    tr, txt, fused = _cenario(n, [(90, 260)])
    ms = [_momento(140, 165, 150), _momento(172, 196, 185, 70)]
    out = arcos.construir(ms, tr, txt, fused, n, CFG6)
    assert len(out) == 1 and out[0]["arco"]["n_momentos"] == 2
    assert 60 <= out[0]["duracao"] <= 120
    assert out[0]["inicio"] <= 140 and out[0]["fim"] >= 196
    assert out[0]["pontuacao"] <= 70 + 4                           # duração não dá pontos


def test_momentos_separados_por_silencio_nao_se_juntam():
    n = 400
    tr, txt, fused = _cenario(n, [(100, 130), (141, 170)])        # 11 s de silêncio total entre as falas
    ms = [_momento(100, 128, 115), _momento(141, 168, 155)]
    out = arcos.construir(ms, tr, txt, fused, n, CFG6)
    assert len(out) == 2


def test_momento_isolado_sai_curto_natural_sem_esticar_com_silencio():
    n = 400
    tr, txt, fused = _cenario(n, [(200, 228)])                     # só 28 s de fala; silêncio em volta
    out = arcos.construir([_momento(199, 229, 210)], tr, txt, fused, n, CFG6)
    assert len(out) == 1 and out[0]["arco"]["curto_natural"]
    assert out[0]["duracao"] < 40
    assert any("Curto natural" in m for m in out[0]["motivos"])


def test_extensao_nao_usa_conversa_operacional_e_arcos_nao_se_sobrepoem():
    n = 600
    tr, txt, fused = _cenario(n, [(100, 140), (180, 330)], ops=[(141, 160)])
    ms = [_momento(110, 138, 120), _momento(200, 228, 210), _momento(290, 318, 300)]
    out = sorted(arcos.construir(ms, tr, txt, fused, n, CFG6), key=lambda c: c["inicio"])
    assert all(not (c["inicio"] < 158 and c["fim"] > 143) for c in out)        # salves ficaram de fora
    for x, y in zip(out, out[1:]):
        assert x["fim"] <= y["inicio"]
    assert all(c["duracao"] <= 120 for c in out)


# ------------------------------------------------------------ S8 métricas
def test_cobertura_entre_versoes():
    antigos = [{"id": "c01", "inicio": 10, "fim": 40}, {"id": "c02", "inicio": 100, "fim": 130}]
    novos = [{"id": "c01", "inicio": 0, "fim": 70}]
    cb = av.cobertura_entre(novos, antigos)
    assert cb["cobertos"] == 1 and cb["nao_cobertos"] == ["c02"]


def test_salves_e_lista_de_nomes_sao_frases_operacionais_sem_contaminar_a_reacao():
    from clipo.scoring import frases_operacionais, sentence_units

    tr = {"segmentos": [_seg(0, 3, "Isso aqui tá testando o PC.", 0.9), _seg(3.5, 6, "O gordinho morreu mesmo?", 0.96),
                        _seg(10, 14, "Um salve de Letícia, Miguel, Isaac.", 0.93), _seg(14.5, 16, "Marcos, Pegasinho, Camis.", 0.9),
                        _seg(17, 19, "Olha o helicóptero ali.", 0.95)]}
    units = sentence_units(tr)
    hits = find_hits(tokens(tr))
    assert frases_operacionais(units, hits) == [True, False, True, True, False]


def test_momento_isolado_nao_perde_nota_pelo_silencio_que_ja_tinha():
    n = 300
    tr, txt, fused = _cenario(n, [(110, 116)])                    # momento com muito silêncio dentro
    out = arcos.construir([_momento(100, 130, 112, 49)], tr, txt, fused, n, CFG6)
    assert len(out) == 1 and out[0]["pontuacao"] == 49


def test_folga_do_arco_nao_invade_frase_colada():
    units = [{"inicio": 280.66, "fim": 287.42}, {"inicio": 287.42, "fim": 289.84}, {"inicio": 290.1, "fim": 292.0}]
    assert arcos._folga_depois(units[0], units) == 0.0
    assert arcos._folga_antes(units[1], units) == 0.0
    assert arcos._folga_depois(units[1], units) == pytest.approx(0.13)


def test_frase_curtissima_colada_no_fim_nao_trava_o_arco():
    """Live do Tony (2026-11-18): frase de 0,1 s dentro do fim do momento + frase colada → laço sem fim."""
    import signal

    n = 300
    tr = {"segmentos": [_seg(100, 128, "uma frase normal com várias palavras aqui.", 0.95),
                        _seg(128.3, 128.4, "Ah.", 0.95),
                        _seg(128.45, 140, "Outra frase colada logo depois disso.", 0.95)]}
    txt = analyze_text(tr, n)

    def travou(*_):
        raise TimeoutError("construir() travou")

    antigo = signal.signal(signal.SIGALRM, travou)
    signal.alarm(5)
    try:
        out = arcos.construir([_momento(100, 128.5, 110)], tr, txt, {"hype": np.full(n, 0.05)}, n, CFG6)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, antigo)
    assert len(out) == 1 and out[0]["fim"] >= 140
