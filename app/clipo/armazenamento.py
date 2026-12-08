"""Gerenciador de armazenamento — MODO DIAGNÓSTICO (não apaga nada; não existe função de exclusão aqui).

Classifica cada arquivo do projeto e estima o que PODERIA ser liberado no futuro, com aprovação do usuário:
  • protegido      — nunca sugerido: lives/clipes originais, finalizados, identidade, código, documentação,
                      memória editorial, análises (analise.json/cortes.json/transcrições);
  • regenerável    — cache refeito automaticamente (custo de tempo informado): áudios WAV, varreduras .npz;
  • intermediário  — sobras de render (partes, .ass, layout, listas de concat, partes de download);
  • duplicado      — mesmo conteúdo (tamanho + SHA-256) em mais de um lugar (mantém o mais antigo);
  • laboratório    — demos e testes (03_Para_Editar/laboratorio*, v5-piloto, descartados).
Alertas: espaço livre < 20 GB (atenção) e < 10 GB (crítico). Cada execução é registrada no histórico.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .config import ROOT

HISTORICO = ROOT / "memoria" / "armazenamento_historico.json"
ALERTA_GB, CRITICO_GB = 20.0, 10.0
IGNORAR = {".venv", ".git", "__pycache__", ".pytest_cache", "node_modules"}
PROTEGIDOS_DIRS = ("01_Lives", "04_Finalizados", "05_Identidade", "app", "memoria")
PROTEGIDOS_NOMES = ("analise.json", "cortes.json", "transcricao.json", "transcricao.srt", "gabarito.json",
                    "decisoes.json", "registro.json", "client_secret.json", "token.json")


def classificar(rel: Path) -> tuple[str, str]:
    """(categoria, motivo) de um arquivo pelo caminho relativo ao projeto."""
    s, nome, partes = rel.as_posix(), rel.name, rel.parts
    if nome.endswith((".parte-video", ".parte-audio")):
        return "intermediário", "parte de download incompleta/abandonada"
    if partes[0] in PROTEGIDOS_DIRS or nome in PROTEGIDOS_NOMES or nome.endswith((".md", ".py", ".toml")):
        return "protegido", "original, finalizado, identidade, código, documentação ou memória"
    if s.startswith(".clipo/cache/"):
        if nome.endswith(".wav"):
            return "regenerável", "áudio 16 kHz extraído do vídeo (refeito em segundos)"
        if nome.endswith(".npz"):
            return "regenerável", "varredura de imagem (refeita em minutos por vídeo)"
        if nome.endswith(".json"):
            return "protegido", "cache de transcrição/fontes (refazer custa minutos de Whisper)"
        return "regenerável", "cache"
    if s.startswith(".clipo/ytdlp-nightly/"):
        return "laboratório", "ambiente isolado do teste da versão nightly do yt-dlp"
    if partes[0] == "03_Para_Editar":
        if "laboratorio" in s or "v5-piloto" in s or "descartado" in s:
            return "laboratório", "demo/teste/descartado"
        if ".parte" in nome or nome.endswith((".ass", ".layout.json", ".concat.txt")):
            return "intermediário", "sobra de render (o MP4 final já existe)"
        return "intermediário", "cópia de trabalho de um render (o final está em 04_Finalizados)"
    if partes[0] == "02_Cortes_IA":
        if "avaliacao" in partes:
            return "regenerável", "prévia de avaliação (refeita a partir do vídeo)"
        return "protegido", "resultado de análise"
    return "outro", "não classificado — revisar"


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def varrer(raiz: Path = ROOT, top: int = 15) -> dict:
    arquivos = []
    for dirpath, dirnames, filenames in os.walk(raiz):
        dirnames[:] = [d for d in dirnames if d not in IGNORAR]
        for f in filenames:
            p = Path(dirpath) / f
            try:
                st = p.stat()
            except OSError:
                continue
            rel = p.relative_to(raiz)
            cat, mot = classificar(rel)
            arquivos.append({"caminho": rel.as_posix(), "bytes": st.st_size, "mtime": st.st_mtime, "categoria": cat, "motivo": mot})
    # duplicados: mesmo tamanho (>1 MB) → confirma por SHA-256
    por_tam = defaultdict(list)
    for a in arquivos:
        if a["bytes"] > 1_000_000:
            por_tam[a["bytes"]].append(a)
    duplicados = []
    for grupo in (g for g in por_tam.values() if len(g) > 1):
        por_sha = defaultdict(list)
        for a in grupo:
            por_sha[_sha(raiz / a["caminho"])].append(a)
        for iguais in (g for g in por_sha.values() if len(g) > 1):
            iguais.sort(key=lambda a: (a["categoria"] != "protegido", a["mtime"]))   # mantém a cópia protegida
            manter, extras = iguais[0], iguais[1:]
            duplicados.append({"manter": manter["caminho"], "copias": [a["caminho"] for a in extras],
                               "bytes_recuperaveis": sum(a["bytes"] for a in extras if a["categoria"] != "protegido"),
                               "obs": "cópias em pastas protegidas não entram na estimativa"})
    tot = defaultdict(int)
    for a in arquivos:
        tot[a["categoria"]] += a["bytes"]
    du = shutil.disk_usage(raiz)
    livre_gb = du.free / 1e9
    alerta = "CRÍTICO" if livre_gb < CRITICO_GB else "ATENÇÃO" if livre_gb < ALERTA_GB else "ok"
    pastas = defaultdict(int)
    for a in arquivos:
        pastas[Path(a["caminho"]).parts[0]] += a["bytes"]
    recuperavel = tot["regenerável"] + tot["intermediário"] + tot["laboratório"] + sum(d["bytes_recuperaveis"] for d in duplicados)
    rel = {"quando": datetime.now(timezone.utc).isoformat(timespec="seconds"), "modo": "diagnóstico (nada apagado)",
           "disco": {"livre_gb": round(livre_gb, 1), "total_gb": round(du.total / 1e9, 1), "alerta": alerta},
           "por_categoria_gb": {k: round(v / 1e9, 2) for k, v in sorted(tot.items(), key=lambda kv: -kv[1])},
           "por_pasta_gb": {k: round(v / 1e9, 2) for k, v in sorted(pastas.items(), key=lambda kv: -kv[1])},
           "maiores": [{k: a[k] for k in ("caminho", "categoria")} | {"gb": round(a["bytes"] / 1e9, 2)}
                       for a in sorted(arquivos, key=lambda a: -a["bytes"])[:top]],
           "duplicados": duplicados,
           "estimativa_recuperavel_gb": round(recuperavel / 1e9, 2),
           "itens_recuperaveis": [{k: a[k] for k in ("caminho", "categoria", "motivo")} | {"mb": round(a["bytes"] / 1e6, 1)}
                                  for a in sorted(arquivos, key=lambda a: -a["bytes"])
                                  if a["categoria"] in ("regenerável", "intermediário", "laboratório")]}
    return rel


def registrar(rel: dict, historico: Path = HISTORICO) -> None:
    historico.parent.mkdir(parents=True, exist_ok=True)
    h = json.loads(historico.read_text()) if historico.exists() else []
    h.append({k: rel[k] for k in ("quando", "modo", "disco", "estimativa_recuperavel_gb")})
    historico.write_text(json.dumps(h, ensure_ascii=False, indent=1))
