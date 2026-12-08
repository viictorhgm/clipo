"""Testes das regras de corte (15–60 s, sem cortar frases) e do léxico de falas."""
import numpy as np

from clipo.config import AnalysisConfig
from clipo.scoring import fuse, select_clips, snap_window
from clipo.text_signals import analyze_text, find_hits, tokens
from clipo.webcam import detect_webcam, manual_webcam

CFG = AnalysisConfig()


def _segs(spec):
    return {"segmentos": [{"start": a, "end": b, "text": t, "words": []} for a, b, t in spec]}


def test_snap_nao_corta_frase_no_inicio_nem_no_fim():
    segs = [(10.0, 14.5), (14.8, 22.0), (22.3, 31.0), (31.2, 40.0)]
    a, b = snap_window(12.0, 33.0, 20, 100, segs, CFG)
    # começa no início da frase (com folga de até 0,25 s) e termina no fim dela (folga até 0,5 s)
    assert 9.75 <= a <= 10.0 and 40.0 <= b <= 40.5


def test_snap_respeita_maximo_de_60s_terminando_em_fim_de_frase():
    segs = [(0, 20), (20.5, 45), (45.5, 58), (58.5, 75)]
    a, b = snap_window(0, 80, 30, 200, segs, CFG)
    # termina no fim da frase das 58 s; a folga não invade a frase seguinte (58,5 s)
    assert b - a <= 60 and 58 <= b < 58.5


def test_snap_respeita_minimo_de_15s():
    a, b = snap_window(50, 55, 52, 300, [], CFG)
    assert b - a >= 15


def test_snap_nao_passa_do_fim_do_video():
    a, b = snap_window(170, 190, 175, 180, [], CFG)
    assert b <= 180 and b - a >= 15


def test_lexico_reconhece_risada_susto_e_frases():
    tr = _segs([(1, 3, "kkkkkk que susto"), (5, 8, "cala a boca mano"), (9, 11, "vai vai vai matei")])
    cats = {h["cat"] for h in find_hits(tokens(tr))}
    assert {"risada", "susto", "discussao", "exaltacao", "jogo"} <= cats


def test_lexico_ignora_acentos():
    tr = _segs([(1, 3, "Não acredito, MEU DEUS!")])
    cats = {h["cat"] for h in find_hits(tokens(tr))}
    assert "exaltacao" in cats and "susto" in cats


def _signals(n, evento_em=None):
    z = [0.0] * n
    aud = {k: list(z) for k in ("loud_db", "loud_rel", "energia", "grito", "risada", "susto", "silencio")}
    aud["pitch_rel"] = [1.0] * n
    vis = {k: list(z) for k in ("movimento", "movimento_rel", "flash", "corte_cena", "acao", "explosao", "reacao_cam")}
    if evento_em is not None:
        for s in range(evento_em, evento_em + 4):
            aud["grito"][s] = 0.9; aud["energia"][s] = 0.9; aud["loud_rel"][s] = 10; aud["pitch_rel"][s] = 1.6
            vis["explosao"][s] = 0.9; vis["acao"][s] = 0.8
    return aud, vis


def _fala(i):
    """Frase distinta e pontuada (fala realista: não repete e tem fim de frase)."""
    return f"palavra{i}a palavra{i}b palavra{i}c palavra{i}d."


def test_evento_multimodal_gera_corte_com_nota_alta_e_motivos():
    n = 180
    tr = _segs([(i, i + 4.5, _fala(i)) for i in range(0, 180, 5) if not 88 <= i <= 92]
               + [(90, 92, "Meu deus, que susto! Caralho.")])
    aud, vis = _signals(n, evento_em=90)
    txt = analyze_text(tr, n)
    f = fuse(aud, vis, txt, n, CFG)
    clips = select_clips(f, aud, vis, txt, tr, n, CFG)
    assert clips, "deveria sugerir pelo menos um corte"
    c = clips[0]
    assert c["inicio"] <= 90 <= c["fim"]
    assert 15 <= c["duracao"] <= 60
    assert c["pontuacao"] >= 70
    assert c["faixas_concordando"] >= 2
    assert any("Grito" in m for m in c["motivos"])


def test_video_calmo_nao_gera_cortes():
    n = 120
    aud, vis = _signals(n)
    tr = _segs([(i, i + 4.5, "tudo tranquilo aqui") for i in range(0, 120, 5)])
    txt = analyze_text(tr, n)
    f = fuse(aud, vis, txt, n, CFG)
    assert select_clips(f, aud, vis, txt, tr, n, CFG) == []


def test_webcam_detecta_rosto_estavel_no_canto():
    faces = [{"t": i * 2, "boxes": [[0.85, 0.05, 0.06, 0.1]]} for i in range(30)]
    cam = detect_webcam(faces, 16 / 9)
    assert cam["tipo"] == "sobreposta" and cam["x"] + cam["w"] <= 1.0
    assert cam["x"] <= 0.85 and cam["confianca"] > 0.8


def test_webcam_manual_em_pixels():
    cam = manual_webcam(1500, 40, 400, 225, width=1920, height=1080)
    assert cam["metodo"] == "manual" and abs(cam["w"] - 400 / 1920) < 1e-3


def test_sem_rosto_pede_ajuste_manual():
    assert detect_webcam([{"t": 0, "boxes": []}], 16 / 9)["tipo"] == "nao_detectada"


def test_download_parcial_do_youtube_pede_so_o_trecho_inicial():
    from clipo.ingest import _ydl_opts

    parcial = _ydl_opts("video-abc123-primeiros300s", 300)
    trechos = list(parcial["download_ranges"]({"duration": 1918, "id": "x"}, None))
    assert trechos == [{"start_time": 0, "end_time": 300.0}]
    assert "primeiros300s" in parcial["outtmpl"]
    assert "download_ranges" not in _ydl_opts("video-abc123")


# ------------------------------------------------------------ correções do teste real (v2)
def _w(spec):
    """Transcrição com palavras: [(inicio, fim, "palavra"), ...] num único segmento."""
    return {"segmentos": [{"start": spec[0][0], "end": spec[-1][1], "text": " ".join(p for _, _, p in spec),
                           "words": [{"w": p, "s": a, "e": b, "p": 1.0} for a, b, p in spec]}]}


def test_frase_continua_depois_de_virgula_e_quebra_em_ponto_ou_pausa():
    from clipo.scoring import _sentence_bounds

    tr = _w([(45.4, 46.0, "você"), (46.0, 47.96, "praia,"), (48.02, 49.1, "casa."),
             (49.94, 50.7, "ladrão."), (51.0, 52.0, "sem"), (53.0, 54.0, "pontuação")])
    assert _sentence_bounds(tr) == [(45.4, 49.1), (49.94, 50.7), (51.0, 52.0), (53.0, 54.0)]


def test_corte_nao_comeca_no_meio_de_frase_que_vem_de_virgula():
    from clipo.scoring import _sentence_bounds

    tr = _w([(45.4, 47.96, "praia,"), (48.02, 49.1, "casa."), (50.0, 70.0, "fala."), (71.0, 80.0, "fim.")])
    a, b = snap_window(48.0, 75.0, 60, 300, _sentence_bounds(tr), CFG)
    assert 45.15 <= a <= 45.4 and 80.0 <= b <= 80.5


def test_cortes_nao_se_sobrepoem():
    n = 200
    tr = _segs([(i, i + 4.0, _fala(i)) for i in range(0, 200, 5)])
    aud, vis = _signals(n, evento_em=60)
    for s in range(75, 79):  # segundo evento logo depois do primeiro
        aud["grito"][s] = 0.9; aud["energia"][s] = 0.9; vis["explosao"][s] = 0.9
    txt = analyze_text(tr, n)
    clips = select_clips(fuse(aud, vis, txt, n, CFG), aud, vis, txt, tr, n, CFG)
    for i, c in enumerate(clips):
        for d in clips[i + 1:]:
            assert min(c["fim"], d["fim"]) - max(c["inicio"], d["inicio"]) <= 2.0


def test_pedido_de_curtida_baixa_a_nota():
    n = 120
    base = [(i, i + 4.0, _fala(i)) for i in range(0, 120, 5) if i != 60]
    aud, vis = _signals(n, evento_em=60)
    tr_ok = _segs(base + [(60, 62, "meu deus que susto")])
    tr_like = _segs(base + [(60, 62, "meu deus que susto"), (64.2, 64.9, "já curtiu? se inscreve")])
    notas = []
    for tr in (tr_ok, tr_like):
        txt = analyze_text(tr, n)
        clips = select_clips(fuse(aud, vis, txt, n, CFG), aud, vis, txt, tr, n, CFG)
        notas.append(max((c["pontuacao"] for c in clips), default=0))
    assert notas[1] <= notas[0] - 10


def test_cobertura_de_fala_por_segundo():
    from clipo.text_signals import word_coverage

    cov = word_coverage(_w([(1.0, 1.5, "oi"), (2.0, 4.0, "tudo")]), 6)
    assert list(np.round(cov, 2)) == [0.0, 0.5, 1.0, 1.0, 0.0, 0.0]


def test_risada_no_audio_nao_dispara_em_fala_comum(tmp_path):
    """Sílabas a 5 Hz (ritmo de fala e de "ha-ha-ha"): só conta risada sem palavras transcritas."""
    import soundfile as sf
    from clipo.audio_signals import SR, analyze_audio

    t = np.arange(20 * SR) / SR
    y = (0.3 * np.sin(2 * np.pi * 220 * t) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 5 * t)))).astype(np.float32)
    wav = tmp_path / "ritmo.wav"
    sf.write(wav, y, SR)
    sem_fala = np.array(analyze_audio(wav, 20)["risada"])
    com_fala = np.array(analyze_audio(wav, 20, np.ones(20))["risada"])
    assert sem_fala[2:-2].max() > 0.3
    assert com_fala.max() < 0.05


def test_grito_mede_volume_so_nos_trechos_com_som(tmp_path):
    """Muito silêncio antes da fala não pode fazer fala comum parecer +40 dB."""
    import soundfile as sf
    from clipo.audio_signals import SR, analyze_audio

    t = np.arange(10 * SR) / SR
    fala = (0.2 * np.sin(2 * np.pi * 180 * t)).astype(np.float32)
    y = np.concatenate([np.zeros(60 * SR, np.float32) + 1e-4, fala])
    wav = tmp_path / "silencio_e_fala.wav"
    sf.write(wav, y, SR)
    rel = np.array(analyze_audio(wav, 70)["loud_rel"])
    assert rel[62:69].max() < 6


def test_webcam_mede_a_moldura_real_pelas_bordas_fixas():
    """Webcam redonda no canto superior esquerdo (23% × 42%) com rosto pequeno dentro."""
    H, W = 180, 320
    yy, xx = np.mgrid[0:H, 0:W]
    rng = np.random.default_rng(0)
    soma = rng.binomial(50, 0.2, (H, W)).astype(np.float32)          # gameplay: borda em ~20% dos quadros
    r, cx, cy = 37, 37, 37
    anel = np.abs(np.hypot(xx - cx, yy - cy) - r) < 0.8
    soma[anel] = 28                                                  # moldura em quase todo quadro
    edges = {"keys": np.array([[1, 3]]), "sums": soma[None].astype(np.uint16), "counts": np.array([50])}
    face = [0.06, 0.08, 0.12, 0.25]
    from clipo.webcam import face_key
    edges["keys"] = np.array([face_key(face)])
    faces = [{"t": i * 2, "boxes": [face] if i % 3 == 0 else []} for i in range(150)]
    cam = detect_webcam(faces, 16 / 9, edges)
    assert cam["metodo"] == "auto-moldura"
    assert cam["x"] == 0.0 and cam["y"] == 0.0
    assert abs(cam["w"] - 0.23) < 0.03 and abs(cam["h"] - 0.42) < 0.05


def test_corte_termina_antes_do_pedido_de_curtida():
    from clipo.scoring import _trim_engagement

    segs = [(45.0, 49.0), (50.0, 60.0), (61.0, 80.0), (81.0, 87.0), (87.5, 90.6)]
    hits = [{"cat": "engajamento", "t": 88.0, "texto": "curtidas"}]
    a, b = _trim_engagement(45.0, 90.6, 70, hits, segs, CFG)
    assert a == 45.0 and 87.0 <= b <= 87.25


def test_frase_nova_quando_segmento_comeca_com_maiuscula_e_virgula_segura_a_pausa():
    from clipo.scoring import _sentence_bounds

    tr = {"segmentos": [
        {"start": 78.1, "end": 80.2, "text": "Vou botar na tua mão, você vai ter que segurar",
         "words": [{"w": "Vou", "s": 78.1, "e": 79.6}, {"w": "segurar", "s": 79.6, "e": 80.2}]},
        {"start": 81.0, "end": 84.9, "text": "Se preparem, porque nesse vídeo rolou uma caçada",
         "words": [{"w": "Se", "s": 81.0, "e": 84.2}, {"w": "caçada", "s": 84.2, "e": 84.9}]},
        {"start": 273.9, "end": 276.6, "text": "manda aqui no chat aqui da live do Instagram,",
         "words": [{"w": "manda", "s": 273.9, "e": 276.0}, {"w": "Instagram,", "s": 276.0, "e": 276.6}]},
        {"start": 277.2, "end": 278.6, "text": "ou manda ele me ligar.",
         "words": [{"w": "ou", "s": 277.2, "e": 278.0}, {"w": "ligar.", "s": 278.0, "e": 278.6}]},
    ]}
    assert _sentence_bounds(tr) == [(78.1, 80.2), (81.0, 84.9), (273.9, 278.6)]


def test_rosto_raro_nao_vira_webcam():
    faces = [{"t": i * 2, "boxes": [[0.02, 0.15, 0.08, 0.15]] if i == 7 else []} for i in range(90)]
    assert detect_webcam(faces, 16 / 9)["tipo"] == "nao_detectada"



# ------------------------------------------------------------ motor v3 (Etapa 1)
def _ruido(n, em, dur=6, conteudo_audio=False):
    """Grito + muito movimento + flash em `em`, sem nada de conteúdo na fala."""
    aud, vis = _signals(n)
    for s in range(em, em + dur):
        aud["grito"][s] = 0.95; aud["energia"][s] = 0.95; aud["loud_rel"][s] = 14; aud["pitch_rel"][s] = 1.7
        vis["acao"][s] = 0.95; vis["explosao"][s] = 0.9; vis["corte_cena"][s] = 1.0
    return aud, vis


def test_gritaria_sem_conteudo_tem_nota_limitada():
    n = 120
    tr = _segs([(i, i + 4.0, _fala(i)) for i in range(0, 120, 5)])
    aud, vis = _ruido(n, 50)
    txt = analyze_text(tr, n)
    clips = select_clips(fuse(aud, vis, txt, n, CFG), aud, vis, txt, tr, n, CFG)
    assert all(c["pontuacao"] <= 50 for c in clips)
    # ou nem vira corte, ou vira com o aviso explícito
    assert not clips or any("Sem evidência de conteúdo" in m for c in clips for m in c["motivos"])


def test_troca_engracada_em_voz_normal_supera_gritaria_sem_conteudo():
    n = 200
    falas = [(i, i + 4.0, _fala(i)) for i in range(0, 200, 5) if not 110 <= i <= 135]
    falas += [(110, 113, "Por que seu personagem é diferente?"), (113.5, 116, "Como assim diferente?"),
              (116.5, 119, "Você é mais gordo que os outros?"), (119.5, 121, "kkkkkk morri de rir"),
              (122, 125, "Para com isso, tá maluco?"), (126, 129, "Não acredito nisso.")]
    tr = _segs(falas)
    aud, vis = _ruido(n, 40)                          # gritaria em 0:40
    for s in range(119, 123):                         # risada real (sem palavras) em 2:00
        aud["risada"][s] = 0.8
    txt = analyze_text(tr, n)
    clips = select_clips(fuse(aud, vis, txt, n, CFG), aud, vis, txt, tr, n, CFG)
    melhor = clips[0]
    assert melhor["inicio"] <= 119 <= melhor["fim"], "a troca engraçada deveria ser o 1º corte"
    grito = [c for c in clips if c["inicio"] <= 42 <= c["fim"]]
    assert not grito or grito[0]["pontuacao"] < melhor["pontuacao"]


def test_palavrao_e_meu_nao_contam_como_exaltacao():
    cats = [(h["cat"], h["texto"]) for h in find_hits(tokens(_segs([(1, 3, "caralho meu irmão, porra")])))]
    assert ("palavrao", "caralho") in cats and ("palavrao", "porra") in cats
    assert not any(c == "exaltacao" for c, _ in cats)


def test_edicao_frenetica_reduz_peso_de_cortes_de_cena():
    n = 100
    aud, vis = _signals(n)
    vis_calmo = {k: list(v) for k, v in vis.items()}
    vis_calmo["corte_cena"][50] = 1.0
    vis_editado = {k: list(v) for k, v in vis.items()}
    vis_editado["corte_cena"] = [1.0 if i % 2 == 0 else 0.0 for i in range(n)]
    tr = _segs([(i, i + 4.0, _fala(i)) for i in range(0, 100, 5)])
    txt = analyze_text(tr, n)
    f_calmo, f_ed = fuse(aud, vis_calmo, txt, n, CFG), fuse(aud, vis_editado, txt, n, CFG)
    assert f_calmo["fator_edicao"] == 1.0 and f_ed["fator_edicao"] <= 0.2
    assert f_ed["visual"][50] < f_calmo["visual"][50]


def test_corte_nao_termina_em_fragmento_de_novo_assunto():
    from clipo.scoring import _trim_fragmento_final, sentence_units

    tr = {"segmentos": [
        {"start": 140.0, "end": 168.54, "text": "Pode falar aí.",
         "words": [{"w": "Pode", "s": 140.0, "e": 167.88}, {"w": "aí.", "s": 168.18, "e": 168.54}]},
        {"start": 169.76, "end": 170.18, "text": "Seguinte", "words": [{"w": "Seguinte", "s": 169.76, "e": 170.18}]},
        {"start": 172.5, "end": 175.2, "text": "Se eu passar o nome", "words": [{"w": "Se", "s": 172.5, "e": 175.2}]},
    ]}
    fim = _trim_fragmento_final(131.8, 170.7, 143, sentence_units(tr), CFG)
    assert 168.54 <= fim <= 169.2


def test_fala_repetitiva_reduz_nota():
    from clipo.scoring import _repeticao

    rep = _repeticao(tokens(_segs([(0, 10, "mano cabeça mano cabeça mano cabeça mano cabeça")])), 0, 10)
    nada = _repeticao(tokens(_segs([(0, 10, "hoje o dia foi bom e a missão deu certo")])), 0, 10)
    assert rep > 0.5 and nada == 0.0


def test_download_respeita_qualidade_escolhida_e_padrao_1080():
    from clipo.ingest import _ydl_opts

    assert "height<=1080" in _ydl_opts("v")["format"]
    assert "height<=1440" in _ydl_opts("v", 1800, 1440)["format"]
