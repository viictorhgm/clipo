"""Módulo de compreensão (experimental): comportamento das peças com dados sintéticos — sem vídeo nem modelo."""
import numpy as np

from clipo.compreensao import historia as H


def _lt(n=720, d=512, seed=0, intruso=None):
    """Linha do tempo sintética: uma cena repetida; opcionalmente uma cena 'intrusa' diferente em [a, b)."""
    rng = np.random.default_rng(seed)
    base = rng.normal(size=d)
    emb = base + 0.05 * rng.normal(size=(n, d))
    if intruso:
        a, b = intruso
        emb[a:b] = rng.normal(size=d) + 0.05 * rng.normal(size=(b - a, d))
    emb /= np.linalg.norm(emb, axis=1, keepdims=True)
    conc = np.zeros((n, 40)); conc[:, 0] = 1.0                     # 'dirigindo' (não é interface)
    return {"emb": emb.astype(np.float16), "conc": conc.astype(np.float16), "jogo_mov": rng.random(n).astype(np.float32),
            "cam_mov": rng.random(n).astype(np.float32), "brilho": np.ones(n, np.float32),
            "rms": rng.normal(-30, 1, n).astype(np.float32), "ataque": rng.random(n).astype(np.float32)}


def _tr(falas):
    segs = []
    for s, e, txt, fonte in falas:
        ws = txt.split(); step = (e - s) / len(ws)
        segs.append({"start": s, "end": e, "text": txt, "fonte": fonte,
                     "words": [{"w": w, "s": s + i * step, "e": s + (i + 1) * step} for i, w in enumerate(ws)]})
    return {"segmentos": segs}


def test_fala_de_personagem_nao_conta_como_streamer():
    fl = H.carregar_fala(_tr([(1, 3, "oi tudo bem", "streamer_provavel"), (5, 8, "Jason help me now", "personagem_provavel")]), 40)
    assert [w for _, _, w in fl.palavras] == ["oi", "tudo", "bem"]
    assert fl.npc[int(6 / H.PASSO)] == 1 and fl.fala[int(6 / H.PASSO)] == 0


def test_isolamento_destaca_a_cena_diferente():
    lt = _lt(intruso=(400, 440))
    iso = H.isolamento(lt, np.zeros(len(lt["emb"]), bool))
    assert iso[400:440].mean() > 0.8 > iso[100:300].mean()


def test_episodios_cobrem_o_video_com_fronteiras_em_silencio():
    falas = [(t, t + 20, " ".join(["palavra"] * 30), "streamer_provavel") for t in range(0, 340, 30)]
    lt = _lt(n=720)
    fl = H.carregar_fala(_tr(falas), 720)
    sg = H.sinais(lt, fl)
    eps = H.episodios(lt, fl, sg)
    assert eps and all(12 <= b - a <= 120 for a, b in eps)
    assert eps[0][0] == 0.0 and abs(eps[-1][1] - 360) < 12      # restos < 12 s no fim são descartados


def test_episodio_dominado_por_personagem_e_reprovado():
    lt = _lt(intruso=(100, 160))
    falas = [(50, 80, " ".join(["help"] * 40), "personagem_provavel"), (80, 82, "nossa", "streamer_provavel")]
    fl = H.carregar_fala(_tr(falas), 720)
    sg = H.sinais(lt, fl)
    iso = H.isolamento(lt, sg["meta"])
    h = H.avaliar_episodio(H.historia_episodio(48, 85, lt, fl, sg, {}, H.PARAM_EP, iso))
    assert not h.aprovado and "personagem" in h.motivo


def test_as_10_perguntas_sempre_respondidas():
    lt = _lt(intruso=(200, 230))
    fl = H.carregar_fala(_tr([(95, 115, "olha isso aqui mano que coisa estranha tem um bicho ali", "streamer_provavel")]), 720)
    sg = H.sinais(lt, fl)
    h = H.historia_episodio(90, 130, lt, fl, sg, {}, H.PARAM_EP, H.isolamento(lt, sg["meta"]))
    assert len(h.perguntas) == 10 and all(isinstance(v, str) and v for v in h.perguntas.values())
