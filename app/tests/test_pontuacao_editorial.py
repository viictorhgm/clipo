import pytest
from clipo.pontuacao_editorial import classificar, faixa, nota


def test_pesos_e_faixas():
    assert nota({"gancho": 10, "interesse": 10, "humor": 10, "clareza": 10, "desfecho": 10}) == 10
    assert nota({"gancho": 8, "interesse": 8, "humor": 8, "clareza": 8, "desfecho": 8}) == 8
    assert nota({"gancho": 10, "interesse": 0, "humor": 0, "clareza": 0, "desfecho": 0}) == 2.5
    assert faixa(6.99) == "rejeitar" and faixa(7.0) == "revisão manual" and faixa(8.49) == "revisão manual"
    assert faixa(8.5) == "prioritário"


def test_exige_todos_os_criterios_e_faixa_valida():
    with pytest.raises(ValueError):
        nota({"gancho": 9})
    with pytest.raises(ValueError):
        nota({"gancho": 11, "interesse": 1, "humor": 1, "clareza": 1, "desfecho": 1})


def test_classificar_ordena():
    r = classificar([{"id": "a", "notas": dict.fromkeys(["gancho", "interesse", "humor", "clareza", "desfecho"], 6)},
                     {"id": "b", "notas": dict.fromkeys(["gancho", "interesse", "humor", "clareza", "desfecho"], 9)}])
    assert [c["id"] for c in r] == ["b", "a"] and r[0]["faixa"] == "prioritário" and r[1]["faixa"] == "rejeitar"
