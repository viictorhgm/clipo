"""Proteção de recursos do executor do modelo: limites, trava de execução única e parada segura."""
import pytest

from clipo.compreensao import recursos as R


def _e(**kw):
    return {"termico": 0, "aviso_pmset": False, "pressao": 1, "livre_pct": 60, "swap_livre_mb": 2000, **kw}


def test_normal_nao_pausa():
    assert R.problemas(_e()) == []


@pytest.mark.parametrize("campo,valor,trecho", [("termico", 1, "temperatura"), ("aviso_pmset", True, "térmico"),
                                                ("pressao", 2, "pressão"), ("livre_pct", 10, "memória livre"),
                                                ("swap_livre_mb", 100, "swap")])
def test_cada_limite_dispara_pausa(campo, valor, trecho):
    assert any(trecho in p for p in R.problemas(_e(**{campo: valor})))


def test_estado_real_e_legivel():
    e = R.estado()
    assert set(e) >= {"termico", "pressao", "livre_pct", "swap_livre_mb"}


def test_trava_impede_dois_executores(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "DIR", tmp_path); monkeypatch.setattr(R, "TRAVA", tmp_path / "modelo.lock")
    with R.Trava():
        with pytest.raises(SystemExit):
            R.Trava(esperar_s=0).__enter__()


def test_arquivo_parar_interrompe(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "ARQ_PARAR", tmp_path / "PARAR")
    assert R.deve_parar() is None
    (tmp_path / "PARAR").write_text("")
    assert "PARAR" in R.deve_parar() and R.aguardar(lambda m: None) is False
