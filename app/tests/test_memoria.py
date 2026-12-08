"""Memória editorial: cadastro idempotente, avaliações validadas e métricas só reais."""
import pytest

from clipo.memoria import Memoria


def test_cadastro_avaliacao_e_metricas(tmp_path):
    m = Memoria(tmp_path / "mem.json")
    v = tmp_path / "corte.mp4"
    v.write_bytes(b"video")
    k = m.registrar(v, criador="Kosky", fontes=[{"url": "https://kick.com/x", "inicio": 2.3, "fim": 55.7}])
    assert m.registrar(v, criador="Kosky", fontes=[]) == k                  # idempotente
    m.avaliar(k, "excelente", notas="referência positiva")
    assert [x["criador"] for x in m.exemplos("excelente")] == ["Kosky"]
    with pytest.raises(ValueError):
        m.avaliar(k, "ótimo")                                               # categoria inexistente
    with pytest.raises(ValueError):
        m.avaliar(k, "ruim", problemas=["chato"])                           # problema inexistente
    m.avaliar(k, "mediano", problemas=["timing", "contexto"])
    assert m.carregar()["videos"][k]["metricas"]["tiktok"] is None          # nada inventado
    with pytest.raises(ValueError):
        m.metricas(k, "tiktok", "2026-11-20", visualizacoes="muitas")       # só números reais
    m.metricas(k, "tiktok", "2026-11-20", visualizacoes=1200, curtidas=90)
    d = m.carregar()
    assert d["videos"][k]["metricas"]["tiktok"]["visualizacoes"] == 1200
    assert len(d["historico"]) == 4                                         # cadastro + 2 avaliações + métricas


def test_medicoes_datadas_caso_de_sucesso_e_soma(tmp_path):
    m = Memoria(tmp_path / "mem.json")
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    a.write_bytes(b"a")
    b.write_bytes(b"b")
    ka, kb = m.registrar(a, criador="Tony", fontes=[]), m.registrar(b, criador="Tony", fontes=[])
    m.metricas(ka, "tiktok", data_medicao="2026-11-19", visualizacoes=100)
    m.metricas(ka, "tiktok", data_medicao="2026-11-20", visualizacoes=150, curtidas=10)   # nova medição, não apaga
    m.metricas(ka, "instagram_reels", "2026-11-18", data_medicao="2026-11-19", visualizacoes=850)
    v = m.carregar()["videos"][ka]
    assert [x["visualizacoes"] for x in v["medicoes"]["tiktok"]] == [100, 150]
    des = m.desempenho(ka)
    assert des["total"] == {"visualizacoes": 1000, "curtidas": 10}
    assert des["sem_dados"] == ["youtube_shorts"] and des["fatia_visualizacoes_pct"]["instagram_reels"] == 85.0
    with pytest.raises(ValueError):
        m.metricas(ka, "tiktok", retencao_media_pct=130)
    with pytest.raises(ValueError):
        m.metricas(ka, "tiktok")                                                           # nada informado
    m.marcar_caso(kb, apelido="X")
    m.marcar_caso(ka, apelido="Pé Grande")
    d = m.carregar()
    assert d["caso_principal"] == ka and d["videos"][kb]["caso_de_sucesso"]["rotulo"] == "anterior"
    assert m.chave_por_arquivo("a.mp4") == ka


def test_camadas_separadas_referencias_e_padroes(tmp_path):
    m = Memoria(tmp_path / "mem.json")
    v = tmp_path / "p3.mp4"
    v.write_bytes(b"p3")
    k = m.registrar(v, criador="Bistecone", fontes=[])
    m.avaliar(k, "ruim", problemas=["jogo_errado"], notas="era GTA 5")
    m.anotar(k, jogo="gta5", status="rejeitado")
    with pytest.raises(ValueError):
        m.anotar(k, jogo="gta7")
    m.selecao(k, "historias", "v1", nota=60, rank=3, n=40)
    c = m.camadas(k)
    assert c["humano"]["avaliacao"] == "ruim" and c["motor"][0]["nota"] == 60       # nota do motor ≠ avaliação humana
    assert c["desempenho"]["total"] == {}                                             # nada publicado, nada inventado
    m.referencia("https://y/x", plataforma="youtube_shorts", criador="X", titulo="t", data_coleta="2026-11-19",
                 metricas={"visualizacoes": 10})
    m.referencia("https://y/x", plataforma="youtube_shorts", criador="X", titulo="t", data_coleta="2026-11-20",
                 metricas={"visualizacoes": 20})
    m.padrao("gancho", "abrir no gancho", evidencias=["pé grande"])
    m.padrao("gancho", "abrir no gancho", status="inconclusivo", contra=["corte y"])
    d = m.carregar()
    assert len(d["referencias"]["https://y/x"]["coletas"]) == 2
    assert d["padroes"]["gancho"]["status"] == "inconclusivo" and len(d["padroes"]["gancho"]["historico_status"]) == 2
