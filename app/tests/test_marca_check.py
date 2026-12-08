"""Detector de marca d'água: acha a marca inteira, quedas de opacidade e sumiço (quadros sintéticos)."""
import numpy as np

from clipo.marca_check import carregar_logo, medir_quadro


def _quadro(opacidade: float, semente: int, x=415, y=753, largura=250):
    rng = np.random.default_rng(semente)
    q = rng.integers(0, 256, (1920, 1080, 3)).astype(np.float32)
    q = (q * 0.3 + rng.integers(0, 256, 3) * 0.7)            # fundo texturizado com cor dominante
    logo, alfa = carregar_logo(largura)
    h, w = alfa.shape
    a = (alfa * opacidade)[..., None]
    q[y:y + h, x:x + w] = a * logo + (1 - a) * q[y:y + h, x:x + w]
    return np.clip(q, 0, 255).astype(np.uint8), logo, alfa


def test_marca_inteira_em_fundos_variados():
    for s in range(6):
        q, logo, alfa = _quadro(1.0, s)
        op, erro = medir_quadro(q, logo, alfa, 415, 753)
        assert op > 0.9 and erro < 30


def test_detecta_marca_ausente():
    for s in range(6):
        q, logo, alfa = _quadro(0.0, s)
        assert medir_quadro(q, logo, alfa, 415, 753)[0] < 0.4


def test_detecta_queda_de_opacidade_no_fade():
    for s in range(6):
        q, logo, alfa = _quadro(0.5, s)
        assert 0.3 < medir_quadro(q, logo, alfa, 415, 753)[0] < 0.75


def test_detecta_marca_fora_do_lugar():
    q, logo, alfa = _quadro(1.0, 1, x=415, y=230)              # marca "pulou" para o topo
    assert medir_quadro(q, logo, alfa, 415, 753)[0] < 0.4
