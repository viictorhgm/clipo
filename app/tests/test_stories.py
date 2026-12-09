import json

from clipo import qualidade
from clipo.stories import preparar as P
from clipo.stories import sons


def test_caixa_normalizada():
    assert P.norm_caixa([0, 156, 606, 340]) == [0.0, round(156 / 1440, 5), round(606 / 2560, 5), round(340 / 1440, 5)]


def test_palavras_com_inicios_explicitos_e_distribuidos():
    ws = P.palavras_da_fala("Eu virei um sapo!", 522.74, 524.1, [522.74, 523.38])
    assert [w for w, _, _ in ws] == ["Eu", "virei", "um", "sapo!"]
    assert ws[0][1] == 522.74 and ws[1][1] == 523.38
    assert all(a[1] < b[1] for a, b in zip(ws, ws[1:]))      # ordem preservada
    assert ws[-1][2] == 524.1


def test_blocos_no_maximo_3_palavras_e_quebra_em_pontuacao():
    pals = P.palavras_da_fala("Maluco, eu tava indo comprar roupa!", 402.12, 403.88, None)
    bs = P.blocos(pals, 401.95, 5.6)
    assert bs[0]["palavras"][0]["w"] == "Maluco,"
    assert len(bs[0]["palavras"]) == 1                          # vírgula fecha o bloco
    assert all(len(b["palavras"]) <= 3 for b in bs)
    assert all(b["ini"] < b["fim"] for b in bs)
    assert all(bs[i]["fim"] <= bs[i + 1]["ini"] for i in range(len(bs) - 1))


def test_sons_sintetizados_tem_duracao_e_sem_corte(tmp_path):
    f = sons.gerar(tmp_path, 4.0)
    import soundfile as sf
    for nome, arq in f.items():
        a, sr = sf.read(arq)
        assert sr == 48000 and a.ndim == 2 and len(a) > 0
        assert abs(a).max() < 0.99, nome                       # nunca estoura


def test_direitos_compilacao_multicriador(monkeypatch, tmp_path):
    cad = {"criadores": {"Cellbit": {"autorizado": True}, "Fulano": {"autorizado": False},
                         "_fontes_compilacao": {"WfaH3xD1lSY": {"autorizado": True}}}}
    (tmp_path / "memoria").mkdir()
    (tmp_path / "memoria/criadores.json").write_text(json.dumps(cad))
    monkeypatch.setattr(qualidade, "ROOT", tmp_path)
    base = {"cenas": [{"tipo": "clipe", "clipe": {"id": "a", "fonte": "01_Lives/snakegta6-X/c.mp4",
                                                   "trechos_abs": [[1, 2]], "criador": "Cellbit"}}]}
    assert qualidade.checar_direitos(base)["ok"]
    base["cenas"][0]["clipe"]["criador"] = "Fulano"             # criador não autorizado na mesma compilação
    assert not qualidade.checar_direitos(base)["ok"]


def test_repeticao_proposital_nao_conta_como_duplicado():
    c1 = {"tipo": "gancho", "clipe": {"id": "g", "fonte": "f", "trechos_abs": [[501, 507]], "repeticao": True}}
    c2 = {"tipo": "clipe", "clipe": {"id": "v", "fonte": "f", "trechos_abs": [[488, 507]]}}
    assert qualidade.checar_duplicados({"cenas": [c1, c2]})["ok"]
    c1["clipe"]["repeticao"] = False
    assert not qualidade.checar_duplicados({"cenas": [c1, c2]})["ok"]


def test_caixa_da_webcam_sempre_dentro_da_regiao():
    from clipo.stories.rastreio import caixa_do_rosto
    reg = [1985, 662, 555, 325]                       # webcam real do vídeo do carro (região mais baixa que larga)
    for x, y, f in [(2260, 800, 150), (2000, 670, 300), (2540, 980, 90), (2200, 700, 400)]:
        x0, y0, w, h = caixa_do_rosto(x, y, f, reg)
        assert reg[0] <= x0 and x0 + w <= reg[0] + reg[2] + 1e-6
        assert reg[1] <= y0 and y0 + h <= reg[1] + reg[3] + 1e-6
        assert abs(w / h - 1.5) < 1e-6
