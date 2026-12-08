"""Motor v5 (piloto): HUMOR por contexto + TIMING setup→payoff→reação + MICROEDIÇÕES com critérios.

Não substitui o v4: roda POR CIMA de uma análise já feita (analise.json + transcricao.json) e reordena/
reenquadra os mesmos momentos candidatos. Sem modelos novos (sem LLM): só transcrição com "quem fala",
sinais de áudio/imagem por segundo e regras explícitas — cada decisão vem com o motivo.

Humor (0–100), por frase do streamer e pelo contexto em volta do pico:
  • ironia/sarcasmo, provocação/zoeira, absurdo/inesperado, exagero cômico (léxico próprio, normalizado);
  • risada (áudio sem palavras ou "kkk/haha") logo DEPOIS de uma fala → sinal forte de piada que funcionou;
  • estrutura setup→payoff: pergunta/fala/diálogo do jogo seguido de reação em poucos segundos;
  • interação: alternância streamer ↔ outra voz (personagem/NPC/outro jogador) na janela.
  Não contam como humor: grito sozinho, palavrão, conversa operacional, fala só de personagem.
Ação/tensão/surpresa fortes continuam passando pela nota v4 (não são descartadas).
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

import numpy as np

from .fontes import fonte_em
from .scoring import frases_operacionais, sentence_units

# ------------------------------------------------------------------ léxico de humor (v5)
HUMOR_LEX: dict[str, tuple[float, list[str]]] = {
    "ironia": (0.7, [r"\bclaro\b", r"\bparabens\b", r"\bmuito bom\b", r"\bque beleza\b", r"\bmaravilh\w*",
                     r"\bsensacional\b", r"\bgenial\b", r"\bfaz sentido\b", r"\bobrigad[oa] (hein|viu)\b",
                     r"\bcom certeza\b", r"\bperfeito\b", r"\bincrivel\b"]),
    "provocacao": (0.8, [r"\bchora\b", r"\botari\w*", r"\blixo\b", r"\bnerd(ao)?\b", r"\bgordinh\w*", r"\bfraco\b",
                         r"\baura\b", r"\bpobre(tao)?\b", r"\bhumilha\w*", r"\bvergonha\b", r"\bfolgad\w*",
                         r"\bse fude\w*", r"\bvelho do\b", r"\bseu \w+\b", r"\bburr[oa]\b", r"\bcancelad\w*"]),
    "absurdo": (0.9, [r"\bdo nada\b", r"\bque porra e essa\b", r"\bnao e possivel\b", r"\bcomo assim\b",
                      r"\bnunca vi\b", r"\bnao ironicamente\b", r"\bliteralmente\b", r"\bdinossauro\b",
                      r"\bbugou\b", r"\bbugad\w*\b", r"\bque isso\b", r"\bnao acredito\b", r"\bue\b",
                      r"\bimagina\b", r"\bpor que (eu|ele|ela)\b", r"\bdo ceu\b", r"\bdo meu nome\b",
                      r"\bmeu (sobre)?nome\b"]),
    "exagero": (0.8, [r"\btodo o dinheiro\b", r"\bdinheiro do\b", r"\bte amo\b", r"\btoma mil\b", r"\bnossos filhos\b",
                      r"\bminha mulher\b", r"\bminha esposa\b", r"\bmozao\b", r"\bminha irma\b", r"\bminha mae\b",
                      r"\bmeu remedio\b", r"\bdesempregad\w*", r"\bcofrinho\b", r"\bfuturo do\b",
                      r"\bvou (tirar|vender|roubar|desinstalar)\b", r"\bpelo conteudo\b"]),
    "risada_txt": (1.0, [r"k{3,}", r"\b(ha){2,}h?\b", r"\b(rs){2,}\b", r"\brisos?\b"]),
}
_COMP = {k: (w, [re.compile(p) for p in ps]) for k, (w, ps) in HUMOR_LEX.items()}
PALAVRAO = re.compile(r"\b(caralh\w*|porra|puta\w*|merda|bosta|cacete|desgra\w*|foda\w*)\b")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9?! ]+", " ", s)


def humor_frase(texto: str) -> tuple[float, list[str]]:
    """Peso de humor de UMA frase (0–1) e as categorias encontradas. Palavrão não conta."""
    t = PALAVRAO.sub(" ", _norm(texto))
    cats, peso = [], 0.0
    for cat, (w, pats) in _COMP.items():
        if any(p.search(t) for p in pats):
            cats.append(cat)
            peso = max(peso, w) + 0.1 * (len(cats) - 1)
    return min(peso, 1.0), cats


# ------------------------------------------------------------------ dados de uma análise
def carregar(pasta: Path) -> dict:
    pasta = Path(pasta)
    return preparar(json.loads((pasta / "analise.json").read_text()),
                    json.loads((pasta / "transcricao.json").read_text()), pasta)


def preparar(a: dict, tr: dict, pasta: Path | None = None) -> dict:
    units = sentence_units(tr)
    hits = a.get("ocorrencias_fala", [])
    for u, op in zip(units, frases_operacionais(units, hits)):
        meio = (u["inicio"] + u["fim"]) / 2
        u["fonte"] = fonte_em(tr, meio)
        u["op"] = bool(op)
        u["humor"], u["cats_humor"] = humor_frase(u["texto"]) if u["fonte"] != "personagem_provavel" else (0.0, [])
        u["pergunta"] = u["texto"].strip().endswith("?")
    s = a["sinais"]
    n = len(a["linha_do_tempo"]["hype"])
    arr = lambda d, k: np.asarray(d.get(k, [0.0] * n), float)[:n]
    sig = {"hype": np.asarray(a["linha_do_tempo"]["hype"], float), "risada": arr(s["audio"], "risada"),
           "grito": arr(s["audio"], "grito"), "acao": arr(s["visual"], "acao"),
           "energia": arr(s["audio"], "energia"), "susto": arr(s["audio"], "susto"),
           "explosao": arr(s["visual"], "explosao"), "fala": arr(s["texto"], "cobertura_fala"),
           "risada_txt": arr(s["texto"], "risada")}
    return {"analise": a, "transcricao": tr, "units": units, "sig": sig, "n": n, "pasta": pasta}


def _janela(sig: np.ndarray, a: float, b: float) -> np.ndarray:
    i, j = max(0, int(a)), max(int(a) + 1, int(np.ceil(b)))
    return sig[i:j] if j <= len(sig) else sig[i:]


# ------------------------------------------------------------------ nota de humor de um momento
def nota_humor(d: dict, ini: float, fim: float, pico: float) -> dict:
    us = [u for u in d["units"] if u["fim"] > ini and u["inicio"] < fim]
    sig = d["sig"]
    motivos, nota = [], 0.0
    falas = [u for u in us if u["fonte"] != "personagem_provavel" and not u["op"]]
    melhor = max(falas, key=lambda u: (u["humor"], -abs((u["inicio"] + u["fim"]) / 2 - pico)), default=None)
    if melhor and melhor["humor"] > 0:
        nota += 40 * melhor["humor"]
        motivos.append(f"fala com humor ({', '.join(melhor['cats_humor'])}): “{melhor['texto'][:60]}”")
        outras = sum(1 for u in falas if u is not melhor and u["humor"] > 0)
        if outras:
            nota += min(12, 4 * outras)
            motivos.append(f"+{outras} fala(s) cômica(s) no mesmo momento")
    # risada logo depois de uma fala (a piada "pegou")
    for u in falas:
        rs = _janela(np.maximum(sig["risada"], sig["risada_txt"]), u["fim"], u["fim"] + 6)
        if rs.size and rs.max() >= 0.5:
            nota += 22
            motivos.append(f"risada logo após “{u['texto'][:40]}”")
            break
    # setup → payoff: pergunta/fala de outro → reação do streamer em ≤ 8 s
    for a_, b_ in zip(us, us[1:]):
        if (a_["pergunta"] or a_["fonte"] != b_["fonte"]) and 0 <= b_["inicio"] - a_["fim"] <= 8 \
                and b_["fonte"] != "personagem_provavel" and (b_["humor"] > 0 or "!" in b_["texto"]):
            nota += 10
            motivos.append(f"setup→reação: “{a_['texto'][:35]}” → “{b_['texto'][:35]}”")
            break
    trocas = sum(1 for a_, b_ in zip(us, us[1:]) if (a_["fonte"] == "personagem_provavel") != (b_["fonte"] == "personagem_provavel"))
    if trocas >= 2:
        nota += min(10, 3 * trocas)
        motivos.append(f"interação: {trocas} trocas entre streamer e outra voz")
    # grito sem conteúdo cômico não vira humor
    if nota < 15 and _janela(sig["grito"], ini, fim).max(initial=0) > 0.6:
        motivos.append("grito sem conteúdo cômico (não conta como humor)")
    if falas and all(u["op"] for u in us if u["fonte"] != "personagem_provavel"):
        nota *= 0.3
    return {"humor": float(min(100, nota)), "motivos_humor": motivos}


def classificar(d: dict, candidatos: list[dict] | None = None) -> list[dict]:
    """Re-pontua os momentos do v4 (mesmos candidatos) com humor por contexto. Humor tem prioridade, mas
    ação/tensão/surpresa fortes (nota v4 alta) continuam competitivas."""
    cands = candidatos if candidatos is not None else (d["analise"].get("momentos") or d["analise"]["cortes"])
    out = []
    for c in cands:
        h = nota_humor(d, c["inicio"], c["fim"], c["pico"])
        v4 = float(c["pontuacao"])
        if h["humor"] >= 35:
            nota, tipo = 0.6 * h["humor"] + 0.4 * v4 + 10, "humor"
        else:
            nota, tipo = 0.85 * v4 + 0.3 * h["humor"], ("acao_tensao" if v4 >= 60 else "fraco")
        out.append({**c, "nota_v4": v4, "nota_v5": round(float(min(100, nota)), 1), "tipo_v5": tipo, **h})
    out.sort(key=lambda c: -c["nota_v5"])
    return out


# ------------------------------------------------------------------ timing setup → payoff → reação
MAX_SETUP, MAX_REACAO = 35.0, 25.0
PAUSA_VIVA, PAUSA_MAX = 2.0, 8.0     # pausa > 2 s só interrompe se for tempo MORTO; > 8 s sempre
MIN_CORTE, MAX_CORTE = 12.0, 90.0


def _morto(d: dict, a: float, b: float) -> bool:
    s = d["sig"]
    # morto = sem fala, sem empolgação, sem ação na tela E sem som acontecendo (grito do jogo, tiro, briga…)
    return (_janela(s["fala"], a, b).max(initial=0) < 0.15 and _janela(s["hype"], a, b).max(initial=0) < 0.35
            and _janela(s["acao"], a, b).max(initial=0) < 0.3 and _janela(s["energia"], a, b).max(initial=0) < 0.3
            and _janela(s["susto"], a, b).max(initial=0) < 0.3)


def timing(d: dict, cand: dict) -> dict:
    us = [u for u in d["units"] if u["fim"] - u["inicio"] > 0.05]
    pico = cand["pico"]
    perto = [u for u in us if u["fonte"] != "personagem_provavel" and abs((u["inicio"] + u["fim"]) / 2 - pico) <= 8]
    payoff = max(perto, key=lambda u: (u["humor"] + 0.3 * ("!" in u["texto"]), -abs(u["inicio"] - pico)), default=None)
    if payoff is None:
        payoff = min(us, key=lambda u: abs(u["inicio"] - pico)) if us else {"inicio": pico - 1, "fim": pico + 1, "texto": ""}
    i = us.index(payoff) if payoff in us else 0
    # SETUP: volta enquanto a fala é contínua e relevante
    k = i
    while k > 0:
        ant, cur = us[k - 1], us[k]
        gap = cur["inicio"] - ant["fim"]
        if ant["op"] or payoff["inicio"] - ant["inicio"] > MAX_SETUP or gap > PAUSA_MAX:
            break
        if gap > PAUSA_VIVA and _morto(d, ant["fim"], cur["inicio"]):
            break
        k -= 1
    if k == i and i > 0 and payoff["inicio"] - us[i - 1]["fim"] <= 6 and not us[i - 1]["op"]:
        k = i - 1                                              # pelo menos uma frase de contexto, se existir
    # REAÇÃO: avança enquanto há resposta/riso/fala curta ligada ao payoff
    j = i
    while j + 1 < len(us):
        prox, cur = us[j + 1], us[j]
        gap = prox["inicio"] - cur["fim"]
        if prox["op"] or prox["fim"] - payoff["fim"] > MAX_REACAO or gap > PAUSA_MAX:
            break
        if gap > PAUSA_VIVA and _morto(d, cur["fim"], prox["inicio"]):
            break
        j += 1
    ini = us[k]["inicio"] - 0.25 if us else payoff["inicio"]
    fim = us[j]["fim"] + 0.5 if us else payoff["fim"]
    rs = _janela(d["sig"]["risada"], fim, fim + 4)              # não corta uma risada em andamento
    if rs.size and rs.max() >= 0.5:
        fim = int(fim) + int(np.argmax(rs < 0.3)) + 0.5 if (rs < 0.3).any() else fim + rs.size
    if fim - ini < MIN_CORTE:                                    # piada curta: só um respiro, sem esticar
        falta = MIN_CORTE - (fim - ini)
        ini, fim = ini - falta * 0.6, fim + falta * 0.4
    if fim - ini > MAX_CORTE:
        ini = fim - MAX_CORTE
    ini, fim = max(0.0, ini), min(float(d["n"]), fim)
    return {"inicio": round(ini, 2), "fim": round(fim, 2), "duracao": round(fim - ini, 2),
            "setup": {"inicio": round(us[k]["inicio"], 2), "texto": us[k]["texto"][:80]} if us else None,
            "payoff": {"inicio": round(payoff["inicio"], 2), "fim": round(payoff["fim"], 2), "texto": payoff["texto"][:80]},
            "reacao": {"fim": round(us[j]["fim"], 2), "texto": us[j]["texto"][:80]} if us else None}


# ------------------------------------------------------------------ microedições (só com motivo)
# modo "seguro" (padrão desde a Operação Madrugada): só corta silêncio morto LONGO, com respiro maior, e nunca
# a pausa de expectativa depois de uma intenção/pergunta. Regressão: o paraquedas (o v5 cortava a própria queda).
MODOS_CORTE = {"seguro": {"gap": 8.0, "margem": 0.8}, "agressivo": {"gap": 3.5, "margem": 0.4}}
GAP_CORTE, MARGEM_CORTE = MODOS_CORTE["agressivo"]["gap"], MODOS_CORTE["agressivo"]["margem"]
INTENCAO_EXP = re.compile(r"\b(vou|vamos|bora|quero|queria|deixa eu|tentar|ver se|sera que|e se eu|olha|espera)\b")


def microedicoes(d: dict, t: dict, webcam: bool = True, modo: str = "seguro") -> list[dict]:
    """Decide edições para UM corte. Regra principal: se não melhora humor ou compreensão, não entra.
    Cortes que não passam no modo escolhido viram SUGESTÃO (tipo "sugestao_corte"), nunca aplicada."""
    ed = []
    cfg = MODOS_CORTE[modo]
    us = [u for u in d["units"] if t["inicio"] <= u["inicio"] and u["fim"] <= t["fim"]]
    payoff = t["payoff"]
    # 1) corte seco: silêncio morto interno longo (fora do payoff), sem ação/som na tela
    for a_, b_ in zip(us, us[1:]):
        g0, g1 = a_["fim"], b_["inicio"]
        if g1 - g0 < MODOS_CORTE["agressivo"]["gap"] or (g0 < payoff["inicio"] < g1) or not _morto(d, g0 + 0.5, g1 - 0.5):
            continue
        expectativa = bool(INTENCAO_EXP.search(_norm(a_["texto"]))) or a_["texto"].strip().endswith("?")
        if expectativa:
            ed.append({"tipo": "pausa_preservada", "de": round(g0, 2), "ate": round(g1, 2),
                       "motivo": f"pausa de expectativa depois de “{a_['texto'][:40]}” — não cortar"})
        elif g1 - g0 >= cfg["gap"]:
            ed.append({"tipo": "corte", "de": round(g0 + cfg["margem"], 2), "ate": round(g1 - cfg["margem"], 2),
                       "motivo": f"{g1 - g0:.1f} s sem fala, ação ou som entre duas falas"})
        else:
            ed.append({"tipo": "sugestao_corte", "de": round(g0 + cfg["margem"], 2), "ate": round(g1 - cfg["margem"], 2),
                       "motivo": f"{g1 - g0:.1f} s parado — curto demais para cortar no modo {modo} (só sugestão)"})
    # 2) zoom na webcam: risada do streamer logo após o payoff
    rs = _janela(d["sig"]["risada"], payoff["fim"], payoff["fim"] + 4)
    if webcam and rs.size and rs.max() >= 0.6:
        t0 = int(payoff["fim"]) + int(np.argmax(rs >= 0.6))
        ed.append({"tipo": "zoom_webcam", "de": float(t0), "ate": float(t0) + 1.8, "fator": 1.35,
                   "motivo": "risada logo depois do payoff (reação vale o destaque)"})
    # 3) replay: acontecimento visual excepcional sem fala por cima
    ex = _janela(np.maximum(d["sig"]["explosao"], d["sig"]["acao"]), payoff["inicio"] - 2, payoff["fim"] + 2)
    hy = _janela(d["sig"]["hype"], payoff["inicio"] - 2, payoff["fim"] + 2)
    if ex.size and ex.max() >= 0.85 and hy.max(initial=0) >= 0.8:
        t0 = max(0.0, int(payoff["inicio"]) - 2 + int(np.argmax(ex)) - 0.8)
        if _janela(d["sig"]["fala"], t0, t0 + 2).max(initial=0) < 0.3:
            ed.append({"tipo": "replay", "de": round(t0, 2), "ate": round(t0 + 2.0, 2),
                       "motivo": "acontecimento visual excepcional, sem fala por cima"})
    # pausa cômica: só sugestão (o renderizador atual não congela quadro); efeito sonoro: sem recurso licenciado
    return ed


def segmentos(t: dict, edicoes: list[dict]) -> list[tuple[float, float]]:
    """Intervalos a renderizar (na ordem), aplicando cortes e replay."""
    segs, cur = [], t["inicio"]
    for c in sorted((e for e in edicoes if e["tipo"] == "corte"), key=lambda e: e["de"]):
        segs.append((cur, c["de"]))
        cur = c["ate"]
    segs.append((cur, t["fim"]))
    for r in (e for e in edicoes if e["tipo"] == "replay"):
        segs.append((r["de"], r["ate"]))
    return [(round(a, 2), round(b, 2)) for a, b in segs if b - a >= 0.5]
