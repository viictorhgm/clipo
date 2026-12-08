"""Captura de live em blocos: cálculo dos fragmentos e proteção contra sobrescrita."""
import pytest

from clipo import live


def test_fragmentos_cobrem_o_intervalo_pedido():
    r = live.fragmentos(1800, 1860, 5)
    assert (r.start, r.stop) == (360, 372)
    r = live.fragmentos(1802, 1803, 5)                 # intervalo dentro de um fragmento
    assert list(r) == [360]
    assert live.fragmentos(0, 7, 5).stop == 2


def test_escolhe_maior_resolucao_ate_o_limite():
    fm = {"303": {"vcodec": "vp9", "height": 1080, "fps": 60, "tbr": 4800},
          "308": {"vcodec": "vp9", "height": 1440, "fps": 60, "tbr": 9000},
          "299": {"vcodec": "avc1", "height": 1080, "fps": 60, "tbr": 5100},
          "140": {"vcodec": "none", "acodec": "mp4a"}}
    assert live.escolher_video(fm, 1440)["height"] == 1440
    assert live.escolher_video(fm, 1080)["tbr"] == 5100


def test_nao_sobrescreve(tmp_path):
    f = tmp_path / "bloco.mp4"
    f.write_bytes(b"x")
    with pytest.raises(FileExistsError):
        live.capturar("https://youtu.be/x", 0, 10, f)
    assert f.read_bytes() == b"x"
