"""CORTE_SEGURO — margens inteligentes em volta de um corte (início/fim).

Regra do usuário (2026-11-19): **um corte um pouco mais longo é melhor do que um corte que perde a piada**;
sobras de poucos segundos ele apara depois, partes perdidas não voltam.

Dado um intervalo [ini, fim] escolhido por qualquer motor (v4, v5 ou editor), este módulo:
  1. nunca começa nem termina no meio de uma frase (encaixa nas bordas reais da fala);
  2. INÍCIO: recua de MARGEM_INI (2–5 s) — inclui a frase anterior inteira se ela começar dentro da margem e
     não for conversa operacional (provável contexto); senão, só um respiro sem invadir outra frase;
  3. FIM: avança de MARGEM_FIM (3–7 s) — inclui falas de reação que começam dentro da margem, e não corta
     risada ou som do jogo ainda em andamento;
  4. sinaliza quando o corte encosta no começo/fim do ARQUIVO (o contexto pode estar fora da fonte — ex.: clipe
     da Kick recortado por espectador; ver `costura.py`).
Modos: "padrao" (~2 s em cada ponta — PADRÃO desde 2026-11-19, a pedido do usuário), "seguro" (2–5 s / 3–7 s,
opcional e conservador) e "justo" (o menor). Não remove nada — só acrescenta.
"""
from __future__ import annotations

import numpy as np

#: Padrão (decisão do usuário, 2026-11-19): ~2 s de folga em cada ponta — frases completas, reação e contexto
#: imediato continuam respeitados, mas sem somar 5–7 s automáticos. "seguro" (conservador) fica como OPÇÃO.
#: extra_som só age se uma risada/som SEM fala ainda está acontecendo no ponto de corte (nunca é automático).
MODOS = {"padrao": {"ini": (2.0, 3.0), "fim": (2.0, 3.0), "extra_som": 5.0},
         "seguro": {"ini": (2.0, 5.0), "fim": (3.0, 7.0), "extra_som": 5.0},
         "justo": {"ini": (1.0, 2.0), "fim": (1.5, 3.0), "extra_som": 1.0}}
MODO_PADRAO = "padrao"
FOLGA_FALA = 0.3            # respiro antes/depois de uma frase
SOM_ATIVO = 0.5             # risada/energia acima disso = reação ainda acontecendo
EXTRA_SOM = MODOS["seguro"]["extra_som"]   # compatibilidade: valor do modo conservador


def _frase_em(units: list[dict], t: float) -> dict | None:
    return next((u for u in units if u["inicio"] < t < u["fim"]), None)


def corte_seguro(units: list[dict], n: float, ini: float, fim: float, sig: dict | None = None,
                 modo: str = MODO_PADRAO) -> dict:
    m = MODOS[modo]
    motivos = []
    # 1) bordas de frase: nunca no meio
    u = _frase_em(units, ini)
    if u is not None:
        motivos.append(f"início estava no meio da frase “{u['texto'][:40]}” → recuou para o começo dela")
        ini = u["inicio"]
    u = _frase_em(units, fim)
    if u is not None:
        motivos.append(f"fim estava no meio da frase “{u['texto'][:40]}” → avançou até o fim dela")
        fim = u["fim"]
    ini0, fim0 = ini, fim

    # 2) INÍCIO: frase anterior que começa dentro da margem máxima (e não é operacional) entra como contexto
    ant = [x for x in units if x["fim"] <= ini + 0.05]
    novo_ini = ini - m["ini"][0]
    if ant:
        p = ant[-1]
        if not p.get("op") and ini - p["inicio"] <= m["ini"][1]:
            novo_ini = p["inicio"] - FOLGA_FALA
            motivos.append(f"incluiu a frase anterior como contexto: “{p['texto'][:40]}”")
        else:
            novo_ini = max(novo_ini, (p["fim"] + ini) / 2)          # respiro sem invadir a frase anterior
    ini = max(0.0, min(ini - FOLGA_FALA, novo_ini))

    # 3) FIM: falas de reação que começam dentro da margem máxima
    novo_fim = fim + m["fim"][0]
    for x in (x for x in units if x["inicio"] >= fim - 0.05):
        if x.get("op") or x["inicio"] - fim0 > m["fim"][1]:
            break
        novo_fim = max(novo_fim, x["fim"] + FOLGA_FALA)
        motivos.append(f"incluiu reação depois: “{x['texto'][:40]}”")
    prox = next((x for x in units if x["inicio"] >= novo_fim - 0.05), None)
    if prox is not None and prox["inicio"] < novo_fim + 0.4:
        novo_fim = min(novo_fim, prox["inicio"] - 0.15)               # não termina encostando numa frase nova
    # som/risada ainda acontecendo no ponto de corte → espera acabar (até a margem máxima)
    if sig is not None:
        ris = np.asarray(sig.get("risada", []), float)
        ene = np.asarray(sig.get("energia", np.zeros_like(ris)), float)[: len(ris)]
        fala = np.asarray(sig.get("fala", np.zeros_like(ris)), float)[: len(ris)]
        som = np.maximum(ris, np.where(fala < 0.3, ene, 0.0))         # energia só conta quando não é fala
        t = int(novo_fim)
        limite = int(fim0 + m["fim"][1] + m["extra_som"])   # risada em andamento pode passar da margem
        while t < min(limite, len(som)) and som[t] >= SOM_ATIVO:
            t += 1
        if t > int(novo_fim):
            motivos.append(f"esperou o som/risada terminar (+{t - novo_fim:.1f} s)")
            novo_fim = float(t) + 0.3
    fim = min(float(n), max(fim0 + FOLGA_FALA, novo_fim))

    avisos = []
    if ini <= 0.3:
        avisos.append("INÍCIO NO LIMITE DA FONTE: o contexto pode estar antes do arquivo (procurar clipe vizinho/VOD)")
    if fim >= n - 0.3:
        avisos.append("FIM NO LIMITE DA FONTE: a reação pode continuar depois do arquivo (procurar clipe vizinho/VOD)")
    return {"inicio": round(ini, 2), "fim": round(fim, 2), "duracao": round(fim - ini, 2),
            "acrescimo_inicio": round(ini0 - ini, 2), "acrescimo_fim": round(fim - fim0, 2),
            "modo": modo, "motivos": motivos, "avisos": avisos}
