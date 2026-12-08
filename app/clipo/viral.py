"""Pontuação editorial contextual (EXPERIMENTAL, não ativa no motor principal).

Não é uma previsão de viralização. É uma nota EXPLICÁVEL de "quanto este trecho parece um bom corte", separando
quatro coisas que não são iguais:
  • energia      — grito, volume, movimento (o que o v4 mede bem);
  • humor        — piada, ironia, absurdo, exagero, autodepreciação, risada depois de uma fala;
  • interesse    — acontecimento do jogo (bug, morte, polícia, NPC), reviravolta, susto com consequência;
  • compartilhável — história que se entende sozinha: PLANO/INTENÇÃO → CONSEQUÊNCIA → REAÇÃO, fala clara,
                   pouco papo operacional e pouca fala de personagem dominando.
Pesos definidos A PRIORI (antes de olhar os resultados), a partir do que os dois cortes aprovados como excelentes
têm em comum: plano → consequência → reação ("vou tentar roubar o carro" → quebra → "cavei minha vaguinha") e
observação absurda sobre si mesmo ("imagina o quão esquisito").
Limite honesto: só texto + sinais de áudio/imagem; humor puramente VISUAL ainda é invisível.
"""
from __future__ import annotations

import re

import numpy as np

from .humor import _janela, _norm, humor_frase

INTENCAO = re.compile(r"\b(vou|vamos|bora|quero|queria|deixa eu|tentar|ver se|sera que|e se eu)\b")
REACAO = re.compile(r"\b(ixi|nossa|meu deus|que isso|nao|fodeu|morri|morreu|caraca|eita|tadinh\w*|coitad\w*|"
                    r"socorro|para|calma|acabou|ja era|que vergonha|nao acredito|nao e possivel|mano do ceu)\b")
# Só marcadores GENÉRICOS de ironia/autodepreciação. A 1ª versão tinha expressões tiradas dos próprios clipes
# avaliados ("cavei minha vaguinha", "primeiro BR"…) — vazamento; removidas (ver OPERACAO_MADRUGADA.md, Fase 3).
IRONIA_EU = re.compile(r"\b(que vergonha|fiz merda|nao era pra|eu nao quis|sem querer|ironicamente|obviamente|"
                       r"claro que|maravilha|parabens pra mim|era so o que faltava|tava bom demais)\b")
EVENTO = re.compile(r"\b(bug\w*|quebr\w*|trav\w*|falha|glitch|npc\w*|morr\w*|mat(ei|ou|ar)|pres[oa]|policia|"
                    r"bati|caiu|afog\w*|explod\w*|atropel\w*|roub\w*)\b")
META = re.compile(r"\b(chat|live|inscrit\w*|salve|donate|pix|seguidor\w*|obs|fps|config\w*|patrocin\w*)\b")

PESOS = {"humor": 0.25, "ironia": 0.15, "plano_consequencia": 0.25, "evento": 0.15, "risada": 0.10, "clareza": 0.10}


def avaliar(d: dict, ini: float, fim: float) -> dict:
    us = [u for u in d["units"] if u["fim"] > ini and u["inicio"] < fim]
    meu = [u for u in us if u["fonte"] != "personagem_provavel"]
    txt = [(u, _norm(u["texto"])) for u in meu]
    s = d["sig"]
    dim, motivos = {}, []

    h = max((humor_frase(u["texto"])[0] for u in meu), default=0.0)
    dim["humor"] = h
    ir = [u for u, t in txt if IRONIA_EU.search(t)]
    dim["ironia"] = min(1.0, 0.6 * len(ir)) if ir else 0.0
    if ir:
        motivos.append(f"ironia/autodepreciação: “{ir[0]['texto'][:50]}”")
    # plano → consequência → reação (a estrutura dos dois cortes excelentes)
    pc = 0.0
    for i, (u, t) in enumerate(txt):
        if INTENCAO.search(t):
            depois = [(v, tv) for v, tv in txt[i + 1:] if 2 <= v["inicio"] - u["fim"] <= 45]
            reac = [v for v, tv in depois if REACAO.search(tv) or "!" in v["texto"]]
            if reac:
                pc = 1.0 if any(IRONIA_EU.search(tv) or humor_frase(v["texto"])[0] > 0 for v, tv in depois) else 0.7
                motivos.append(f"plano → reação: “{u['texto'][:40]}” → “{reac[0]['texto'][:40]}”")
                break
    dim["plano_consequencia"] = pc
    ev = [u for u, t in txt if EVENTO.search(t)]
    dim["evento"] = min(1.0, 0.5 * len(ev))
    if ev:
        motivos.append(f"acontecimento do jogo: “{ev[0]['texto'][:45]}”")
    rs = _janela(np.maximum(s["risada"], s["risada_txt"]), ini, fim)
    dim["risada"] = float(rs.max()) if rs.size else 0.0
    fala = _janela(s["fala"], ini, fim)
    cobertura = float(fala.mean()) if fala.size else 0.0
    frac_pers = 1 - len(meu) / max(1, len(us))
    dim["clareza"] = float(np.clip(1.2 * min(cobertura, 0.7) / 0.7 - frac_pers, 0, 1))

    nota = sum(PESOS[k] * dim[k] for k in PESOS)
    pen = []
    meta = sum(1 for u, t in txt if META.search(t)) / max(1, len(txt))
    if meta > 0.25:
        nota -= 0.15 * meta
        pen.append(f"papo com o chat/operacional ({meta:.0%} das falas)")
    if frac_pers > 0.5:
        nota -= 0.1
        pen.append(f"fala de personagem domina ({frac_pers:.0%})")
    energia = float(_janela(np.maximum(s["grito"], s["energia"]), ini, fim).max(initial=0))
    if energia > 0.6 and h < 0.3 and pc == 0:
        nota -= 0.1
        pen.append("energia alta sem conteúdo (gritaria)")
    return {"nota": round(float(np.clip(nota, 0, 1)) * 100, 1), "dimensoes": {k: round(v, 2) for k, v in dim.items()},
            "energia": round(energia, 2), "motivos": motivos, "penalidades": pen,
            "rotulo": ("compartilhável" if nota >= 0.45 else "engraçado" if dim["humor"] + dim["ironia"] >= 0.8
                       else "interessante" if dim["evento"] >= 0.5 else "só energia" if energia > 0.6 else "fraco")}
