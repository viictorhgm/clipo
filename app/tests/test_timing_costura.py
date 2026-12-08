"""CORTE_SEGURO (margens) e costura de clipes sobrepostos."""
import numpy as np

from clipo import costura
from clipo.margens import corte_seguro


def _u(a, b, txt, op=False):
    return {"inicio": a, "fim": b, "texto": txt, "op": op}


UNITS = [_u(10, 13, "Assunto anterior."), _u(20, 23, "Vou tentar roubar o carro dele."),
         _u(25, 28, "Ixi, deu ruim!"), _u(29, 31, "O jogo quebrou, mano."), _u(33, 35, "Decepcionante, cavei minha vaga."),
         _u(45, 48, "Um salve pro chat.", op=True)]


def test_nunca_corta_no_meio_da_frase_e_inclui_contexto_e_reacao():
    r = corte_seguro(UNITS, 100, 26.0, 30.0, modo="seguro")  # motor escolheu do meio de "Ixi" ao meio de "O jogo…"
    assert r["inicio"] <= 20 - 0.29                         # pegou o setup inteiro (frase anterior dentro de 5 s)
    assert r["fim"] >= 35                                   # pegou a reação ("Decepcionante…") dentro de 7 s
    assert r["fim"] < 45                                    # mas não o salve operacional
    assert r["acrescimo_inicio"] > 0 and r["acrescimo_fim"] > 0


def test_nao_inclui_frase_operacional_nem_contexto_distante():
    units = [_u(5, 8, "Um salve pro chat.", op=True), _u(20, 23, "Olha isso aqui!")]
    r = corte_seguro(units, 100, 20.0, 23.0)
    assert r["inicio"] >= 8                                 # não puxou o salve
    r2 = corte_seguro([_u(5, 8, "Assunto velho."), _u(20, 23, "Olha isso aqui!")], 100, 20.0, 23.0)
    assert r2["inicio"] > 8                                 # frase a 15 s não é contexto imediato: só respiro


def test_espera_risada_ou_som_sem_fala_terminar():
    n = 60
    sig = {"risada": [0.0] * n, "energia": [0.0] * n, "fala": [0.0] * n}
    for t in range(24, 30):
        sig["risada"][t] = 0.9
    r = corte_seguro([_u(18, 21, "Toma mil, te amo!")], n, 18.0, 21.0, sig, modo="seguro")
    assert r["fim"] >= 30
    sig2 = {"risada": [0.0] * n, "energia": [0.9] * n, "fala": [1.0] * n}   # energia de FALA não segura o fim
    assert corte_seguro([_u(18, 21, "Toma mil, te amo!")], n, 18.0, 21.0, sig2)["fim"] < 26


def test_avisa_quando_o_contexto_pode_estar_fora_do_arquivo():
    r = corte_seguro([_u(0.5, 3, "Mais duro a água fica, né?"), _u(30, 39.8, "Me descredibilizando.")], 40, 0.5, 39.8)
    assert any("INÍCIO NO LIMITE" in a for a in r["avisos"]) and any("FIM NO LIMITE" in a for a in r["avisos"])


def test_modo_justo_acrescenta_menos_que_seguro():
    s = corte_seguro(UNITS, 100, 25.0, 31.0, modo="seguro")
    j = corte_seguro(UNITS, 100, 25.0, 31.0, modo="justo")
    assert s["duracao"] >= j["duracao"]


def test_padrao_e_cerca_de_2s_mas_respeita_frase_reacao_e_risada():
    p = corte_seguro(UNITS, 100, 25.0, 31.0)                      # padrão = ~2 s
    s = corte_seguro(UNITS, 100, 25.0, 31.0, modo="seguro")
    assert p["modo"] == "padrao" and p["duracao"] <= s["duracao"]
    assert p["inicio"] > 20                                     # "Vou tentar…" a 5 s NÃO entra no padrão
    assert p["fim"] >= 35                                       # reação que começa 2 s depois entra inteira
    u = [_u(40, 43, "Olha isso aqui!")]
    r = corte_seguro(u, 100, 40.0, 43.0)
    assert 1.5 <= r["acrescimo_inicio"] <= 2.5 and 1.5 <= r["acrescimo_fim"] <= 2.5   # sem 5–7 s automáticos
    n = 60
    sig = {"risada": [0.0] * n, "energia": [0.0] * n, "fala": [0.0] * n}
    for t in range(21, 27):
        sig["risada"][t] = 0.9
    assert corte_seguro([_u(18, 21, "Toma mil!")], n, 18.0, 21.0, sig)["fim"] >= 27   # risada em andamento termina


# ------------------------------------------------------------ costura
def _sinal(seg, sr=costura.SR, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(seg * sr))
    env = 0.2 + np.abs(np.sin(t / sr * 1.7)) * (rng.random(len(t)) > 0.3)       # "fala" com pausas
    return (rng.standard_normal(len(t)) * env).astype(np.float32)


def test_alinha_clipes_sobrepostos_pelo_audio():
    live = _sinal(120)
    sr = costura.SR
    anterior = live[0: 80 * sr]                              # 0–80 s
    clipe = live[50 * sr: 110 * sr]                          # 50–110 s → começa em 50 s do anterior
    r = costura.alinhar(anterior, clipe)
    assert r is not None and abs(r["offset"] - 50) < 0.01 and r["corr_fina"] > 0.99
    r2 = costura.alinhar(clipe, anterior)                    # sentido inverso: anterior começa 50 s ANTES
    assert r2 is not None and abs(r2["offset"] + 50) < 0.01


def test_clipes_sem_sobreposicao_nao_alinham():
    a, b = _sinal(60, seed=1), _sinal(60, seed=2)
    assert costura.alinhar(a, b) is None


def test_vizinhos_por_hora_de_criacao():
    es = [{"id": "a", "timestamp": 1000}, {"id": "b", "timestamp": 1500}, {"id": "c", "timestamp": 3000}]
    assert [e["id"] for e in costura.vizinhos(es, {"id": "x", "timestamp": 1600})] == ["a", "b"]
