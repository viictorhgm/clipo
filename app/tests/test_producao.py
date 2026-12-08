"""Modo produção: recusa fontes de desenvolvimento, divide a live em blocos com sobreposição, nomes estáveis."""
import pytest

from clipo import producao as P


def test_recusa_fontes_de_desenvolvimento_sem_rede():
    for vid in ("FxieCip9ZA8", "x50ONQrBPRM", "1CU9Q4qchRg"):
        with pytest.raises(SystemExit, match="desenvolvimento"):
            P.fonte(f"https://www.youtube.com/watch?v={vid}")


def test_blocos_de_30min_com_sobreposicao_cobrem_a_live_toda():
    bs = P.blocos(30266)
    assert len(bs) == 17
    assert bs[0] == (0, 0.0, 1800) and bs[1] == (1, 1680, 3600)
    assert bs[-1][2] == 30266
    assert all(b[1] < a[2] for a, b in zip(bs, bs[1:]))            # sem buraco entre blocos


def test_id_e_faixa():
    assert P._id("https://youtu.be/aeQySTmE9qY") == "aeQySTmE9qY"
    assert P._id("https://www.youtube.com/watch?v=aeQySTmE9qY&t=10") == "aeQySTmE9qY"
    assert P._faixa("2-4") == [1, 2, 3] and P._faixa("5") == [4] and P._faixa(None) is None


def test_trava_por_bloco_impede_download_duplo(tmp_path):
    dst = tmp_path / "b05.mp4"
    t1 = P._trava_bloco(dst)
    with pytest.raises(P.Ocupado):
        P._trava_bloco(dst)                            # 2º baixador no mesmo bloco é recusado
    t1.close()
    P._trava_bloco(dst).close()                        # liberada quando o 1º termina (ou morre)


def test_parcial_em_uso_nunca_e_tocado(tmp_path):
    dst = tmp_path / "b05.mp4"
    vivo = tmp_path / "b05.parcial.mp4.part"
    vivo.write_bytes(b"x")                             # acabou de ser escrito → outro processo está baixando
    with pytest.raises(P.Ocupado):
        P._guardar_parciais_abandonados(dst, log=lambda *a: None)
    assert vivo.exists()


def test_parcial_abandonado_e_preservado(tmp_path):
    import os
    dst = tmp_path / "b05.mp4"
    (tmp_path / "b05.parcial.mp4.part").write_bytes(b"x" * 10)
    velho = __import__("time").time() - 600
    os.utime(tmp_path / "b05.parcial.mp4.part", (velho, velho))
    P._guardar_parciais_abandonados(dst, log=lambda *a: None)
    guardados = list(tmp_path.glob("b05.parcial.mp4.part.abandonado-*"))
    assert len(guardados) == 1 and guardados[0].read_bytes() == b"x" * 10


def test_nome_da_pasta_usa_data_da_transmissao():
    f = {"data_transmissao": "2026-11-21", "canal": "tonyboy", "titulo": "sabadinho na relíquia", "id": "abc12345678"}
    assert P.pasta_producao(f).name == "2026-11-21-tonyboy-sabadinho-na-reliquia-abc12345678"
