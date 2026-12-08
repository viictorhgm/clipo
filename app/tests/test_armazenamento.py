"""Gerenciador de armazenamento: classificação, duplicados e garantia de que nada é apagado."""
from pathlib import Path

from clipo import armazenamento as arm


def test_classificacao_protege_originais_e_finalizados():
    c = lambda s: arm.classificar(Path(s))[0]
    assert c("01_Lives/tony/bloco.mp4") == "protegido"
    assert c("04_Finalizados/lote/01.mp4") == "protegido"
    assert c("05_Identidade/marca-dagua.png") == "protegido"
    assert c("02_Cortes_IA/x/analise.json") == "protegido"
    assert c("01_Lives/tony/b06.parte-video") == "intermediário"            # sobra de download
    assert c(".clipo/cache/x.wav") == "regenerável"
    assert c(".clipo/cache/x.fontes.json") == "protegido"                   # refazer custa Whisper
    assert c("03_Para_Editar/lote/01.parte1.mp4") == "intermediário"
    assert c("03_Para_Editar/laboratorio-madrugada/demo.mp4") == "laboratório"


def test_varredura_acha_duplicados_e_nao_apaga_nada(tmp_path):
    (tmp_path / "03_Para_Editar").mkdir()
    (tmp_path / "04_Finalizados").mkdir()
    dado = b"x" * 2_000_000
    a = tmp_path / "04_Finalizados" / "final.mp4"
    b = tmp_path / "03_Para_Editar" / "copia.mp4"
    a.write_bytes(dado)
    b.write_bytes(dado)
    antes = sorted(p.name for p in tmp_path.rglob("*") if p.is_file())
    r = arm.varrer(tmp_path)
    assert len(r["duplicados"]) == 1 and r["duplicados"][0]["bytes_recuperaveis"] == 2_000_000
    assert r["modo"].startswith("diagnóstico")
    assert sorted(p.name for p in tmp_path.rglob("*") if p.is_file()) == antes   # nada foi apagado
    assert not any(hasattr(arm, n) for n in ("apagar", "excluir", "limpar", "remover"))
