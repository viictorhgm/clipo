import numpy as np
from clipo import refino as R


def _d(frases, n=200, risada=None, morto=()):
    pal = []
    for a, b, txt in frases:
        ws = txt.split(); step = (b - a) / len(ws)
        pal += [{"w": w, "s": a + i * step, "e": a + (i + 1) * step - 0.02} for i, w in enumerate(ws)]
    sig = {"a_risada": np.array(risada if risada is not None else np.zeros(n)), "a_energia": np.zeros(n)}
    d = R.dados({"segmentos": [{"words": pal}]}, sig); d["morto"] = list(morto); return d


def test_nunca_corta_no_meio_da_frase():
    d = _d([(10, 14, "olha esse carro aqui"), (20, 24, "que porra é essa")])
    r = R.refinar(d, 11.0, 22.0)
    assert not R.corta_fala(d, r["inicio"]) and not R.corta_fala(d, r["fim"])


def test_silencio_nao_encerra_reacao_e_fim_original_fica():
    d = _d([(10, 12, "vai bater"), (30, 32, "bateu mano"), (40, 42, "não acredito")])
    r = R.refinar(d, 9.0, 60.0)          # 18 s de silêncio depois: v2 não apara fim por pausa
    assert r["fim"] >= 42


def test_desfecho_com_palavra_chat_nao_e_operacional():
    assert not R.frases([{"w": "eu", "s": 0, "e": .2}, {"w": "só", "s": .2, "e": .4}, {"w": "bato", "s": .4, "e": .6},
                         {"w": "quando", "s": .6, "e": .8}, {"w": "olho", "s": .8, "e": 1}, {"w": "o", "s": 1, "e": 1.1},
                         {"w": "chat", "s": 1.1, "e": 1.4}])[0]["op"]


def test_transicao_nao_estende_fim():
    d = _d([(10, 14, "o cara tá borbulhando de raiva."), (14.5, 15.5, "Cadê a Lucinda?")])
    assert R.refinar(d, 9.0, 14.3)["fim"] < 14.6


def test_reacao_colada_estende_fim():
    d = _d([(10, 14, "olha isso aqui"), (15, 17, "que doideira mano")])
    assert R.refinar(d, 9.0, 14.3)["fim"] >= 17


def test_sai_antes_do_mapa_sem_perder_fala():
    d = _d([(10, 14, "estragou meu carro")], morto=[(16.0, 30.0)])
    r = R.refinar(d, 9.0, 25.0)
    assert 14.0 <= r["fim"] <= 16.0


def test_sem_motivo_mantem_original():
    d = _d([(10, 14, "olha isso aqui")])
    r = R.refinar(d, 9.4, 15.2)
    assert not r["mudou"] and (r["inicio"], r["fim"]) == (9.4, 15.2)
