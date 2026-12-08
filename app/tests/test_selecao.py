"""Seleção em etapas (experimental): jogo pelo título, recorte vertical, medidas e alertas objetivos."""
from clipo import selecao as S


def test_identificar_jogo():
    assert S.identificar_jogo("FIQUE RICO COM O GTA 6 (SEM IRONIA) - TONYBOY") == "gta6"
    assert S.identificar_jogo("BAGUNÇA EM LOS SANTOS - GTA 5 início de gameplay") == "gta5"
    assert S.identificar_jogo("GTA memes to watch before GTA 6 — best GTA V fails") == "incerto"
    assert S.identificar_jogo("Irritei o streamer ao vivo no GTA RP") == "gta_rp"
    assert S.identificar_jogo("Minecraft hardcore") == "incerto"


def test_recorte_vertical_do_tony_corta_a_borda_direita():
    x0, x1 = S.recorte_vertical(2560, 1440, [0.7797, 0.4194, 0.2129, 0.216])
    assert 0.24 < x0 < 0.26 and 0.74 < x1 < 0.76      # celular em x≈0.70–0.78 fica parcialmente fora (caso F)


def test_alertas_cutscene_meta_e_jogo():
    seg = [{"start": 0, "end": 20, "text": "Jason, you lied to me", "fonte": "personagem_provavel"},
           {"start": 21, "end": 23, "text": "salve chat, valeu pelo pix", "fonte": "streamer_provavel"},
           {"start": 24, "end": 26, "text": "obrigado pelo pix, se inscreve", "fonte": "streamer_provavel"}]
    m = S.medidas(seg, 0, 30)
    al = S.alertas(m, jogo="gta5")
    assert any("JOGO domina" in a for a in al) and any("chat" in a for a in al) and any("gta5" in a for a in al)
    calmo = [{"start": 0, "end": 25, "text": "idade é só um número, meu bem. concordo. deu match",
              "fonte": "streamer_provavel"}]
    assert S.alertas(S.medidas(calmo, 0, 30), jogo="gta6") == []      # conversa calma não é penalizada
