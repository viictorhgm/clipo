"""Motor de HISTÓRIAS VIRAIS (protótipo EXPERIMENTAL — o v4 continua sendo o padrão; nada aqui é chamado por ele).

Pergunta que ele tenta responder: "ONDE aconteceu alguma coisa, e onde essa história começa e termina?"
Em vez de pontuar frases por palavra-chave, ele procura ACONTECIMENTOS COMPLETOS:

1. REAÇÃO por CONTRASTE (sem palavras): riso acústico, corpo do streamer se mexendo na webcam, fala que explode
   depois de silêncio e energia da voz — sempre comparados com os ~20 s anteriores. Gritaria contínua quase não
   tem contraste; uma reação a algo inesperado tem.
2. EVENTO NO JOGO (imagem): mudança brusca de cor/cena na área do jogo (morte, ragdoll, explosão, lugar novo),
   flash e movimento — também relativos ao que vinha antes.
3. DESFECHO (payoff) = picos de reação/evento. Para cada um:
   • SETUP: volta frase a frase enquanto o assunto CONTINUA (coesão lexical com o desfecho: as frases dividem
     vocabulário de conteúdo) e não há tempo morto, troca de cena sem fala contínua ou conversa operacional;
   • REAÇÃO: avança enquanto a reação continua acima do nível de base ou o streamer segue falando do MESMO assunto.
4. NOTA editorial explicável (0–100) a partir de componentes medidos — e penalidades para gritaria/palavrão sem
   acontecimento, conversa com o chat, cutscene, tempo morto e história cortada pela borda do arquivo (feedback dos
   3 cortes inferiores do Kosky: começaram em cima da piada).
5. Margens finais: `margens.corte_seguro` no modo padrão (~2 s).

Cada componente pode ser desligado (`desligar={"visual", "contexto", ...}`) para medir se ele ajuda de verdade.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import numpy as np

from . import historias_visual as hv
from .audio_signals import squash
from .humor import PALAVRAO, carregar
from .margens import corte_seguro

STOP = set("""a o as os um uma uns umas de da do das dos em no na nos nas por pra pro pras pros para com sem que se
nao sim e ou mas mais muito muita ja la aqui ali isso isto esse essa este esta aquele aquela ele ela eles elas eu tu
voce voces vc nos me te lhe meu minha seu sua teu tua nosso nossa dele dela ser ter estar foi era sao tem tava ta to
vai vou vamos fazer faz fez ver vi como quando onde porque pq entao tipo assim tudo nada coisa cara mano velho mae
mds deus ai ah oh eh hein ne ok tá tô bom boa agora depois antes ainda so sobre ate mesmo outro outra gente pode
quero sei acho olha olhe vem bora ow opa uai nossa caralho porra puta merda kkk""".split())
INTENCAO = re.compile(r"\b(vou|vamos|bora|quero|queria|deixa eu|tentar|ver se|sera que|e se|imagina|olha)\b")

PESOS = {"reacao": 0.20, "riso": 0.15, "evento": 0.15, "corpo": 0.10, "estrutura": 0.20, "surpresa": 0.10,
         "interacao": 0.05, "intencao": 0.05}
JANELA_BASE = (20, 4)          # base da reação: de t-20 a t-4
MIN_SEP = 20.0                 # desfechos a menos de 20 s viram o mesmo acontecimento
MAX_SETUP, MAX_REACAO = 60.0, 40.0
GAP_MAX, GAP_VIVO = 8.0, 3.0
MAX_UNIAO = 90.0


# ------------------------------------------------------------------ utilidades
def _norm(s: str) -> str:
    return unicodedata.normalize("NFKD", (s or "").lower()).encode("ascii", "ignore").decode()


def conteudo(texto: str) -> set[str]:
    """Palavras de conteúdo (sem stopwords) — usadas para COESÃO, não como lista de palavras-chave."""
    ws = re.findall(r"[a-z]+", _norm(texto))
    return {w[:6] for w in ws if len(w) > 3 and w not in STOP}           # radical grosseiro (6 letras)


def _j(x: np.ndarray, a: float, b: float) -> np.ndarray:
    i, k = max(0, int(a)), max(int(a) + 1, int(np.ceil(b)))
    return x[i:min(k, len(x))]


def _mx(x, a, b) -> float:
    w = _j(x, a, b)
    return float(w.max()) if w.size else 0.0


def _me(x, a, b) -> float:
    w = _j(x, a, b)
    return float(w.mean()) if w.size else 0.0


def derivar(L: dict, n: int, com_visual: bool = True) -> dict:
    """Sinais derivados a partir dos sinais base por segundo (função pura — testável com dados sintéticos)."""
    for k in L:
        L[k] = np.asarray(L[k], float)[:n]
    fs, pps = L["fala"], L["pps"]
    # explosão de fala depois de silêncio (≥ 2 s quieto e depois ≥ 2 palavras/s)
    quieto = np.convolve(fs, np.ones(3), "full")[:n]
    prev = np.concatenate([[3.0], quieto[:-1]])
    L["explode"] = ((prev <= 0.5) & (pps >= 2)).astype(float)
    # reação SEM palavras: riso acústico, corpo na webcam, energia da voz, explosão/susto
    R = 0.35 * L["risada"] + 0.25 * L["cam"] + 0.2 * L["energia"] + 0.2 * np.maximum(L["explode"], L["susto"])
    # evento no jogo: novidade de cena, desaturação brusca, flash, movimento
    dsat = np.zeros(n)
    if com_visual:
        sat = L["saturacao"]
        for t in range(n):
            ref = _me(sat, t - 10, t - 1) if t >= 2 else sat[t]
            dsat[t] = np.clip((ref - sat[t]) / 40.0, 0, 1)
    E = np.maximum.reduce([L["novidade"], dsat, L["explosao"], 0.6 * L["acao"]])
    L.update(R=R, E=E, dsat=dsat)
    base = np.array([np.median(_j(R, t - JANELA_BASE[0], t - JANELA_BASE[1])) if t > JANELA_BASE[1] + 1
                     else R[:max(1, t)].mean() for t in range(n)])
    L["K"] = np.clip(np.array([_mx(R, t, t + 3) for t in range(n)]) - base, 0, 1)          # contraste da reação
    baseE = np.array([np.median(_j(E, t - 15, t - 2)) if t > 3 else 0.0 for t in range(n)])
    L["KE"] = np.clip(np.array([_mx(E, t - 1, t + 2) for t in range(n)]) - baseE, 0, 1)    # contraste do evento
    return L


# ------------------------------------------------------------------ dados
def preparar(pasta: str | Path, video: str | None = None, cam: list[float] | None = None,
             scan: str | None = None, desligar: set[str] = frozenset()) -> dict:
    d = carregar(Path(pasta))
    a, n, s = d["analise"], d["n"], d["sig"]
    video = video or a["video"]["path"]
    vis = hv.extrair(video, n, a["video"]["slug"], cam) if "visual" not in desligar else None
    camm = hv.cam_movimento(scan, n, cam) if (scan and "visual" not in desligar) else np.zeros(n)
    # fala do streamer por segundo, palavras/s e falas de outras vozes
    fs, fo, pps = np.zeros(n), np.zeros(n), np.zeros(n)
    for seg in d["transcricao"].get("segmentos", []):
        alvo = fo if seg.get("fonte") == "personagem_provavel" else fs
        for w in seg.get("words") or []:
            i = int(w["s"])
            if 0 <= i < n:
                alvo[i] = 1.0
                if alvo is fs:
                    pps[i] += 1
    zero = np.zeros(n)
    L = {"energia": s["energia"], "risada": s["risada"], "grito": s["grito"], "susto": s["susto"],
         "acao": s["acao"] if vis is not None else zero, "explosao": s["explosao"] if vis is not None else zero,
         "fala": fs, "outra_voz": fo, "pps": pps,
         "corte": np.asarray(a["sinais"]["visual"].get("corte_cena", [0.0] * n), float),
         "cam": np.clip((camm - 1.0) / 1.5, 0, 1) if vis is not None else zero,
         "novidade": np.clip(vis["novidade"] / 0.6, 0, 1) if vis is not None else zero,
         "saturacao": vis["saturacao"] if vis is not None else zero}
    derivar(L, n, com_visual=vis is not None)
    d.update(L=L, desligar=set(desligar), cam=cam, video=video)
    return d


# ------------------------------------------------------------------ desfechos e limites da história
def desfechos(d: dict, max_n: int | None = None) -> list[int]:
    L, n = d["L"], d["n"]
    sinal = L["K"] + 0.6 * L["KE"]
    sinal = np.convolve(sinal, np.ones(3) / 3, "same")
    ordem = np.argsort(-sinal)
    pegos: list[int] = []
    for t in ordem:
        if sinal[t] < 0.08:
            break
        if all(abs(int(t) - p) >= MIN_SEP for p in pegos):
            pegos.append(int(t))
        if max_n and len(pegos) >= max_n:
            break
    return sorted(pegos)


def _morto(d: dict, a: float, b: float) -> bool:
    L = d["L"]
    return (_mx(L["fala"], a, b) < 0.5 and _mx(L["outra_voz"], a, b) < 0.5 and _mx(L["R"], a, b) < 0.3
            and _mx(L["E"], a, b) < 0.3)


def _troca_de_cena(d: dict, a: float, b: float, p: int) -> bool:
    """Corte de cena REAL (detector de cortes da varredura) com imagem nova — longe do desfecho (perto dele, a
    mudança de imagem É o acontecimento: bug, morte, explosão)."""
    if "visual" in d["desligar"] or b > p - 4:
        return False
    return _mx(d["L"]["corte"], a, b) >= 0.5 and _mx(d["L"]["novidade"], a, b) >= 0.85


def _jac(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def limites(d: dict, p: int) -> dict:
    """Setup → desfecho → reação em volta do pico p.

    INÍCIO: entre as frases permitidas (sem atravessar conversa operacional, tempo morto, pausa > 8 s ou troca de
    cena sem fala), escolhe o "começo natural" de maior nota: força da FRONTEIRA antes da frase (pausa, queda de
    coesão entre o que vem antes e o que vem depois — estilo TextTiling — e borda do arquivo) + frase que ABRE um
    plano/pergunta − custo por segundo de setup. FIM: segue a cadeia do assunto (frases que retomam o vocabulário
    da história; interjeições são neutras) e a reação sem palavras (riso/corpo) até ela voltar ao normal."""
    us = [u for u in d["units"] if u["fim"] - u["inicio"] > 0.05]
    L = d["L"]
    usar_ctx = "contexto" not in d["desligar"]
    if not us:
        return {"inicio": max(0, p - 8), "fim": min(d["n"], p + 8), "i_payoff": None, "coesao": 0.0, "vocab": set()}
    i = next((k for k, u in enumerate(us) if u["inicio"] <= p + 0.5 and u["fim"] >= p - 0.5), None)
    if i is None:
        depois = [k for k, u in enumerate(us) if 0 <= u["inicio"] - p <= 3]
        i = depois[0] if depois else min(range(len(us)), key=lambda k: abs(us[k]["inicio"] - p))
    W = [conteudo(u["texto"]) for u in us]
    # limite duro do setup
    kmin = i
    while kmin > 0:
        ant, cur = us[kmin - 1], us[kmin]
        gap = cur["inicio"] - ant["fim"]
        if ant["op"] or p - ant["inicio"] > MAX_SETUP or gap > GAP_MAX:
            break
        if gap > GAP_VIVO and _morto(d, ant["fim"], cur["inicio"]):
            break
        if gap > 1.0 and _troca_de_cena(d, ant["fim"], cur["inicio"], p):
            break
        kmin -= 1
    vocab_hist = set().union(*W[i:i + 4]) if usar_ctx else set()
    melhor, k = -1e9, i
    cands = [c for c in range(kmin, i) if p - us[c]["inicio"] >= 3] or [i]   # o setup vem ANTES do desfecho
    for c in cands:
        gap = us[c]["inicio"] - us[c - 1]["fim"] if c > 0 else us[c]["inicio"]   # começo do arquivo NÃO é fronteira
        fronteira = 0.45 * min(1.0, gap / 4.0)
        if c == kmin and c > 0:
            fronteira += 0.25                                      # bate num limite duro (assunto/cena)
        if usar_ctx and c > 0:
            antes = set().union(*W[max(0, c - 3):c])
            depois = set().union(*W[c:min(len(us), i + 3)])
            fronteira += 0.3 * (1 - min(1.0, 3 * _jac(antes, depois)))
            if c < i and W[c] & vocab_hist:
                fronteira += 0.15                                  # a frase já fala do assunto da história
        abre = 0.4 if (INTENCAO.search(_norm(us[c]["texto"])) or us[c]["texto"].strip().endswith("?")) else 0.0
        custo = 0.012 * max(0.0, p - us[c]["inicio"] - 12)
        nota = fronteira + abre - custo + (0.2 if us[c]["fonte"] != "personagem_provavel" else 0)
        if nota > melhor:
            melhor, k = nota, c
    # REAÇÃO
    vocab = set().union(*W[k:i + 1]) if usar_ctx else set()
    j, soltas = i, 0
    while j + 1 < len(us):
        prox, cur = us[j + 1], us[j]
        gap = prox["inicio"] - cur["fim"]
        if prox["op"] or prox["fim"] - p > MAX_REACAO or gap > GAP_MAX:
            break
        if gap > GAP_VIVO and _morto(d, cur["fim"], prox["inicio"]):
            break
        w = W[j + 1]
        ainda_reage = _mx(L["R"], cur["fim"], prox["inicio"] + 1) >= 0.4
        if usar_ctx and w:
            if w & vocab or ainda_reage:
                soltas = 0
                vocab |= w
            elif prox["inicio"] - p > 6 and gap >= 1.5:          # fala corrida (sem pausa) continua a reação
                soltas += 1
                if soltas >= 2:
                    j -= 1 if not (W[j] & vocab) and W[j] else 0      # não termina numa frase solta
                    break
        elif not usar_ctx and prox["inicio"] - p > 15:
            break
        j += 1
    j = max(j, i)
    ini, fim = us[k]["inicio"], us[j]["fim"]
    t = int(fim)
    while t < min(d["n"], p + MAX_REACAO) and L["R"][t] >= 0.45:      # riso/corpo depois da última fala
        t += 1
    fim = max(fim, float(t))
    setup_c = [W[x] for x in range(k, i) if W[x]]
    resto = set().union(*W[i:j + 1]) if j >= i else set()
    coes = sum(1 for w in setup_c if w & (resto | set().union(*[v for v in setup_c if v is not w]))) / max(1, len(setup_c))
    return {"inicio": ini, "fim": fim, "i_setup": k, "i_payoff": i, "i_reacao": j, "coesao": coes,
            "vocab": vocab, "units": us}


# ------------------------------------------------------------------ nota editorial explicável
def avaliar(d: dict, p: int, lim: dict) -> dict:
    L, us = d["L"], lim.get("units") or []
    ini, fim = lim["inicio"], lim["fim"]
    k, i, j = lim.get("i_setup"), lim.get("i_payoff"), lim.get("i_reacao")
    setup = us[k:i] if i is not None else []
    reac = us[i:j + 1] if i is not None else []
    falas = [u for u in us if u["fim"] > ini and u["inicio"] < fim]
    dur = max(1.0, fim - ini)
    c, motivos, pen = {}, [], {}

    c["reacao"] = min(1.0, _mx(L["K"], p - 2, p + 3) / 0.5)
    c["riso"] = min(1.0, _mx(np.convolve(L["risada"], np.ones(3) / 3, "same"), p - 1, min(fim, p + 15)) / 0.6)
    c["evento"] = min(1.0, _mx(L["KE"], p - 4, p + 2) / 0.5)
    base_cam = float(np.median(_j(L["cam"], p - 20, p - 3))) if p > 4 else 0.0
    c["corpo"] = min(1.0, max(0.0, _mx(L["cam"], p - 1, p + 6) - base_cam) / 0.8)
    tem_setup = sum(u["fim"] - u["inicio"] for u in setup if u["fonte"] != "personagem_provavel")
    tem_reac = any(u["fonte"] != "personagem_provavel" for u in reac[1:]) or _mx(L["R"], p + 2, fim) >= 0.45
    c["estrutura"] = (0.4 * min(1.0, tem_setup / 6.0) + 0.3 * float(tem_reac)
                      + (0.3 * lim["coesao"] if "contexto" not in d["desligar"] else 0.0))
    antes = _me(L["fala"], p - 4, p)
    c["surpresa"] = float(max(_mx(L["explode"], p - 1, p + 3), (1 - antes) * min(1.0, _mx(L["K"], p, p + 3) / 0.3)))
    trocas = sum(1 for a_, b_ in zip(falas, falas[1:])
                 if (a_["fonte"] == "personagem_provavel") != (b_["fonte"] == "personagem_provavel"))
    c["interacao"] = min(1.0, trocas / 4)
    c["intencao"] = float(any(INTENCAO.search(_norm(u["texto"])) or u["texto"].strip().endswith("?") for u in setup))
    if "visual" in d["desligar"]:
        c["evento"] = c["corpo"] = 0.0
    nota = 100 * sum(PESOS[x] * c[x] for x in PESOS)

    # penalidades
    e = _j(L["energia"], ini, fim)
    gr = _j(L["grito"], ini, fim)
    n_pal = sum(len(PALAVRAO.findall(_norm(u["texto"]))) for u in falas)
    pal = n_pal / max(1, sum(len(u["texto"].split()) for u in falas))
    alto = float((e > 0.6).mean()) if e.size else 0.0
    contraste = float(e.max() - np.median(e)) if e.size else 0.0
    if (alto > 0.35 or float((gr > 0.5).mean() if gr.size else 0) > 0.15) and c["riso"] < 0.4 and c["evento"] < 0.5:
        pen["gritaria"] = 18 + 20 * min(1.0, alto)
    if pal > 0.06 and c["riso"] < 0.4:
        pen["palavrao"] = min(15, 120 * pal)
    if contraste < 0.25 and alto > 0.5:
        pen["sem_contraste"] = 8
    op = sum(u["fim"] - u["inicio"] for u in falas if u["op"]) / dur
    if op > 0.25:
        pen["meta_chat"] = 30 * op
    pers = _me(L["outra_voz"], ini, fim)
    if pers > 0.5 and trocas < 2:
        pen["cutscene_personagem"] = 20 * pers
    morto = float((np.convolve(L["R"] + L["fala"] + L["outra_voz"] + L["E"], np.ones(4) / 4, "same")[int(ini):int(fim)] < 0.15).mean()) if fim > ini + 1 else 0
    if morto > 0.3:
        pen["tempo_morto"] = 25 * morto
    if ini <= 1.0 and p < 12:
        pen["sem_contexto_no_arquivo"] = 10          # feedback: os 3 cortes inferiores começaram em cima da piada
    total = max(0.0, nota - sum(pen.values()))

    nomes = {"reacao": "reação acima do normal", "riso": "riso no áudio", "evento": "algo mudou na tela do jogo",
             "corpo": "streamer se mexendo na webcam", "estrutura": "história completa (setup → desfecho → reação)",
             "surpresa": "silêncio/fala normal → explosão", "interacao": "interação com outra voz",
             "intencao": "setup com plano/pergunta"}
    for x in sorted(PESOS, key=lambda x: -PESOS[x] * c[x]):
        if c[x] >= 0.3:
            motivos.append(f"{nomes[x]} ({c[x]:.2f} × {int(PESOS[x]*100)})")
    if c["riso"] >= 0.5 or (c["reacao"] >= 0.5 and trocas >= 2):
        tipo = "humor/situação"
    elif c["evento"] >= 0.5 and c["surpresa"] >= 0.4:
        tipo = "bug/surpresa"
    elif c["evento"] >= 0.5:
        tipo = "ação"
    elif pen.get("gritaria"):
        tipo = "só gritaria"
    else:
        tipo = "conversa/reação"
    return {"nota": round(total, 1), "nota_bruta": round(nota, 1), "tipo": tipo,
            "componentes": {x: round(v, 2) for x, v in c.items()}, "penalidades": {x: round(v, 1) for x, v in pen.items()},
            "motivos": motivos}


#: componentes de SINAL (dependem do estilo do streamer e do jogo) — calibrados por criador; os ESTRUTURAIS não
SINAIS = ("reacao", "riso", "evento", "corpo", "surpresa")


def calibrar(listas: list[list[dict]]) -> dict[str, np.ndarray]:
    """Calibração SEM rótulos: distribuição de cada componente de sinal em todas as histórias de um criador.
    Com ela, "evento 0,9" passa a significar "mais incomum que 90% do que esse criador costuma ter"."""
    return {c: np.sort([h["componentes"][c] for hs in listas for h in hs]) for c in SINAIS}


def renotar(h: dict, calib: dict[str, np.ndarray]) -> dict:
    comp = dict(h["componentes"])
    for c in SINAIS:
        arr = calib[c]
        if len(arr) >= 20 and comp[c] > 0:
            comp[c] = round(float(np.searchsorted(arr, comp[c], side="left")) / len(arr), 2)
    nota = 100 * sum(PESOS[x] * comp[x] for x in PESOS)
    h = {**h, "componentes_calibrados": comp, "nota_sem_calibrar": h["nota"]}
    h["nota"] = round(max(0.0, nota - sum(h["penalidades"].values())), 1)
    return h


def historias(d: dict, max_n: int | None = None, modo_margem: str = "padrao",
              calib: dict[str, np.ndarray] | None = None) -> list[dict]:
    out = []
    for p in desfechos(d, max_n):
        lim = limites(d, p)
        av = avaliar(d, p, lim)
        if calib is not None:
            av = renotar(av, calib)
        cs = corte_seguro(d["units"], d["n"], lim["inicio"], lim["fim"], d["sig"], modo=modo_margem)
        us = lim.get("units") or []
        txt = lambda i: us[i]["texto"][:70] if i is not None and us else ""
        out.append({"pico": p, "inicio": cs["inicio"], "fim": cs["fim"], "duracao": cs["duracao"],
                    "historia": {"inicio": round(lim["inicio"], 2), "fim": round(lim["fim"], 2)},
                    "setup": txt(lim.get("i_setup")), "desfecho": txt(lim.get("i_payoff")), "reacao": txt(lim.get("i_reacao")),
                    "avisos": cs["avisos"], **av})
    # desfechos da MESMA história (intervalos que se sobrepõem) viram um corte só, se couber em MAX_UNIAO;
    # senão fica a de nota maior
    out.sort(key=lambda h: -h["nota"])
    final: list[dict] = []
    for h in out:
        alvo = next((f for f in final if min(h["fim"], f["fim"]) - max(h["inicio"], f["inicio"]) > 0), None)
        if alvo is None:
            final.append(h)
            continue
        ini, fim = min(h["inicio"], alvo["inicio"]), max(h["fim"], alvo["fim"])
        if fim - ini <= MAX_UNIAO:
            if h["inicio"] < alvo["inicio"]:
                alvo["setup"] = h["setup"]
            if h["fim"] > alvo["fim"]:
                alvo["reacao"] = h["reacao"]
            alvo.update(inicio=ini, fim=fim, duracao=round(fim - ini, 2))
            alvo.setdefault("outros_desfechos", []).append({"pico": h["pico"], "nota": h["nota"], "desfecho": h["desfecho"]})
            alvo["avisos"] = sorted(set(alvo["avisos"]) | set(h["avisos"]))
    return final
