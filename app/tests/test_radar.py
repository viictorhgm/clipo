"""Radar: crescimento só com 2+ fotografias, repostagens, agrupamento de momentos e fontes autorizadas."""
from clipo import radar


def test_crescimento_so_existe_com_duas_fotografias(tmp_path):
    arq = tmp_path / "fotos.jsonl"
    it = {"id": "a", "url": "u", "titulo": "GTA 6 bug", "views": 1000, "publicado": 0}
    radar.fotografar([it], "Kosky", "kick", agora=36000, arq=arq)          # 10 h depois da publicação
    t = radar.tendencia(arq, agora=36000)["a"]
    assert t["crescimento_medido_vph"] is None and t["media_desde_publicacao_vph"] == 100.0
    radar.fotografar([{**it, "views": 1600}], "Kosky", "kick", agora=36000 + 7200, arq=arq)  # +600 em 2 h
    t = radar.tendencia(arq)["a"]
    assert t["crescimento_medido_vph"] == 300.0 and t["fotos"] == 2


def test_repostagem_e_momentos_repetidos():
    orig = [{"url": "orig", "titulo": "Kosky quebrou o GTA 6 primeiro brasileiro"}]
    itens = radar.marcar_repostagens([{"url": "x", "titulo": "KOSKY QUEBROU O GTA 6 - primeiro brasileiro!!"},
                                      {"url": "y", "titulo": "Tony assalta banco"}], orig)
    assert itens[0].get("repostagem_de") == "orig" and "repostagem_de" not in itens[1]
    grupos = radar.agrupar_momentos([
        {"id": 1, "duracao": 30, "texto": "vou tentar roubar o carro dele ixi fodeu joga no twitter primeiro jogador"},
        {"id": 2, "duracao": 180, "texto": "que sinistro vou tentar roubar o carro dele ixi fodeu joga no twitter primeiro jogador decepcionante"},
        {"id": 3, "duracao": 19, "texto": "imagina o cara jogando serinho tira foto do pe dos npc"}])
    assert len(grupos) == 2 and grupos[0][0]["id"] == 2                     # o mais longo representa o grupo


def test_so_criadores_autorizados_e_canais_principais():
    cad = {"criadores": {"A": {"autorizado": True, "canais": [{"url": "1", "status": "principal"},
                                                             {"url": "2", "status": "terceiro"},
                                                             {"url": "3", "status": "secundario_a_confirmar"}]},
                         "B": {"autorizado": False, "canais": [{"url": "4", "status": "principal"}]}}}
    assert [c["url"] for _, c in radar.fontes_ativas(cad)] == ["1"]
