"""Motor v5 (piloto): humor por contexto, timing setup→payoff→reação e microedições com critério."""
import numpy as np

from clipo import humor


def _seg(a, b, txt, fonte="streamer_provavel"):
    ws = txt.split()
    return {"start": a, "end": b, "text": txt, "fonte": fonte,
            "words": [{"w": w, "s": a + i * (b - a) / len(ws), "e": a + (i + 1) * (b - a) / len(ws), "p": 0.95}
                      for i, w in enumerate(ws)]}


def _dados(segs, n=200, **sinais):
    z = [0.0] * n
    a = {"linha_do_tempo": {"hype": sinais.get("hype", [0.1] * n)},
         "sinais": {"audio": {k: sinais.get(k, list(z)) for k in ("risada", "grito", "energia", "susto")},
                    "visual": {k: sinais.get(k, list(z)) for k in ("acao", "explosao")},
                    "texto": {"cobertura_fala": sinais.get("fala", list(z)), "risada": list(z)}},
         "ocorrencias_fala": [], "momentos": []}
    if "fala" not in sinais:                                         # cobertura de fala a partir dos segmentos
        fala = np.zeros(n)
        for s in segs:
            fala[int(s["start"]):int(np.ceil(s["end"]))] = 1.0
        a["sinais"]["texto"]["cobertura_fala"] = fala.tolist()
    return humor.preparar(a, {"segmentos": segs})


def test_humor_vem_do_conteudo_nao_do_palavrao_nem_do_grito():
    assert humor.humor_frase("Porra, caralho, que merda!")[0] == 0           # palavrão sozinho não é humor
    p, cats = humor.humor_frase("Toma mil, te amo")
    assert p > 0.5 and "exagero" in cats
    assert humor.humor_frase("Vou tirar o dinheiro do cofrinho dos nossos filhos")[0] > 0.5
    grito = [1.0 if 50 <= i < 55 else 0.0 for i in range(200)]
    d = _dados([_seg(50, 54, "AAAAH porra caralho!")], grito=grito)
    h = humor.nota_humor(d, 45, 60, 52)
    assert h["humor"] < 15 and any("grito sem conteúdo" in m for m in h["motivos_humor"])


def test_risada_depois_da_fala_e_interacao_aumentam_a_nota():
    segs = [_seg(40, 43, "O que você quer, velho?"), _seg(44, 46, "Me dá o dinheiro.", "personagem_provavel"),
            _seg(47, 50, "Cinco mil de terço, você é folgado!")]
    sem = humor.nota_humor(_dados(segs), 38, 60, 48)["humor"]
    risada = [1.0 if 51 <= i < 54 else 0.0 for i in range(200)]
    com = humor.nota_humor(_dados(segs, risada=risada), 38, 60, 48)["humor"]
    assert com >= sem + 20


def test_timing_pega_setup_e_reacao_e_nao_estica_piada_curta():
    segs = [_seg(10, 13, "Esse carro é bom demais."),                    # assunto anterior (pausa morta depois)
            _seg(30, 33, "Deixa eu colocar as compras da minha esposa no carro."),   # setup
            _seg(34, 36, "Espera, meu carro não!"),                       # payoff
            _seg(37, 39, "Perdi a sacola ainda, não é possível."),        # reação
            _seg(60, 63, "Vamos pra próxima missão.")]                    # depois de tempo morto
    d = _dados(segs)
    t = humor.timing(d, {"inicio": 33, "fim": 40, "pico": 35, "pontuacao": 60})
    assert t["inicio"] <= 30 and t["inicio"] > 13                         # começa no setup, não no assunto anterior
    assert 39 <= t["fim"] < 60                                            # termina depois da reação, sem a missão
    assert t["duracao"] < 40                                              # não vira 60–90 s


def test_corte_seco_so_em_silencio_morto_e_com_som_nao_corta():
    segs = [_seg(20, 23, "Tem um bicho aqui."), _seg(33, 36, "Olha isso, não é possível!")]
    d = _dados(segs)
    t = {"inicio": 19.75, "fim": 36.5, "payoff": {"inicio": 33, "fim": 36, "texto": ""}}
    eds = humor.microedicoes(d, t)
    assert [e["tipo"] for e in eds] == ["corte"]
    segs_out = humor.segmentos(t, eds)
    assert len(segs_out) == 2 and segs_out[0][1] < 24 and segs_out[1][0] > 32
    energia = [0.9 if 26 <= i < 30 else 0.0 for i in range(200)]           # bicho gritando no "silêncio"
    assert humor.microedicoes(_dados(segs, energia=energia), t) == []


def test_zoom_so_com_risada_e_nada_por_padrao():
    segs = [_seg(10, 13, "Fala aí, o que você quer?"), _seg(14, 16, "Toma mil, te amo!")]
    t = {"inicio": 9.75, "fim": 20, "payoff": {"inicio": 14, "fim": 16, "texto": ""}}
    assert humor.microedicoes(_dados(segs), t) == []                      # sem motivo, sem edição
    risada = [0.9 if 17 <= i < 19 else 0.0 for i in range(200)]
    eds = humor.microedicoes(_dados(segs, risada=risada), t)
    assert [e["tipo"] for e in eds] == ["zoom_webcam"] and eds[0]["de"] >= 16
    assert humor.microedicoes(_dados(segs, risada=risada), t, webcam=False) == []


def test_plano_com_zoom_divide_cenas_sem_buracos():
    from clipo.montagem import plano_com_zoom

    base = [{"inicio": 0.0, "fim": 9999.0, "modo": "webcam", "webcam": [0.78, 0.42, 0.21, 0.22]}]
    p = plano_com_zoom(base, 100.0, 130.0, [{"de": 110.0, "ate": 111.8, "fator": 1.35}])
    assert [c["inicio"] for c in p] == [0.0, 10.0, 11.8] and p[-1]["fim"] == 30.0
    z = p[1]["webcam"]
    assert z[2] < 0.21 and abs((z[0] + z[2] / 2) - (0.78 + 0.21 / 2)) < 1e-3   # mesma posição central, mais perto
    assert base[0]["webcam"] == [0.78, 0.42, 0.21, 0.22]                       # plano original intacto


def test_viral_reconhece_plano_consequencia_reacao_e_separa_energia_de_humor():
    from clipo import viral

    n = 120
    historia = [_seg(10, 13, "Vou tentar pular daquele prédio."), _seg(20, 22, "Ixi, não deu certo!"),
                _seg(24, 27, "Que vergonha, eu não era pra ter feito isso.")]
    d = _dados(historia, n)
    r = viral.avaliar(d, 8, 30)
    assert r["dimensoes"]["plano_consequencia"] >= 0.7 and r["dimensoes"]["ironia"] > 0
    assert r["rotulo"] in ("compartilhável", "engraçado")
    grito = [1.0 if 50 <= i < 60 else 0.0 for i in range(n)]
    g = _dados([_seg(50, 53, "AAAH porra!"), _seg(55, 58, "Caralho, mano!")], n, grito=grito)
    rg = viral.avaliar(g, 48, 62)
    assert rg["nota"] < r["nota"] and any("gritaria" in p for p in rg["penalidades"])
    chat = _dados([_seg(5, 8, "Um salve pro chat, obrigado pelo pix."), _seg(9, 12, "Bem-vindos à live, inscrevam-se.")], n)
    assert any("chat" in p for p in viral.avaliar(chat, 4, 14)["penalidades"])


def test_regressao_paraquedas_nao_corta_a_expectativa_nem_silencio_curto():
    """Caso real (Kosky, 2026-11-19): o v5 queria cortar 4–14 s — a QUEDA, que é a piada — logo depois de
    “Eu quero muito ver essa animação”. No modo seguro isso vira pausa preservada; silêncio curto vira sugestão."""
    segs = [_seg(0.0, 1.3, "Mais duro a água fica, né?"), _seg(2.1, 3.6, "Eu quero muito ver essa animação, velho."),
            _seg(14.1, 14.9, "Ah!"), _seg(16.8, 18.5, "Eu vou ouvir até, mano."), _seg(22.3, 22.8, "Caralho."),
            _seg(24.5, 25.9, "Já posta, primeiro BR."), _seg(26.0, 26.9, "Cala a boca, velho.")]
    d = _dados(segs, 60)
    t = {"inicio": 0.0, "fim": 40.0, "payoff": {"inicio": 24.5, "fim": 35.0, "texto": ""}}
    eds = humor.microedicoes(d, t)                                   # modo seguro (padrão)
    assert not any(e["tipo"] == "corte" and e["de"] < 14 and e["ate"] > 4 for e in eds)
    assert any(e["tipo"] == "pausa_preservada" and e["de"] <= 4 for e in eds)
    assert all(e["tipo"] != "corte" for e in eds)                    # nada aqui passa no modo seguro
    agressivo = humor.microedicoes(d, t, modo="agressivo")           # o comportamento antigo continua disponível
    assert not any(e["tipo"] == "corte" and e["de"] < 14 and e["ate"] > 4 for e in agressivo)
