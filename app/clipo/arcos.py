"""S2 — construtor de arcos (perfil GTA 6: preferência 60–90 s, até 120 s).

Não substitui a seleção: parte dos MOMENTOS que o motor já encontra (mesmos candidatos do perfil curto)
e só então:
  1. junta momentos vizinhos SOMENTE quando parecem o mesmo acontecimento: distância ≤ 12 s, sem
     silêncio/tempo morto contínuo ≥ 6 s entre eles e sem a ponte ser dominada por conversa operacional;
  2. se o arco ficar abaixo de 60 s, acrescenta FRASES vizinhas (preparação antes, conclusão depois) só
     enquanto a fala é contínua (pausa ≤ 4 s) e não é operacional — nunca silêncio, nunca "salves";
  3. se mesmo assim não chegar a 60 s, sai curto e marcado como "curto natural" (não é esticado);
  4. nota do arco = nota do melhor momento (+2 por momento extra do mesmo acontecimento, máx. +4)
     − desconto por tempo morto. Duração NÃO dá pontos.
"""
from __future__ import annotations

import math

import numpy as np

from .config import AnalysisConfig
from .scoring import _excerpt, _trim_fragmento_final, frases_operacionais, sentence_units

GAP_MESMO_EVENTO = 12.0      # s entre momentos para poderem ser o mesmo acontecimento
QUEBRA_MORTA = 6.0           # tempo morto contínuo que separa acontecimentos
PAUSA_CONTINUA = 4.0         # pausa máxima para acrescentar uma frase vizinha
MAX_ANTES, MAX_DEPOIS = 25.0, 20.0
SEPARACAO = 2.0              # distância mínima entre arcos diferentes
LIMIAR_OP_FRASE = 0.2        # frase com >20% de palavras operacionais não é usada para estender


def tempo_morto(text: dict, fused: dict, n: int) -> np.ndarray:
    """Segundo "morto": quase sem fala E com sinais baixos (nada acontecendo)."""
    fala = np.asarray(text["por_segundo"].get("cobertura_fala", [1.0] * n), float)[:n]
    hype = np.asarray(fused["hype"], float)[:n]
    if len(fala) < n:
        fala = np.pad(fala, (0, n - len(fala)))
    return (fala < 0.15) & (hype < 0.12)


def _maior_sequencia(mask: np.ndarray) -> int:
    best = cur = 0
    for v in mask:
        cur = cur + 1 if v else 0
        best = max(best, cur)
    return best


def _frac_operacional(u: dict, ocorrencias: list[dict]) -> float:
    n = sum(1 for h in ocorrencias if h["cat"] == "operacional" and u["inicio"] - 0.05 <= h["t"] <= u["fim"] + 0.05)
    return n / max(1, u["n_palavras"])


def _folga_antes(u: dict, units: list[dict]) -> float:
    """Até 0,25 s antes da frase, sem invadir a frase anterior (metade da pausa entre elas)."""
    ant = [x["fim"] for x in units if x["inicio"] < u["inicio"]]
    return 0.25 if not ant else min(0.25, max(0.0, (u["inicio"] - max(ant)) / 2))


def _folga_depois(u: dict, units: list[dict]) -> float:
    """Até 0,5 s depois da frase, sem invadir a frase seguinte (metade da pausa entre elas)."""
    prox = [x["inicio"] for x in units if x["inicio"] > u["inicio"] and x is not u]
    return 0.5 if not prox else min(0.5, max(0.0, (min(prox) - u["fim"]) / 2))


def _mesmo_acontecimento(fim_a: float, ini_b: float, morto: np.ndarray, op_seg: np.ndarray) -> bool:
    if ini_b - fim_a > GAP_MESMO_EVENTO:
        return False
    if ini_b <= fim_a:
        return True
    a, b = int(fim_a), int(math.ceil(ini_b))
    if _maior_sequencia(morto[a:b]) >= QUEBRA_MORTA:
        return False
    if b > a and float((op_seg[a:b] > 0).mean()) > 0.5:
        return False
    return True


def construir(momentos: list[dict], transcript: dict, text: dict, fused: dict, duration: float,
              cfg: AnalysisConfig) -> list[dict]:
    n = len(fused["hype"])
    morto = tempo_morto(text, fused, n)
    op_seg = np.asarray(text["por_segundo"].get("operacional_frase",
                                                 text["por_segundo"].get("operacional", [0] * n)), float)[:n]
    units = sentence_units(transcript)
    for u, op in zip(units, frases_operacionais(units, text["ocorrencias"])):
        u["op"] = 1.0 if op else _frac_operacional(u, text["ocorrencias"])

    # 1) agrupa momentos do mesmo acontecimento (sem passar do máximo)
    ms = sorted(momentos, key=lambda m: m["inicio"])
    eventos: list[list[dict]] = []
    for m in ms:
        if eventos:
            ev = eventos[-1]
            fim = max(x["fim"] for x in ev)
            if (_mesmo_acontecimento(fim, m["inicio"], morto, op_seg)
                    and max(fim, m["fim"]) - min(x["inicio"] for x in ev) <= cfg.max_clip):
                ev.append(m)
                continue
        eventos.append([m])

    arcos = []
    limite_esq = 0.0
    for i, ev in enumerate(eventos):
        ini0 = min(m["inicio"] for m in ev)
        fim0 = max(m["fim"] for m in ev)
        limite_dir = (min(m["inicio"] for m in eventos[i + 1]) - SEPARACAO) if i + 1 < len(eventos) else duration
        start, end = ini0, fim0
        add_antes = add_depois = 0.0
        usadas: set[int] = set()   # cada frase entra no máximo uma vez (evita laço sem fim com frase curtíssima)
        # 2) contexto/conclusão por frases contínuas e não operacionais, até alvo_min
        while end - start < cfg.alvo_min:
            antes = [u for u in units if u["fim"] <= start + 0.3 and u["inicio"] >= limite_esq and id(u) not in usadas]
            depois = [u for u in units if u["inicio"] >= end - 0.3 and u["fim"] <= limite_dir and id(u) not in usadas]
            ub = antes[-1] if antes else None
            uf = depois[0] if depois else None
            ok_b = (ub is not None and start - ub["fim"] <= PAUSA_CONTINUA and ub["op"] <= LIMIAR_OP_FRASE
                    and add_antes + (start - ub["inicio"]) <= MAX_ANTES
                    and end - ub["inicio"] <= cfg.alvo_max)
            ok_f = (uf is not None and uf["inicio"] - end <= PAUSA_CONTINUA and uf["op"] <= LIMIAR_OP_FRASE
                    and add_depois + (uf["fim"] - end) <= MAX_DEPOIS
                    and uf["fim"] - start <= cfg.alvo_max)
            if not ok_b and not ok_f:
                break
            # preparação primeiro (contexto), alternando com a conclusão pela menor pausa
            usar_b = ok_b and (not ok_f or (start - ub["fim"]) <= (uf["inicio"] - end) or add_antes < 8)
            usadas.add(id(ub) if usar_b else id(uf))
            if usar_b:
                add_antes += start - ub["inicio"]
                start = ub["inicio"] - _folga_antes(ub, units)
            else:
                add_depois += uf["fim"] - end
                end = uf["fim"] + _folga_depois(uf, units)
        start, end = max(0.0, start), min(duration, end)
        pico_final = max(m["pico"] for m in ev)
        end = _trim_fragmento_final(start, end, pico_final, units, cfg)

        a, b = int(start), min(n, int(math.ceil(end)))
        frac_morta = float(morto[a:b].mean()) if b > a else 0.0
        # tempo morto que JÁ estava nos momentos é responsabilidade da seleção original;
        # o arco só é descontado pelo tempo morto que ele mesmo acrescentou
        mm = np.zeros(n, bool)
        for m in ev:
            mm[int(m["inicio"]): min(n, int(math.ceil(m["fim"])))] = True
        base_morta = float(morto[mm].mean()) if mm.any() else 0.0
        melhor = max(ev, key=lambda m: m["pontuacao"])
        nota = melhor["pontuacao"] + min(4, 2 * (len(ev) - 1)) - max(0.0, frac_morta - max(0.25, base_morta)) * 60
        nota = float(np.clip(nota, 0, 100))
        dur = round(end - start, 2)
        motivos = []
        for m in sorted(ev, key=lambda m: -m["pontuacao"]):
            for x in m["motivos"]:
                if x not in motivos:
                    motivos.append(x)
        comp = []
        if len(ev) > 1:
            comp.append(f"Arco com {len(ev)} momentos do mesmo acontecimento ("
                        + ", ".join(f"{int(m['pico']) // 60}:{int(m['pico']) % 60:02d}" for m in ev) + ")")
        if add_antes or add_depois:
            comp.append(f"Contexto acrescentado: +{add_antes:.0f} s antes, +{add_depois:.0f} s depois (só fala contínua)")
        curto = dur < cfg.alvo_min - 0.5
        if curto:
            comp.append(f"Curto natural: {dur:.0f} s — sem conteúdo contínuo para {cfg.alvo_min:.0f} s (não foi esticado)")
        if frac_morta > max(0.25, base_morta) + 0.01:
            comp.append(f"⚠️ Tempo morto {frac_morta * 100:.0f}% — nota reduzida")
        elif frac_morta > 0.25:
            comp.append(f"⚠️ Tempo morto {frac_morta * 100:.0f}% (já no momento original)")
        if nota < cfg.min_score:
            limite_esq = end + SEPARACAO
            continue
        arcos.append({
            **{k: melhor[k] for k in ("categoria", "categoria_rotulo", "categorias", "faixas", "faixas_concordando")},
            "inicio": round(start, 2), "fim": round(end, 2), "duracao": dur, "pico": melhor["pico"],
            "pontuacao": int(round(nota)), "motivos": comp + motivos,
            "trecho": _excerpt(transcript, start, end, limit=320),
            "momentos": [{"inicio": m["inicio"], "fim": m["fim"], "pico": m["pico"], "pontuacao": m["pontuacao"],
                          "categoria": m["categoria"]} for m in ev],
            "arco": {"n_momentos": len(ev), "acrescimo_antes_s": round(add_antes, 1),
                     "acrescimo_depois_s": round(add_depois, 1), "tempo_morto_frac": round(frac_morta, 3),
                     "curto_natural": curto},
            "status": "pendente", "ajuste_manual": None,
        })
        limite_esq = end + SEPARACAO
    arcos.sort(key=lambda c: -c["pontuacao"])
    arcos = arcos[: cfg.max_candidates]
    for i, c in enumerate(arcos, 1):
        c["id"] = f"c{i:02d}"
    return arcos
