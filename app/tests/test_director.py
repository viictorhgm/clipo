"""CLIPØ Director (experimental): lógica de descoberta, filtros e torneio — sem modelo (juiz simulado)."""
import numpy as np

from clipo.director import nucleo as D


class _H:
    def __init__(self, a, b):
        self.inicio, self.fim = a, b


def test_descoberta_une_detectores_sem_duplicar():
    tri = [{"inicio": 0, "fim": 45, "p_sim": .9}, {"inicio": 20, "fim": 65, "p_sim": .8}, {"inicio": 200, "fim": 245, "p_sim": .7}]
    cs = D.descobrir("v.mp4", tri, [_H(30, 70), _H(400, 450)], [{"inicio": 210, "fim": 260, "pontuacao": 5},
                                                                   {"inicio": 900, "fim": 960, "pontuacao": 4}])
    assert [(c.inicio, c.origem) for c in cs] == [(0, "triagem"), (200, "triagem"), (400, "compreensao_v2"), (900, "v4")]


def test_filtros_eliminatorios_e_contexto_que_nao_apareceu():
    a = D.Candidato("v", 0, 40, "t", ficha={"x": 1}, prob={"p_menu_carregamento_ou_deslocamento": .8})
    b = D.Candidato("v", 500, 540, "t", ficha={"x": 1}, prob={"p_falta_contexto_antes": .9},
                    expansoes=[{}, {}])                       # já expandiu 2× e continua sem contexto
    c = D.Candidato("v", 900, 940, "t", ficha={"x": 1}, prob={"p_apenas_gritaria": .2})
    d = D.Candidato("v", 1300, 1340, "t", ficha={}, prob={})  # ficha ilegível
    D.eliminar([a, b, c, d], {})
    assert "menu" in a.rejeitado and "contexto" in b.rejeitado and not c.rejeitado and "ilegível" in d.rejeitado


def test_cena_repetida_fica_so_a_melhor():
    emb = np.ones((4000, 8), np.float16)
    a = D.Candidato("v", 100, 140, "t", p_triagem=.9, ficha={"x": 1})
    b = D.Candidato("v", 160, 200, "t", p_triagem=.5, ficha={"x": 1})
    D.eliminar([a, b], {"v": {"emb": emb}})
    assert not a.rejeitado and "repetida" in b.rejeitado


def test_torneio_conta_inconsistencia_como_empate(monkeypatch, tmp_path):
    cs = [D.Candidato("v", t, t + 40, "t", p_triagem=1 - t / 1000, ficha={"acontecimento": "x"}) for t in (0, 100, 200, 300)]
    pac = {}
    for c in cs:
        d = tmp_path / c.chave; d.mkdir()
        (d / "entrada.json").write_text('{"duracao": 40, "quadros": [], "fala": ""}')
        pac[c.chave] = d
    monkeypatch.setattr(D, "CACHE", tmp_path)
    monkeypatch.setattr(D, "_pacote_par", lambda a, b, pa, pb: f"{a.chave}|{b.chave}")
    monkeypatch.setattr(D.J, "julgar", lambda *a, **k: None)
    monkeypatch.setattr(D.J, "versao_prompt", lambda *a, **k: "v")

    def ler(p, v):                       # juiz simulado: prefere sempre o candidato que começa em 0; com viés de posição
        a, b = p.split("|")              # (prefere "A") nos demais confrontos → inconsistente ao inverter a ordem
        if a.endswith("@0-40"):
            return {"json": {"preferido": "A"}}
        if b.endswith("@0-40"):
            return {"json": {"preferido": "B"}}
        return {"json": {"preferido": "A"}}
    monkeypatch.setattr(D.J, "ler", ler)
    log = []
    D.torneio(cs, pac, 2, log)
    assert cs[0].pontos == 2 and any("inconsistência" in x for x in log)
    assert all(c.pontos == 0.5 or c.pontos == 1.0 for c in cs[1:])
