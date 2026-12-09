"""Etapa única da marca + controle de qualidade: piscada de 1 quadro, deslocamento e duplicação são reprovados;
regras de direitos, trechos repetidos e narração por cima do clipe."""
import subprocess

import numpy as np
import pytest

from clipo import marca_check, qualidade
from clipo.config import bin_path
from clipo.entrega import aplicar_marca

W, H, FPS = 1080, 1920, 30


def _video_limpo(caminho, segundos=2.0):
    """Fundo que muda (claro → escuro → textura) + tom de áudio, sem marca."""
    subprocess.run([bin_path("ffmpeg"), "-v", "error", "-y",
                    "-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:r={FPS}:d={segundos}",
                    "-f", "lavfi", "-i", f"sine=f=440:d={segundos}:sample_rate=48000",
                    "-vf", "eq=brightness='0.4*sin(t*3)'", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                    "-c:a", "aac", "-shortest", str(caminho)], check=True)


def _quadros(video):
    return [q.copy() for _, q in marca_check.ler_quadros(video, None)]


def _gravar(quadros, caminho):
    p = subprocess.Popen([bin_path("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                          "-crf", "16", str(caminho)], stdin=subprocess.PIPE)
    for q in quadros:
        p.stdin.write(q.tobytes())
    p.stdin.close()
    p.wait()


@pytest.fixture(scope="module")
def com_marca(tmp_path_factory):
    d = tmp_path_factory.mktemp("qc")
    limpo, final = d / "limpo.mp4", d / "final.mp4"
    _video_limpo(limpo)
    x, y, l = qualidade.posicao_marca(W, H)
    aplicar_marca(limpo, final, x, y, l, fps=FPS)
    return d, limpo, final, (x, y, l)


def test_ffmpeg_poe_marca_em_todos_os_quadros(com_marca):
    _, limpo, final, (x, y, l) = com_marca
    r = marca_check.verificar(final, x, y, l, fps_amostra=None)
    assert r["aprovado"] and r["quadros"] >= 59 and r["quadros_com_falha"] == 0
    assert marca_check.verificar(limpo, x, y, l, fps_amostra=5)["opacidade_mediana"] < 0.3   # limpo não tem marca


def test_piscada_de_um_quadro_e_reprovada(com_marca):
    d, limpo, final, (x, y, l) = com_marca
    qs, ql = _quadros(final), _quadros(limpo)
    qs[37] = ql[37]                                   # some em UM quadro (1/30 s)
    _gravar(qs, d / "pisca.mp4")
    r = marca_check.verificar(d / "pisca.mp4", x, y, l, fps_amostra=None)
    assert not r["aprovado"] and r["quadros_com_falha"] >= 1
    assert any(abs(f["t"] - 37 / FPS) < 0.05 for f in r["falhas_exemplo"])


def test_marca_deslocada_e_reprovada(com_marca):
    d, limpo, _, (x, y, l) = com_marca
    out = d / "deslocada.mp4"
    aplicar_marca(limpo, out, x + 60, y, l, fps=FPS)
    assert not marca_check.verificar(out, x, y, l, fps_amostra=None)["aprovado"]


def test_marca_duplicada_e_detectada(com_marca):
    d, _, final, (x, y, l) = com_marca
    out = d / "dupla.mp4"
    aplicar_marca(final, out, 120, 300, l, fps=FPS)     # 2ª marca em outro lugar
    assert marca_check.procurar_duplicada(out, x, y, l)["duplicada"]
    assert not marca_check.procurar_duplicada(final, x, y, l)["duplicada"]


def _dados(*clipes, falas=()):
    cenas, t = [], 0
    for cid, fonte, a, b in clipes:
        cenas.append({"tipo": "clipe", "inicio": t, "duracao": 600,
                      "clipe": {"id": cid, "fonte": fonte, "trechos_abs": [[a, b]], "legendas": []}})
        t += 600
    return {"id": "t", "fps": 60, "largura": W, "altura": H, "duracao": t, "cenas": cenas, "falas": list(falas)}


def test_direitos_bloqueia_fonte_sem_autorizacao(tmp_path, monkeypatch):
    memoria = tmp_path / "memoria"
    memoria.mkdir()
    (memoria / "criadores.json").write_text('{"criadores":{"Tonyboy":{"autorizado":true}}}')
    monkeypatch.setattr(qualidade, "ROOT", tmp_path)
    ok = _dados(("x", "01_Lives/tony-FxieCip9ZA8-2026-11-18/b.mp4", "1h00:00", "1h00:10"))
    ruim = _dados(("y", "01_Lives/paitambemjoga-1CU9Q4qchRg-2026-11-19/c.mp4", "0h01:00", "0h01:10"))
    assert qualidade.checar_direitos(ok)["ok"]
    assert not qualidade.checar_direitos(ruim)["ok"]
    assert not qualidade.checar_direitos(None)["ok"]


def test_trecho_repetido_e_reprovado():
    f = "01_Lives/tony-FxieCip9ZA8-2026-11-18/b.mp4"
    assert qualidade.checar_duplicados(_dados(("a", f, "1h00:00", "1h00:20"), ("b", f, "1h00:30", "1h00:40")))["ok"]
    assert not qualidade.checar_duplicados(_dados(("a", f, "1h00:00", "1h00:20"), ("b", f, "1h00:15", "1h00:40")))["ok"]


def test_narracao_por_cima_do_clipe_e_reprovada():
    d = _dados(("a", "01_Lives/tony-x/b.mp4", 0, 10), falas=[{"inicio": 120, "dur": 120, "texto": "oi"}])
    mom = np.array([[t / 10, -16.0] for t in range(0, 100)])
    r = qualidade.checar_voz(d, mom)
    assert not r["ok"] and r["falas"][0]["sobre_clipe_em_s"]


def test_finalizacao_nao_estoura_pico_com_dinamica_alta(tmp_path):
    """Regressão: loudnorm caía no modo dinâmico (LRA alto) e estourava +2,7 dBTP no início."""
    limpo, final = tmp_path / "dinamico.mp4", tmp_path / "final.mp4"
    subprocess.run([bin_path("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s={W}x{H}:r={FPS}:d=4",
                    "-f", "lavfi", "-i", "aevalsrc='if(lt(t,0.3),0.9,0.02)*sin(2*PI*220*t)':s=48000:d=4",
                    "-c:v", "libx264", "-pix_fmt", "yuvj420p", "-c:a", "aac", "-shortest", str(limpo)], check=True)
    x, y, l = qualidade.posicao_marca(W, H)
    aplicar_marca(limpo, final, x, y, l, fps=FPS)
    au, _ = qualidade.checar_audio(final, alvo=qualidade._ebur128(final)[0]["I"])   # aqui só importa o pico
    assert au["pico_real_dbtp"] <= -1.0 and au["trechos_saturados"] == 0
    assert qualidade.checar_formato(qualidade.sonda(final), W, H, FPS)["pix_fmt"] == "yuv420p"


def test_gta_mal_pronunciado_reprova_mesmo_com_erro_geral_baixo():
    d = {"fps": 60, "cenas": [], "falas": [{"inicio": 0, "dur": 300,
                                             "texto": "Quatro detalhes do GTA seis que a galera só percebeu ao vivo."}]}
    mom = np.array([[t / 10, -16.0] for t in range(0, 60)])
    ouvido = lambda frase: {"segmentos": [{"words": [{"w": w, "s": 0.2 * i} for i, w in enumerate(frase.split())]}]}
    ruim = qualidade.checar_voz(d, mom, ouvido("Quatro detalhes do Geta 6 que a galera só percebeu ao vivo."))
    bom = qualidade.checar_voz(d, mom, ouvido("Quatro detalhes do GTA 6 que a galera só percebeu ao vivo."))
    assert not ruim["ok"] and ruim["falas"][0]["termos_errados"] == ["gta"]
    assert bom["ok"]


def test_marca_classica_85_presente_e_ausente():
    """Layout clássico: logo recortada a 85% — presente passa, ausente reprova (limite calibrado no Pé Grande)."""
    from clipo.marca_check import carregar_logo, medir_quadro
    rng = np.random.default_rng(3)
    logo, alfa = carregar_logo(270, recortar=True)
    h, w = alfa.shape
    for op_real, esperado in ((0.85, True), (0.0, False), (0.42, False)):
        q = (rng.integers(0, 256, (1920, 1080, 3)) * 0.3 + rng.integers(0, 256, 3) * 0.7).astype(np.float32)
        a = (alfa * op_real)[..., None]
        q[736:736 + h, 405:405 + w] = a * logo + (1 - a) * q[736:736 + h, 405:405 + w]
        op, _ = medir_quadro(np.clip(q, 0, 255).astype(np.uint8), logo, alfa, 405, 736, opacidade=0.85)
        assert (op >= 0.8) == esperado
