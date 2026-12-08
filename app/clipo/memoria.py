"""Memória editorial do CLIPØ — o que o usuário considera bom, ligado a cada vídeo e às fontes de origem.

Sem treino de modelo (poucos exemplos): serve para testes, comparação de ranking e análise editorial.
Métricas de desempenho (views, retenção…) ficam VAZIAS até o usuário informar valores reais — nunca estimadas.
Cada medição é datada e guardada em série (`medicoes[plataforma]`); `metricas[plataforma]` = a mais recente.
Caso de sucesso (`marcar_caso`) é um RÓTULO editorial observado — não é treino nem mexe em pesos de motor.
Arquivo: `memoria/memoria_editorial.json` (gravação atômica; nada é apagado — o histórico só cresce).
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .config import ROOT

ARQUIVO = ROOT / "memoria" / "memoria_editorial.json"
AVALIACOES = ("excelente", "bom", "mediano", "ruim")
PROBLEMAS = ("timing", "contexto", "visual", "edicao", "conteudo", "audio",
             # motivos de rejeição editorial (2026-11-19)
             "sem_graca", "jogo_errado", "so_gritaria", "imagem_fraca", "texto_fora_do_recorte", "cutscene")
JOGOS = ("gta6", "gta5", "gta_rp", "outro", "incerto")
STATUS = ("candidato", "em_revisao", "aprovado", "salvo_para_postagem", "rejeitado", "publicado", "reserva")
CAMPOS_ANOTAVEIS = ("jogo", "apelido", "status", "titulo_publicado", "trecho_fonte")
PADRAO_STATUS = ("hipotese", "apoiado", "refutado", "inconclusivo")
METRICAS = ("visualizacoes", "retencao_media_pct", "compartilhamentos", "curtidas", "comentarios")
PLATAFORMAS = ("youtube_shorts", "instagram_reels", "tiktok")


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class Memoria:
    def __init__(self, arquivo: Path = ARQUIVO):
        self.arquivo = Path(arquivo)

    def carregar(self) -> dict:
        return json.loads(self.arquivo.read_text()) if self.arquivo.exists() else {"videos": {}, "historico": []}

    def _salvar(self, dados: dict) -> None:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.arquivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1))
        os.replace(tmp, self.arquivo)

    def registrar(self, mp4: Path, *, criador: str, fontes: list[dict], descricao: str = "",
                  decisao: str = "editorial manual") -> str:
        """Cadastra um vídeo (idempotente pela chave = SHA-256 do MP4)."""
        mp4 = Path(mp4)
        chave = _sha(mp4)
        d = self.carregar()
        if chave not in d["videos"]:
            d["videos"][chave] = {"arquivo": str(mp4), "criador": criador, "fontes": fontes, "descricao": descricao,
                                  "decisao_de_selecao": decisao, "avaliacao": None, "problemas": [], "notas": "",
                                  "metricas": {p: None for p in PLATAFORMAS}, "cadastrado_em": _agora()}
            d["historico"].append({"quando": _agora(), "video": mp4.name, "acao": "cadastro"})
            self._salvar(d)
        return chave

    def avaliar(self, chave: str, avaliacao: str, problemas: list[str] = (), notas: str = "", fonte: str = "usuário") -> None:
        if avaliacao not in AVALIACOES:
            raise ValueError(f"avaliação deve ser uma de {AVALIACOES}")
        ruins = [p for p in problemas if p not in PROBLEMAS]
        if ruins:
            raise ValueError(f"problemas desconhecidos: {ruins} (use {PROBLEMAS})")
        d = self.carregar()
        v = d["videos"][chave]
        v.update(avaliacao=avaliacao, problemas=list(problemas), notas=notas)
        d["historico"].append({"quando": _agora(), "video": Path(v["arquivo"]).name, "acao": f"avaliação: {avaliacao}",
                               "problemas": list(problemas), "fonte": fonte})
        self._salvar(d)

    def metricas(self, chave: str, plataforma: str, data_postagem: str | None = None, *,
                 data_medicao: str | None = None, fonte: str = "usuário", **valores) -> None:
        """Registra métricas REAIS informadas pelo usuário. Só aceita números; nada é estimado.

        Cada chamada é uma MEDIÇÃO datada (`data_medicao`, padrão = hoje) guardada em
        `medicoes[plataforma]` (série temporal — nunca sobrescrita). `metricas[plataforma]` guarda a mais recente.
        Métricas não informadas ficam ausentes (= desconhecidas), nunca zero."""
        if plataforma not in PLATAFORMAS:
            raise ValueError(f"plataforma deve ser uma de {PLATAFORMAS}")
        extras = set(valores) - set(METRICAS)
        if extras:
            raise ValueError(f"métricas desconhecidas: {sorted(extras)}")
        if not valores:
            raise ValueError("informe ao menos uma métrica")
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0 for x in valores.values()):
            raise ValueError("métricas precisam ser números ≥ 0 (valores reais)")
        if "retencao_media_pct" in valores and valores["retencao_media_pct"] > 100:
            raise ValueError("retencao_media_pct é porcentagem (0–100)")
        d = self.carregar()
        v = d["videos"][chave]
        anterior = v["metricas"].get(plataforma) or {}
        med = {"data_medicao": data_medicao or datetime.now().date().isoformat(),
               "data_postagem": data_postagem or anterior.get("data_postagem"),
               **valores, "fonte": fonte, "registrado_em": _agora()}
        v.setdefault("medicoes", {}).setdefault(plataforma, []).append(med)
        v["metricas"][plataforma] = med
        d["historico"].append({"quando": _agora(), "video": Path(v["arquivo"]).name, "acao": f"métricas {plataforma}",
                               "data_medicao": med["data_medicao"]})
        self._salvar(d)

    def desempenho(self, chave: str) -> dict:
        """Última medição de cada plataforma + soma. Plataforma sem dado fica fora da soma (e é listada)."""
        v = self.carregar()["videos"][chave]
        por = {p: m for p, m in v["metricas"].items() if m}
        total = {k: sum(m[k] for m in por.values() if k in m) for k in ("visualizacoes", "curtidas", "comentarios",
                                                                         "compartilhamentos")
                 if any(k in m for m in por.values())}
        views = total.get("visualizacoes") or 0
        fatia = {p: round(100 * m["visualizacoes"] / views, 1) for p, m in por.items()
                 if views and "visualizacoes" in m}
        return {"por_plataforma": por, "total": total, "fatia_visualizacoes_pct": fatia,
                "sem_dados": [p for p in PLATAFORMAS if p not in por]}

    def marcar_caso(self, chave: str, rotulo: str = "principal", *, apelido: str = "", motivo: str = "",
                    ressalva: str = "") -> None:
        """Marca um vídeo como caso de sucesso OBSERVADO (decisão do usuário). Só 1 'principal' por vez: o anterior
        vira 'anterior' (nada é apagado; tudo fica no histórico). Não altera pesos de motor nenhum."""
        d = self.carregar()
        v = d["videos"][chave]
        if rotulo == "principal":
            antigo = d.get("caso_principal")
            if antigo and antigo != chave and antigo in d["videos"]:
                d["videos"][antigo].setdefault("caso_de_sucesso", {})["rotulo"] = "anterior"
            d["caso_principal"] = chave
        v["caso_de_sucesso"] = {"rotulo": rotulo, "apelido": apelido, "motivo": motivo, "ressalva": ressalva,
                                "marcado_em": _agora()}
        if apelido:
            v["apelido"] = apelido
        d["historico"].append({"quando": _agora(), "video": Path(v["arquivo"]).name,
                               "acao": f"caso de sucesso: {rotulo}"})
        self._salvar(d)

    def chave_por_arquivo(self, trecho: str) -> str:
        achados = [k for k, v in self.carregar()["videos"].items() if trecho in v["arquivo"]]
        if len(achados) != 1:
            raise KeyError(f"'{trecho}' casa com {len(achados)} vídeos")
        return achados[0]

    # ------------------------------------------------------------------ campos extras e camadas separadas
    def anotar(self, chave: str, **campos) -> None:
        """Campos descritivos (jogo, status, apelido, título publicado, trecho da fonte)."""
        ruins = set(campos) - set(CAMPOS_ANOTAVEIS)
        if ruins:
            raise ValueError(f"campos desconhecidos: {sorted(ruins)}")
        if "jogo" in campos and campos["jogo"] not in JOGOS:
            raise ValueError(f"jogo deve ser um de {JOGOS}")
        if "status" in campos and campos["status"] not in STATUS:
            raise ValueError(f"status deve ser um de {STATUS}")
        d = self.carregar()
        v = d["videos"][chave]
        v.update(campos)
        d["historico"].append({"quando": _agora(), "video": Path(v["arquivo"]).name, "acao": "anotação",
                               "campos": sorted(campos)})
        self._salvar(d)

    def selecao(self, chave: str, motor: str, versao: str, *, nota: float | None = None, rank: int | None = None,
                n: int | None = None, notas: str = "") -> None:
        """Camada MOTOR: quem selecionou e com que nota/posição. Não se mistura com avaliação humana nem métricas."""
        d = self.carregar()
        v = d["videos"][chave]
        v.setdefault("selecao_motor", []).append({"motor": motor, "versao": versao, "nota": nota, "rank": rank,
                                                  "n": n, "notas": notas, "registrado_em": _agora()})
        d["historico"].append({"quando": _agora(), "video": Path(v["arquivo"]).name, "acao": f"seleção: {motor}"})
        self._salvar(d)

    def camadas(self, chave: str) -> dict:
        """As três coisas que NÃO são equivalentes, separadas: humano × motor × plataformas."""
        v = self.carregar()["videos"][chave]
        return {"humano": {"avaliacao": v.get("avaliacao"), "problemas": v.get("problemas", []), "notas": v.get("notas")},
                "motor": v.get("selecao_motor", []),
                "desempenho": self.desempenho(chave)}

    def referencia(self, url: str, *, plataforma: str, criador: str, titulo: str, data_coleta: str,
                   metricas: dict | None = None, observacoes: str = "", fonte_dados: str = "") -> None:
        """Referência EXTERNA (vídeo de terceiros só ESTUDADO — nunca baixado/reutilizado). Idempotente pela URL;
        uma nova coleta vira nova entrada na série `coletas`."""
        d = self.carregar()
        refs = d.setdefault("referencias", {})
        r = refs.setdefault(url, {"plataforma": plataforma, "criador": criador, "titulo": titulo, "coletas": []})
        r.update(observacoes=observacoes or r.get("observacoes", ""), fonte_dados=fonte_dados or r.get("fonte_dados", ""))
        r["coletas"].append({"data_coleta": data_coleta, **(metricas or {})})
        self._salvar(d)

    def padrao(self, ident: str, descricao: str, *, status: str = "hipotese", evidencias: list[str] = (),
               contra: list[str] = ()) -> None:
        """Padrão editorial observado. Começa como HIPÓTESE; só muda com evidência registrada (a favor e contra)."""
        if status not in PADRAO_STATUS:
            raise ValueError(f"status deve ser um de {PADRAO_STATUS}")
        d = self.carregar()
        p = d.setdefault("padroes", {}).setdefault(ident, {"descricao": descricao, "evidencias": [], "contra": [],
                                                           "historico_status": []})
        p["descricao"] = descricao
        p["evidencias"] += [e for e in evidencias if e not in p["evidencias"]]
        p["contra"] += [e for e in contra if e not in p["contra"]]
        if not p["historico_status"] or p["historico_status"][-1]["status"] != status:
            p["historico_status"].append({"status": status, "quando": _agora()})
        p["status"] = status
        self._salvar(d)

    def exemplos(self, *avaliacoes: str) -> list[dict]:
        return [v for v in self.carregar()["videos"].values() if v["avaliacao"] in avaliacoes]
