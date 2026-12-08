"""Motor de histórias (experimental): contraste × gritaria, setup natural, coesão e penalidades."""
import numpy as np

from clipo import historias as H


def _u(a, b, txt, fonte="streamer_provavel", op=False):
    return {"inicio": a, "fim": b, "texto": txt, "fonte": fonte, "op": op, "pergunta": txt.strip().endswith("?")}


def _d(n, units, **sinais):
    base = {k: np.zeros(n) for k in ("energia", "risada", "grito", "susto", "acao", "explosao", "fala", "outra_voz",
                                       "pps", "corte", "cam", "novidade", "saturacao")}
    base["saturacao"] += 120
    for u in units:
        for t in range(int(u["inicio"]), int(np.ceil(u["fim"]))):
            base["fala"][t] = 1.0
            base["pps"][t] = 2.5
    for k, v in sinais.items():
        base[k] = np.asarray(v, float)
    L = H.derivar(base, n)
    sig = {"risada": L["risada"], "energia": L["energia"], "fala": L["fala"]}
    return {"units": units, "L": L, "n": n, "desligar": set(), "sig": sig}


def test_conteudo_ignora_interjeicoes_e_stopwords():
    assert H.conteudo("Ixi, mano, caralho!") == set()
    assert {"roubar", "carro"} <= H.conteudo("Vou tentar roubar o carro dele")


def test_acontecimento_com_contraste_vence_gritaria_continua():
    n = 120
    # A) história: plano → silêncio → evento na tela + riso e corpo → comentário
    ua = [_u(10, 13, "Vou tentar pular dessa ponte com a moto."), _u(14, 16, "Será que dá?"),
          _u(24, 26, "Não acredito na moto!"), _u(27, 30, "A moto voou da ponte.")]
    nov, ris, cam = np.zeros(n), np.zeros(n), np.zeros(n)
    nov[21:24] = 1.0
    ris[23:29] = 0.9
    cam[22:28] = 0.9
    da = _d(n, ua, novidade=nov, risada=ris, cam=cam)
    # B) gritaria: energia e grito altos o tempo todo, palavrão, nada muda na tela
    ub = [_u(t, t + 2.5, "Caralho porra vai vai vai!") for t in range(5, 115, 3)]
    db = _d(n, ub, energia=np.full(n, 0.9), grito=np.full(n, 0.8))
    ha = max(H.historias(da), key=lambda h: h["nota"])
    hb = max(H.historias(db), key=lambda h: h["nota"], default={"nota": 0, "tipo": "—", "penalidades": {}})
    assert ha["nota"] > hb["nota"] + 15
    assert ha["setup"].startswith("Vou tentar pular")             # setup começa no plano, não no desfecho
    assert ha["inicio"] <= 10 and ha["fim"] >= 30                 # reação inteira
    assert hb["nota"] < 25


def test_penaliza_conversa_com_chat_e_marca_falta_de_contexto():
    n = 60
    us = [_u(0.2, 3, "Ixi, deu ruim!"), _u(4, 8, "Salve chat, se inscreve no canal", op=True)]
    ris = np.zeros(n)
    ris[1:5] = 0.9
    hs = H.historias(_d(n, us, risada=ris))
    assert hs and "sem_contexto_no_arquivo" in hs[0]["penalidades"]


def test_ablacao_sem_contexto_e_sem_visual_funciona():
    n = 80
    us = [_u(10, 13, "Vou roubar aquele carro ali."), _u(20, 22, "O carro explodiu!")]
    nov = np.zeros(n)
    nov[18:21] = 1.0
    d = _d(n, us, novidade=nov)
    d["desligar"] = {"visual"}
    for h in H.historias(d):
        assert h["componentes"]["evento"] == 0.0
    d["desligar"] = {"contexto"}
    assert H.historias(d)
