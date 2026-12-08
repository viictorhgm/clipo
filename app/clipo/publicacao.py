"""Publicação no YouTube Shorts — fila, metadados, agendamento e registro (YouTube Data API v3 + OAuth 2.0).

SEGURANÇA: nada aqui envia vídeo sozinho. O envio real exige (1) credenciais OAuth criadas pelo usuário no
Google Cloud, (2) autorização explícita da conta e (3) `--confirmar` na linha de comando. Sem senha do Google,
sem cookies de navegador, sem automação de cliques.

Fluxo de cada item da fila (estados):
  aprovado → enviado_privado (videos.insert, privacyStatus=private, id registrado)
           → conferido (videos.list: upload processado, não rejeitado)
           → agendado (videos.update: status.publishAt no horário da fila; o YouTube publica sozinho)
  erro: registrado com data e mensagem; o item NÃO é reenviado às cegas (se já tem youtube_id, só retoma).
  publicado_manual: vídeo que o usuário já postou — nunca é enviado de novo.

Duplicados: a chave é o SHA-256 do MP4 (mesmo arquivo com outro nome também é barrado) + youtube_id gravado
antes de qualquer passo seguinte. Gravação do registro é atômica (arquivo temporário + rename).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Protocol
from zoneinfo import ZoneInfo

from .config import ROOT

FUSO = ZoneInfo("America/Sao_Paulo")
HORARIOS = ("10:00", "12:30", "15:30", "19:00", "21:30")   # horário de Brasília
DIR_PUBLICACAO = ROOT / ".clipo" / "publicacao"
REGISTRO = DIR_PUBLICACAO / "registro.json"
ESCOPOS = ("https://www.googleapis.com/auth/youtube.upload",
           "https://www.googleapis.com/auth/youtube.force-ssl")   # insert + list/update (agendar depois de conferir)
CATEGORIA_JOGOS = "20"                                             # "Gaming" no YouTube

ESTADOS = ("aprovado", "enviado_privado", "conferido", "agendado", "publicado_manual", "erro")
MAX_TITULO, MAX_DESCRICAO, MAX_TAGS = 100, 5000, 500


# ------------------------------------------------------------------ metadados
def _limpa(txt: str) -> str:
    return re.sub(r"\s+", " ", txt.replace("<", "").replace(">", "")).strip()   # a API recusa < e >


def gerar_metadados(*, gancho: str, resumo: str, streamer: str, canal_original: str, jogo: str = "GTA 6",
                    extras: tuple[str, ...] = ()) -> dict:
    """Título/descrição/hashtags a partir do conteúdo REAL do corte (gancho = frase ou situação do vídeo).
    Sem IA generativa: o texto vem do que foi visto/transcrito; o usuário aprova antes de entrar na fila."""
    gancho, resumo = _limpa(gancho), _limpa(resumo)
    titulo = f"{gancho} | {streamer} no {jogo}"
    if len(titulo) > MAX_TITULO:
        titulo = gancho[:MAX_TITULO]
    base = ["#Shorts", "#" + re.sub(r"\W", "", jogo), "#" + re.sub(r"\W", "", streamer), "#CLIPØ"]
    hashtags = list(dict.fromkeys(base + ["#" + re.sub(r"\W", "", e) for e in extras if e.strip()]))
    descricao = (f"{resumo}\n\n"
                 f"🎮 Créditos: {streamer} — {canal_original}\n"
                 f"✂️ Corte: CLIPØ\n\n" + " ".join(hashtags))
    tags = [streamer, jogo, "GTA VI", "cortes", "shorts", "gameplay", *extras]
    while len(",".join(tags)) > MAX_TAGS:
        tags.pop()
    return validar_metadados({"titulo": titulo, "descricao": descricao[:MAX_DESCRICAO], "tags": tags,
                              "hashtags": hashtags, "categoria": CATEGORIA_JOGOS})


def validar_metadados(m: dict) -> dict:
    erros = []
    if not m.get("titulo") or len(m["titulo"]) > MAX_TITULO or re.search(r"[<>]", m["titulo"]):
        erros.append("título vazio, longo (>100) ou com < >")
    if len(m.get("descricao", "").encode()) > MAX_DESCRICAO or re.search(r"[<>]", m.get("descricao", "")):
        erros.append("descrição longa (>5000 bytes) ou com < >")
    if len(",".join(m.get("tags", []))) > MAX_TAGS:
        erros.append("tags acima de 500 caracteres")
    if erros:
        raise ValueError("; ".join(erros))
    return m


# ------------------------------------------------------------------ horários
def proximos_horarios(agora: datetime, ocupados: set[datetime], n: int, minimo_min: int = 60) -> list[datetime]:
    """Próximos `n` horários livres da grade de Brasília, pelo menos `minimo_min` depois de `agora`
    (o YouTube exige publishAt no futuro; a folga cobre o processamento do upload). Retorna em UTC."""
    agora = agora.astimezone(FUSO)
    limite = agora + timedelta(minutes=minimo_min)
    out, dia = [], agora.date()
    while len(out) < n:
        for h in HORARIOS:
            hh, mm = map(int, h.split(":"))
            t = datetime.combine(dia, time(hh, mm), FUSO)
            tu = t.astimezone(timezone.utc)
            if t >= limite and tu not in ocupados:
                out.append(tu)
                if len(out) == n:
                    break
        dia += timedelta(days=1)
    return out


# ------------------------------------------------------------------ registro / fila
def sha256_arquivo(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


class Duplicado(Exception):
    pass


@dataclass
class Registro:
    caminho: Path = REGISTRO

    def carregar(self) -> dict:
        if self.caminho.exists():
            return json.loads(self.caminho.read_text())
        return {"itens": {}, "eventos": []}

    def salvar(self, dados: dict) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.caminho.with_suffix(".tmp")
        tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1))
        os.replace(tmp, self.caminho)

    def _evento(self, dados: dict, chave: str, msg: str) -> None:
        dados["eventos"].append({"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                 "item": chave[:12], "msg": msg})

    def aprovar(self, mp4: Path, metadados: dict, *, publicado_manual: bool = False,
                youtube_id: str | None = None) -> str:
        mp4 = Path(mp4).resolve()
        if not mp4.exists():
            raise FileNotFoundError(mp4)
        validar_metadados(metadados)
        dados = self.carregar()
        chave = sha256_arquivo(mp4)
        if chave in dados["itens"]:
            raise Duplicado(f"{mp4.name} já está no registro ({dados['itens'][chave]['estado']}).")
        for it in dados["itens"].values():
            if it["titulo"].casefold() == metadados["titulo"].casefold():
                raise Duplicado(f"Título repetido: {metadados['titulo']!r} (já usado por {it['arquivo']}).")
        dados["itens"][chave] = {
            "arquivo": str(mp4), "titulo": metadados["titulo"], "descricao": metadados["descricao"],
            "tags": metadados["tags"], "categoria": metadados.get("categoria", CATEGORIA_JOGOS),
            "estado": "publicado_manual" if publicado_manual else "aprovado",
            "youtube_id": youtube_id, "publish_at": None, "erros": [],
            "aprovado_em": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        self._evento(dados, chave, "publicado manualmente (registrado)" if publicado_manual else "aprovado")
        self.salvar(dados)
        return chave

    def planejar(self, agora: datetime) -> list[tuple[str, datetime]]:
        """Reserva um horário da grade para cada item aprovado ainda sem horário (ordem de aprovação)."""
        dados = self.carregar()
        ocupados = {datetime.fromisoformat(i["publish_at"]) for i in dados["itens"].values() if i["publish_at"]}
        sem = [k for k, i in sorted(dados["itens"].items(), key=lambda kv: kv[1]["aprovado_em"])
               if i["estado"] in ("aprovado", "enviado_privado", "conferido") and not i["publish_at"]]
        slots = proximos_horarios(agora, ocupados, len(sem))
        for k, t in zip(sem, slots):
            dados["itens"][k]["publish_at"] = t.isoformat()
            self._evento(dados, k, f"horário reservado {t.astimezone(FUSO):%d/%m %H:%M} (Brasília)")
        self.salvar(dados)
        return list(zip(sem, slots))


# ------------------------------------------------------------------ cliente da API
class ClienteYouTube(Protocol):
    def enviar_privado(self, mp4: Path, item: dict) -> str: ...
    def status(self, video_id: str) -> dict: ...
    def agendar(self, video_id: str, publish_at_iso: str) -> None: ...


def processar(reg: Registro, cliente: ClienteYouTube, agora: datetime, *, confirmar: bool = False,
              limite: int = 5) -> list[str]:
    """Avança a fila: envia como PRIVADO, confere e agenda. Sem `confirmar=True`, só descreve o que faria."""
    dados = reg.carregar()
    acoes = []
    fila = sorted(((k, i) for k, i in dados["itens"].items() if i["estado"] in ("aprovado", "enviado_privado", "conferido")),
                  key=lambda kv: kv[1]["publish_at"] or "9999")[:limite]
    for chave, it in fila:
        nome = Path(it["arquivo"]).name
        if not it["publish_at"]:
            acoes.append(f"{nome}: sem horário — rode planejar antes")
            continue
        if datetime.fromisoformat(it["publish_at"]) <= agora + timedelta(minutes=15):
            acoes.append(f"{nome}: horário {it['publish_at']} muito próximo/passado — replaneje")
            continue
        if not confirmar:
            acoes.append(f"[simulação] {nome}: {it['estado']} → enviar privado/conferir/agendar para {it['publish_at']}")
            continue
        try:
            if it["estado"] == "aprovado":
                if it.get("youtube_id"):                       # nunca reenviar algo que já tem id
                    raise RuntimeError("item aprovado com youtube_id — inconsistente, conferir manualmente")
                mp4 = Path(it["arquivo"])
                if sha256_arquivo(mp4) != chave:
                    raise RuntimeError("o arquivo mudou desde a aprovação")
                it["youtube_id"] = cliente.enviar_privado(mp4, it)
                it["estado"] = "enviado_privado"
                reg._evento(dados, chave, f"enviado como privado: {it['youtube_id']}")
                reg.salvar(dados)                              # grava o id ANTES de qualquer passo seguinte
            if it["estado"] == "enviado_privado":
                st = cliente.status(it["youtube_id"])
                if st.get("uploadStatus") in ("rejected", "failed", "deleted"):
                    raise RuntimeError(f"upload {st.get('uploadStatus')}: {st.get('motivo', '')}")
                if st.get("uploadStatus") not in ("processed", "uploaded"):
                    acoes.append(f"{nome}: ainda processando ({st.get('uploadStatus')})")
                    continue
                it["estado"] = "conferido"
                reg._evento(dados, chave, f"conferido: {st.get('uploadStatus')}, privacidade {st.get('privacyStatus')}")
            if it["estado"] == "conferido":
                cliente.agendar(it["youtube_id"], it["publish_at"])
                it["estado"] = "agendado"
                reg._evento(dados, chave, f"agendado para {it['publish_at']}")
            acoes.append(f"{nome}: {it['estado']} ({it['youtube_id']})")
        except Exception as e:                                 # registra e segue; não tenta de novo às cegas
            it["erros"].append({"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "msg": str(e)})
            if it["estado"] == "aprovado" and not it.get("youtube_id"):
                it["estado"] = "erro"
            reg._evento(dados, chave, f"ERRO: {e}")
            acoes.append(f"{nome}: ERRO {e}")
        finally:
            reg.salvar(dados)
    return acoes


class ClienteGoogle:
    """Cliente real (google-api-python-client + google-auth-oauthlib). Só é criado quando o usuário autorizar.
    Credenciais: `.clipo/publicacao/client_secret.json` (baixado do Google Cloud); token salvo em
    `.clipo/publicacao/token.json` (permissão 600). O login acontece no navegador do usuário (OAuth)."""

    def __init__(self, pasta: Path = DIR_PUBLICACAO, autorizar_se_preciso: bool = False):
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from google_auth_oauthlib.flow import InstalledAppFlow
            from googleapiclient.discovery import build
        except ImportError as e:
            raise RuntimeError("Bibliotecas do Google não instaladas (google-api-python-client, "
                               "google-auth-oauthlib). Instale só depois da sua autorização.") from e
        token, segredo = pasta / "token.json", pasta / "client_secret.json"
        cred = Credentials.from_authorized_user_file(str(token), ESCOPOS) if token.exists() else None
        if cred and cred.expired and cred.refresh_token:
            cred.refresh(Request())
        if not cred or not cred.valid:
            if not autorizar_se_preciso:
                raise RuntimeError("Conta não autorizada. Rode `clipo publicar conectar` (abre o navegador).")
            if not segredo.exists():
                raise RuntimeError(f"Falta {segredo} (OAuth client ID do tipo 'App para computador').")
            cred = InstalledAppFlow.from_client_secrets_file(str(segredo), ESCOPOS).run_local_server(port=0)
        token.write_text(cred.to_json())
        os.chmod(token, 0o600)
        self.yt = build("youtube", "v3", credentials=cred)

    def enviar_privado(self, mp4: Path, item: dict) -> str:
        from googleapiclient.http import MediaFileUpload

        corpo = {"snippet": {"title": item["titulo"], "description": item["descricao"], "tags": item["tags"],
                             "categoryId": item.get("categoria", CATEGORIA_JOGOS), "defaultLanguage": "pt-BR"},
                 "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}
        req = self.yt.videos().insert(part="snippet,status", body=corpo,
                                      media_body=MediaFileUpload(str(mp4), chunksize=8 << 20, resumable=True))
        resp = None
        while resp is None:
            _, resp = req.next_chunk()
        return resp["id"]

    def status(self, video_id: str) -> dict:
        r = self.yt.videos().list(part="status,processingDetails", id=video_id).execute()
        if not r.get("items"):
            return {"uploadStatus": "deleted"}
        s = r["items"][0]["status"]
        return {"uploadStatus": s.get("uploadStatus"), "privacyStatus": s.get("privacyStatus"),
                "motivo": s.get("rejectionReason") or s.get("failureReason")}

    def agendar(self, video_id: str, publish_at_iso: str) -> None:
        atual = self.yt.videos().list(part="status", id=video_id).execute()["items"][0]["status"]
        quando = datetime.fromisoformat(publish_at_iso).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        atual.update({"privacyStatus": "private", "publishAt": quando})
        self.yt.videos().update(part="status", body={"id": video_id, "status": atual}).execute()
