"""Pontuação editorial dos momentos (critério do usuário, 2026-11-20). NÃO é previsão de viralização.

Cada critério recebe uma nota de 0 a 10, dada por quem ASSISTIU o momento (imagem + áudio), não pela transcrição:
  gancho      (25%) o que prende nos 2 primeiros segundos
  interesse   (25%) o acontecimento em si
  humor       (20%) humor, surpresa ou curiosidade
  clareza     (15%) dá para entender sem ter visto a live
  desfecho    (15%) reação do streamer e fechamento
Faixas: < 7 rejeitar · 7–8,4 revisão manual · ≥ 8,5 prioritário (ainda precisa de revisão visual).
Regras: gritaria/tiro/explosão/movimento não somam nada sozinhos; não subir nota para completar quantidade.
"""
from __future__ import annotations

PESOS = {"gancho": 0.25, "interesse": 0.25, "humor": 0.20, "clareza": 0.15, "desfecho": 0.15}


def nota(n: dict) -> float:
    falta = set(PESOS) - set(n)
    if falta:
        raise ValueError(f"faltam critérios: {sorted(falta)}")
    for k in PESOS:
        if not 0 <= n[k] <= 10:
            raise ValueError(f"{k} fora de 0–10: {n[k]}")
    return round(sum(n[k] * p for k, p in PESOS.items()), 2)


def faixa(v: float) -> str:
    return "prioritário" if v >= 8.5 else "revisão manual" if v >= 7.0 else "rejeitar"


def classificar(candidatos: list[dict]) -> list[dict]:
    """candidatos: [{"id", "notas": {...}, ...}] → mesma lista com "nota" e "faixa", da maior para a menor."""
    out = [{**c, "nota": nota(c["notas"]), "faixa": faixa(nota(c["notas"]))} for c in candidatos]
    return sorted(out, key=lambda c: -c["nota"])
