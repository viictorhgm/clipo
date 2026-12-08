"""Fila de publicação no YouTube — tudo simulado, sem rede e sem bibliotecas do Google."""
from datetime import datetime, timezone

import pytest

from clipo import publicacao as pub

BRT = pub.FUSO


def _meta(gancho="Tô perdendo muita aura", **kw):
    return pub.gerar_metadados(gancho=gancho, resumo="Tony não pode responder a provocação.", streamer="Tony",
                               canal_original="youtube.com/@tonyboyoficial", **kw)


def _mp4(tmp_path, nome, conteudo):
    p = tmp_path / nome
    p.write_bytes(conteudo)
    return p


class Falso:
    """Cliente simulado do YouTube: registra chamadas e permite simular falhas."""

    def __init__(self, status="processed", falhar_envio=False):
        self.enviados, self.agendados, self.st, self.falhar = [], [], status, falhar_envio

    def enviar_privado(self, mp4, item):
        if self.falhar:
            raise RuntimeError("quotaExceeded")
        self.enviados.append(mp4.name)
        return f"vid{len(self.enviados)}"

    def status(self, vid):
        return {"uploadStatus": self.st, "privacyStatus": "private"}

    def agendar(self, vid, quando):
        self.agendados.append((vid, quando))


# ------------------------------------------------------------ metadados
def test_metadados_tem_creditos_hashtags_e_limites():
    m = _meta(extras=("Humor",))
    assert m["titulo"] == "Tô perdendo muita aura | Tony no GTA 6"
    assert "Créditos: Tony" in m["descricao"] and "#Shorts" in m["descricao"] and "#Humor" in m["descricao"]
    assert m["categoria"] == "20"
    longo = _meta(gancho="x" * 150)
    assert len(longo["titulo"]) <= 100
    assert "<" not in _meta(gancho="a <b> c")["titulo"]


def test_metadados_invalidos_sao_recusados():
    with pytest.raises(ValueError):
        pub.validar_metadados({"titulo": "", "descricao": "", "tags": []})


# ------------------------------------------------------------ horários
def test_grade_de_horarios_em_brasilia_com_folga_e_sem_repetir():
    agora = datetime(2026, 11, 18, 11, 50, tzinfo=BRT)               # 11:50 → 12:30 tem só 40 min de folga
    hs = [h.astimezone(BRT).strftime("%d %H:%M") for h in pub.proximos_horarios(agora, set(), 6)]
    assert hs == ["18 15:30", "18 19:00", "18 21:30", "19 10:00", "19 12:30", "19 15:30"]
    ocupado = {datetime(2026, 11, 18, 15, 30, tzinfo=BRT).astimezone(timezone.utc)}
    assert pub.proximos_horarios(agora, ocupado, 1)[0].astimezone(BRT).hour == 19


# ------------------------------------------------------------ fila e duplicados
def test_duplicado_por_conteudo_titulo_ou_ja_publicado(tmp_path):
    reg = pub.Registro(tmp_path / "reg.json")
    a = _mp4(tmp_path, "a.mp4", b"video A")
    reg.aprovar(a, _meta())
    with pytest.raises(pub.Duplicado):                               # mesmo arquivo
        reg.aprovar(a, _meta("Outro título"))
    with pytest.raises(pub.Duplicado):                               # mesmo conteúdo com outro nome
        reg.aprovar(_mp4(tmp_path, "copia.mp4", b"video A"), _meta("Outro título"))
    with pytest.raises(pub.Duplicado):                               # título repetido
        reg.aprovar(_mp4(tmp_path, "b.mp4", b"video B"), _meta())
    reg.aprovar(_mp4(tmp_path, "pub.mp4", b"ja postado"), _meta("Primeiro assalto"), publicado_manual=True)
    agora = datetime(2026, 11, 18, 8, 0, tzinfo=BRT)
    reg.planejar(agora)
    f = Falso()
    pub.processar(reg, f, agora, confirmar=True)
    assert f.enviados == ["a.mp4"]                                   # o já publicado nunca é enviado


def test_sem_confirmar_so_simula(tmp_path):
    reg = pub.Registro(tmp_path / "reg.json")
    reg.aprovar(_mp4(tmp_path, "a.mp4", b"A"), _meta())
    agora = datetime(2026, 11, 18, 8, 0, tzinfo=BRT)
    reg.planejar(agora)
    f = Falso()
    acoes = pub.processar(reg, f, agora)
    assert f.enviados == [] and acoes[0].startswith("[simulação]")
    assert reg.carregar()["itens"].popitem()[1]["estado"] == "aprovado"


def test_fluxo_completo_privado_conferido_agendado_e_nao_reenvia(tmp_path):
    reg = pub.Registro(tmp_path / "reg.json")
    for i in range(3):
        reg.aprovar(_mp4(tmp_path, f"v{i}.mp4", f"conteudo {i}".encode()), _meta(f"Corte {i}"))
    agora = datetime(2026, 11, 18, 8, 0, tzinfo=BRT)
    plano = reg.planejar(agora)
    assert [t.astimezone(BRT).strftime("%H:%M") for _, t in plano] == ["10:00", "12:30", "15:30"]
    f = Falso()
    pub.processar(reg, f, agora, confirmar=True)
    itens = reg.carregar()["itens"].values()
    assert all(i["estado"] == "agendado" and i["youtube_id"] for i in itens)
    assert len(f.agendados) == 3
    pub.processar(reg, f, agora, confirmar=True)                     # rodar de novo não reenvia nada
    assert len(f.enviados) == 3 and len(f.agendados) == 3


def test_processando_espera_e_erro_fica_registrado(tmp_path):
    reg = pub.Registro(tmp_path / "reg.json")
    reg.aprovar(_mp4(tmp_path, "a.mp4", b"A"), _meta())
    agora = datetime(2026, 11, 18, 8, 0, tzinfo=BRT)
    reg.planejar(agora)
    lento = Falso(status="uploaded_processing")
    lento.st = "processing"
    pub.processar(reg, lento, agora, confirmar=True)
    it = next(iter(reg.carregar()["itens"].values()))
    assert it["estado"] == "enviado_privado" and it["youtube_id"] == "vid1"   # id guardado, não agendou ainda
    pub.processar(reg, Falso(), agora, confirmar=True)                         # retoma SEM reenviar
    it = next(iter(reg.carregar()["itens"].values()))
    assert it["estado"] == "agendado" and it["youtube_id"] == "vid1"

    reg2 = pub.Registro(tmp_path / "reg2.json")
    reg2.aprovar(_mp4(tmp_path, "b.mp4", b"B"), _meta("B"))
    reg2.planejar(agora)
    acoes = pub.processar(reg2, Falso(falhar_envio=True), agora, confirmar=True)
    it = next(iter(reg2.carregar()["itens"].values()))
    assert it["estado"] == "erro" and "quotaExceeded" in it["erros"][0]["msg"] and "ERRO" in acoes[0]


def test_arquivo_alterado_depois_da_aprovacao_nao_sobe(tmp_path):
    reg = pub.Registro(tmp_path / "reg.json")
    a = _mp4(tmp_path, "a.mp4", b"original")
    reg.aprovar(a, _meta())
    agora = datetime(2026, 11, 18, 8, 0, tzinfo=BRT)
    reg.planejar(agora)
    a.write_bytes(b"editado depois")
    f = Falso()
    pub.processar(reg, f, agora, confirmar=True)
    assert f.enviados == [] and next(iter(reg.carregar()["itens"].values()))["estado"] == "erro"
