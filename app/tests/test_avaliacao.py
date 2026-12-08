"""Etapa 0: gabarito humano e métricas de avaliação."""
import json

import pytest

from clipo import avaliacao as av
from clipo.scoring import sentence_units


def _tr(spec):
    return {"segmentos": [{"start": a, "end": b, "text": t,
                           "words": [{"w": w, "s": a + i * (b - a) / len(t.split()),
                                      "e": a + (i + 1) * (b - a) / len(t.split())}
                                     for i, w in enumerate(t.split())]} for a, b, t in spec]}


def _pasta(tmp_path, nome, cortes, spec):
    d = tmp_path / nome
    d.mkdir()
    tr = _tr(spec)
    (d / "transcricao.json").write_text(json.dumps(tr))
    (d / "cortes.json").write_text(json.dumps(cortes))
    (d / "analise.json").write_text(json.dumps({
        "versao": 3, "duracao_analisada": 300, "video": {"path": "x.mp4"},
        "desempenho": {"tempos_s": {"total": 1.0, "analise": 1.0}},
        "linha_do_tempo": {"texto": [0.5] * 300, "audio": [0.2] * 300, "visual": [0.2] * 300}}))
    return d


SPEC = [(10, 14, "Fala bebê tudo bem."), (15, 20, "Por que seu personagem é diferente?"),
        (21, 24, "Você é louco."), (40, 41, "Seguinte"), (60, 70, "Outra conversa sem relação nenhuma.")]


def test_problemas_automaticos_de_borda():
    units = sentence_units(_tr(SPEC))
    p = av.problemas_do_corte((16.0, 22.0), units, [], [], None, 300)
    assert "comeca_no_meio_da_frase" in p and "termina_no_meio_da_frase" in p
    assert av.problemas_do_corte((9.8, 24.4), units, [], [], None, 300) == ["sem_fala"]


def test_metricas_humanas_ficam_pendentes_sem_avaliacao():
    g = {"itens": [], "momentos_relevantes": []}
    h = av.metricas_humanas(g, [{"inicio": 10, "fim": 25, "nota": 80}])
    assert h["precisao@5"] is None and h["cortes_sem_avaliacao"] == 1


def test_gabarito_as_cegas_junta_versoes_e_calcula_precisao(tmp_path):
    c_v2 = [{"id": "c01", "inicio": 10, "fim": 25, "pontuacao": 80, "categoria_rotulo": "x"},
            {"id": "c02", "inicio": 55, "fim": 72, "pontuacao": 60, "categoria_rotulo": "x"}]
    c_v3 = [{"id": "c01", "inicio": 10.5, "fim": 25.4, "pontuacao": 70, "categoria_rotulo": "x"}]
    v2, v3 = _pasta(tmp_path, "v2", c_v2, SPEC), _pasta(tmp_path, "v3", c_v3, SPEC)
    g = av.preparar(v3, [v2, v3], previas=False)
    assert len(g["itens"]) == 2                       # mesmo momento (bordas ±1,5 s) vira 1 item
    assert {it["id"] for it in g["itens"]} == {"m01", "m02"}
    mapa = json.loads((v3 / "gabarito_mapa.json").read_text())
    assert any(len(v) == 2 for v in mapa.values())    # o item comum foi sugerido pelas 2 versões
    alvo = next(it for it in g["itens"] if it["inicio"] == 10)
    av.marcar(v3, alvo["id"], "bom", ["engracado"], "ok")
    with pytest.raises(ValueError):
        av.marcar(v3, alvo["id"], "otimo")
    h = av.metricas_humanas(av.carregar_gabarito(v3), av.metricas_automaticas(v2)["cortes"], k=1)
    assert h["precisao@1"] == 1.0 and h["cortes_com_avaliacao"] == 1
    av.adicionar_momento(v3, av.parse_tempo("1:00"), av.parse_tempo("1:10"), "eu cortaria")
    h = av.metricas_humanas(av.carregar_gabarito(v3), av.metricas_automaticas(v2)["cortes"])
    assert h["cobertura_momentos"] == "1/1"


def test_parse_tempo():
    assert av.parse_tempo("2:15.5") == 135.5 and av.parse_tempo("1:00:00") == 3600 and av.parse_tempo(12) == 12
