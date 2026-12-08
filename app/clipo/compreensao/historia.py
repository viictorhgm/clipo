"""Compreensão de momentos: descobre ACONTECIMENTOS e reconstrói a HISTÓRIA de cada um (EXPERIMENTAL, isolado).

Etapas (o motor v4 não é tocado):
  A. Descoberta ampla — pontos onde algo MUDA no vídeo, sem lista de palavras: mudança de significado visual (CLIP),
     movimento brusco no jogo, ataque sonoro (impacto/tiro/batida), reação corporal na webcam, início de fala após
     silêncio. E "conversa sobre a tela": streamer comentando algo legível (celular, app, selfie, TV) com a cena parada.
  B. Compreensão — para cada candidato, olha antes/durante/depois: o que está na tela, quem fala (streamer × personagem
     do jogo), o que o streamer diz, o corpo na webcam, o som do jogo.
  C. Reconstrução — situação inicial, intenção, acontecimento, surpresa/contraste, reação, desfecho; as 10 perguntas
     do editor respondidas com EVIDÊNCIA (ou "sem evidência" → reprova).
  D. Avaliação editorial — gancho, interesse, humor/curiosidade, clareza, desfecho (pesos do usuário 25/25/20/15/15)
     + originalidade, ritmo e dependência de contexto como ajustes.
  E. Comparação — candidatos entre si (uma história por acontecimento) e com as referências humanas de calibração.
  F. Seleção — só o que passa nas perguntas obrigatórias e na nota mínima; pode não sobrar nada.

Limite honesto: o "olho" é o CLIP (cenário/estado da tela), que NÃO reconhece eventos finos (ex.: "atropelado" sai
"dirigindo"). O acontecimento é inferido pela MUDANÇA entre estados + som + reação; a intenção vem da fala.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from . import visao

PASSO = 0.5
TELA = {"app_namoro", "selfie", "espelho", "tv_console"}       # conteúdo legível que costuma SER a piada
META = {"menu", "mapa", "carregando", "tela_preta", "celular"}    # interface: não é estado da cena nem acontecimento
GENERICO = {"dirigindo", "moto", "rua_noite", "menu", "mapa", "carregando", "tela_preta", "casa", "loja"}

# fala: padrões de ESTRUTURA (plano, previsão, afirmação, pergunta) — não são palavras de "hype"
INTENCAO = re.compile(r"\b(vou (?!ter que)\w+|deixa eu|quero|bora|vai acontecer|aposto|certeza que|"
                      r"tem (?:um|uma) \w+|achei (?:um|uma)|será que|se vocês acham)\b", re.I)
CHAT = re.compile(r"\b(mandou \d+|\d+ reais|pix|obrigad[oa] pel|salve,? |inscrev|se inscreve|tamo junto|"
                  r"bom dia,? meu|valeu pel)", re.I)
LOGISTICA = re.compile(r"\b(tenho que (?:pegar|ir|achar|levar|entregar|fazer)|pra (?:eu )?pegar|cadê o|missão|"
                       r"objetivo|marca(?:r)? no mapa|onde (?:é|fica)|como (?:é que )?(?:eu )?(?:faço|abre|desce|freia)|"
                       r"qual (?:botão|tecla))", re.I)
PASSADO = re.compile(r"\b(de novo|aquela|aquele|lembra|igual (?:a|o) (?:outra|outro)|da outra vez)\b", re.I)


def _z(x: np.ndarray, janela: int = 240) -> np.ndarray:
    """z robusto local (mediana/MAD numa janela de ~2 min)."""
    from scipy.ndimage import median_filter
    med = median_filter(x, size=janela, mode="nearest")
    mad = median_filter(np.abs(x - med), size=janela, mode="nearest") + 0.1 * float(np.std(x)) + 1e-6   # piso: evita z explosivo
    return (x - med) / (1.4826 * mad)


@dataclass
class Fala:
    palavras: list          # (s, e, w) do streamer
    npc: np.ndarray         # por passo: 1 se fala de personagem do jogo
    fala: np.ndarray        # por passo: 1 se o streamer fala

    def texto(self, a: float, b: float) -> str:
        return " ".join(w for s, e, w in self.palavras if a <= s < b)

    def n(self, a: float, b: float) -> int:
        return sum(1 for s, e, w in self.palavras if a <= s < b)


def carregar_fala(transcricao: dict, n: int) -> Fala:
    pal, npc, fala = [], np.zeros(n), np.zeros(n)
    for s in transcricao["segmentos"]:
        i0, i1 = int(s["start"] / PASSO), int(np.ceil(s["end"] / PASSO))
        if s.get("fonte") == "personagem_provavel":
            npc[i0:i1] = 1
            continue
        for w in s.get("words", []):
            pal.append((w["s"], w["e"], w["w"]))
            fala[int(w["s"] / PASSO):int(np.ceil(w["e"] / PASSO)) + 1] = 1
    return Fala(pal, npc[:n], fala[:n])


# ------------------------------------------------------------------ A. descoberta
def _mascara_meta(lt: dict) -> np.ndarray:
    chaves, _ = visao.textos()
    conc = lt["conc"].astype(np.float32)
    im = [chaves.index(k) for k in META]
    return conc[:, im].sum(1) > 0.5


def sinais(lt: dict, fl: Fala) -> dict:
    emb = lt["emb"].astype(np.float32).copy()
    n = len(emb)
    meta = _mascara_meta(lt)
    for i in range(1, n):                      # interface (menu/mapa/celular/tela preta): "segura" o último estado
        if meta[i]:
            emb[i] = emb[i - 1]
    cs = np.cumsum(np.vstack([np.zeros((1, emb.shape[1])), emb]), 0)
    media = lambda a, b: (cs[np.clip(b, 0, n)] - cs[np.clip(a, 0, n)]) / np.maximum(1, (np.clip(b, 0, n) - np.clip(a, 0, n)))[:, None]  # noqa
    idx = np.arange(n)
    depois, antes = media(idx, idx + 4), media(idx - 16, idx - 4)
    sem = 1 - (depois * antes).sum(1) / (np.linalg.norm(depois, axis=1) * np.linalg.norm(antes, axis=1) + 1e-6)
    mov = lt["jogo_mov"]
    mov_jump = np.array([mov[i:i + 3].mean() - mov[max(0, i - 12):max(1, i - 2)].mean() for i in range(n)])
    cam = lt["cam_mov"] if lt["cam_mov"].any() else np.zeros(n)
    fala_on = np.zeros(n)
    for i in range(4, n):
        if fl.fala[i] and not fl.fala[i - 4:i].any():
            fala_on[i] = 1
    mov_jump[meta] = 0                          # entrar/sair de menu não é movimento do jogo
    z = {"sem": _z(sem), "mov": _z(mov_jump), "cam": _z(cam), "ataque": _z(lt["ataque"]), "rms": _z(lt["rms"])}
    return {"sem": sem, "z": z, "fala_on": fala_on, "meta": meta}


def descobrir(lt: dict, fl: Fala, sg: dict, pesos: dict, max_por_30min: int = 60) -> list[int]:
    z = sg["z"]
    e = (pesos["sem"] * np.clip(z["sem"], 0, 8) + pesos["mov"] * np.clip(z["mov"], 0, 8)
         + pesos["cam"] * np.clip(z["cam"], 0, 8) + pesos["ataque"] * np.clip(z["ataque"], 0, 8)
         + pesos["fala_on"] * sg["fala_on"] * 2)
    # conversa sobre a tela: cena com conteúdo legível + streamer falando, sem precisar de mudança
    conc = lt["conc"].astype(np.float32)
    chaves, _ = visao.textos()
    it = [chaves.index(k) for k in TELA]
    tela = conc[:, it].sum(1)
    dens = np.convolve(fl.fala, np.ones(40) / 40, "same")
    e = e + pesos["tela"] * (tela > 0.5) * (dens > 0.35) * 3
    e[sg["meta"]] = 0
    n = len(e)
    alvo = max(10, int(max_por_30min * n * PASSO / 1800))
    picos = []
    for i in np.argsort(-e):
        if e[i] <= 0 or len(picos) >= alvo:
            break
        if all(abs(i - j) > 30 for j in picos):          # 15 s entre acontecimentos
            picos.append(int(i))
    return picos




def isolamento(lt: dict, meta: np.ndarray, passo_s: float = 2.0, longe_s: float = 60.0, k: int = 10) -> np.ndarray:
    """Novidade VISUAL: quão diferente cada momento é do resto do vídeo (1 − média dos k vizinhos mais parecidos
    fora de ±60 s), em percentil 0–1 dentro do vídeo. Interface (menu/mapa/celular) não conta."""
    emb = lt["emb"].astype(np.float32)
    salto = int(passo_s / PASSO)
    idx = np.arange(0, len(emb), salto)
    idx = idx[~meta[idx]]
    if len(idx) < k + 2:
        return np.zeros(len(emb))
    E = emb[idx] / np.linalg.norm(emb[idx], axis=1, keepdims=True)
    S = E @ E.T
    perto = np.abs(idx[:, None] - idx[None, :]) * PASSO < longe_s
    S[perto] = -1
    iso = 1 - np.sort(S, axis=1)[:, -k:].mean(1)
    rank = iso.argsort().argsort() / max(1, len(iso) - 1)
    out = np.zeros(len(emb))
    out[idx] = rank
    for i in range(1, len(out)):                  # preenche o resto com o último valor medido
        if out[i] == 0 and out[i - 1]:
            out[i] = out[i - 1]
    return out


# ------------------------------------------------------------------ B/C. compreensão e história
def _pausa_antes(fl: Fala, t: float, lo: float) -> float:
    """início natural: começo de frase (pausa ≥ 1 s) mais próximo de t-12 s, dentro de [lo, t-4]."""
    alvo, melhor = t - 12, max(lo, t - 12)
    ant = None
    for s, e, w in fl.palavras:
        if s > t - 4:
            break
        if s >= lo and (ant is None or s - ant >= 1.0):
            if abs(s - alvo) < abs(melhor - alvo) or melhor == lo:
                melhor = s - 0.3
        ant = e
    return max(lo, melhor)


def _pausa_depois(fl: Fala, t: float, hi: float) -> float:
    """fim natural: primeira pausa ≥ 2 s depois de t+8 s (máx. hi)."""
    ult = t + 8
    for s, e, w in fl.palavras:
        if e < t + 8:
            continue
        if s - ult >= 2.0 and ult > t + 8:
            return min(hi, ult + 0.6)
        ult = max(ult, e)
    return min(hi, ult + 0.6)


@dataclass
class Historia:
    evento: float
    inicio: float
    fim: float
    elementos: dict = field(default_factory=dict)
    perguntas: dict = field(default_factory=dict)
    notas: dict = field(default_factory=dict)
    nota: float = 0.0
    aprovado: bool = False
    motivo: str = ""


def reconstruir(i: int, lt: dict, fl: Fala, sg: dict, raridade: dict, dur_total: float) -> Historia:
    t = i * PASSO
    ini = _pausa_antes(fl, t, max(0.0, t - 30))
    fim = _pausa_depois(fl, t, min(dur_total, t + 40))
    if fim - ini < 15:
        fim = min(dur_total, ini + 15)
    a, b, f = int(ini / PASSO), i, int(fim / PASSO)
    chaves, _ = visao.textos()
    conc = lt["conc"].astype(np.float32)
    jogo = ~sg["meta"]
    def top(x, y):
        x, y = max(0, x), max(x + 1, y)
        sel = conc[x:y][jogo[x:y]] if jogo[x:y].any() else conc[x:y]
        return chaves[int(sel.mean(0).argmax())]
    antes, depois, final = top(a, b - 1), top(b, b + 12), top(f - 12, f)
    emb = lt["emb"].astype(np.float32)
    def media(x, y):
        x, y = max(0, x), max(x + 1, y)
        sel = emb[x:y][jogo[x:y]] if jogo[x:y].any() else emb[x:y]
        return sel.mean(0)
    ea, ed = media(a, b - 1), media(b, b + 12)
    mudou = float(1 - ea @ ed / (np.linalg.norm(ea) * np.linalg.norm(ed) + 1e-6))
    z = sg["z"]
    jan = slice(max(0, b - 2), b + 6)
    impacto = float(max(z["ataque"][jan].max(), z["mov"][jan].max()))
    corpo = float(z["cam"][jan].max()) if len(z["cam"]) else 0.0
    txt_antes, txt_reacao, txt_depois = fl.texto(ini, t), fl.texto(t - 0.5, t + 5), fl.texto(t + 5, fim)
    intencao = INTENCAO.search(fl.texto(max(ini, t - 15), t + 1))    # plano/previsão logo antes do acontecimento
    pal_dep = re.findall(r"\w+", txt_depois.lower())
    diversidade = len(set(pal_dep)) / max(1, len(pal_dep))
    npc = float(fl.npc[a:f].mean()) if f > a else 0.0
    chat = len(CHAT.findall(fl.texto(ini, fim)))
    passado = len(PASSADO.findall(fl.texto(ini, fim)))
    falado = float(fl.fala[a:f].mean()) if f > a else 0.0
    parado = float(((fl.fala[a:f] == 0) & (lt["jogo_mov"][a:f] < np.median(lt["jogo_mov"]))).mean()) if f > a else 0.0
    tela = depois in TELA or antes in TELA
    primeira_fala = next((s for s, e, w in fl.palavras if s >= ini), fim) - ini
    rar = raridade.get(depois, 0.0)
    el = {
        "situacao_inicial": f"tela: {antes}; streamer: “{txt_antes[-140:]}”" if txt_antes else f"tela: {antes}; sem fala",
        "intencao": intencao.group(0) if intencao else None,
        "acontecimento": (f"{antes} → {depois}" if mudou > 0.08 else f"na mesma cena ({depois})")
                         + (" + impacto sonoro/movimento brusco" if impacto > 4 else "")
                         + (" + conteúdo legível na tela" if tela else ""),
        "reacao": (f"fala: “{txt_reacao[:100]}”" if txt_reacao else "sem fala")
                  + (" + reação corporal na webcam" if corpo > 3 else ""),
        "desfecho": f"tela final: {final}; “{txt_depois[-120:]}”" if txt_depois else f"tela final: {final}; sem fala",
        "medidas": {"mudanca_visual": round(mudou, 3), "impacto_z": round(impacto, 2), "corpo_z": round(corpo, 2),
                    "fala_frac": round(falado, 2), "npc_frac": round(npc, 2), "chat": chat, "ref_passado": passado,
                    "parado_frac": round(parado, 2), "diversidade_pos": round(diversidade, 2),
                    "palavras_pos": len(pal_dep), "raridade_cena": round(rar, 2), "1a_fala_s": round(primeira_fala, 1)},
    }
    houve = mudou > 0.08 or impacto > 4 or tela
    reagiu = bool(txt_reacao) or corpo > 3
    entende = npc < 0.4 and chat == 0 and (houve or tela)
    P = {
        "1_antes": el["situacao_inicial"],
        "2_intencao": el["intencao"] or "sem evidência",
        "3_inesperado": el["acontecimento"] if houve else "sem evidência",
        "4_por_que": ("contraste intenção → acontecimento" if intencao and houve else
                      "descoberta/curiosidade na tela" if rar > 0.6 or tela else
                      "ação comum" if houve else "sem evidência"),
        "5_reacao": el["reacao"] if reagiu else "sem evidência",
        "6_preparacao": f"{t - ini:.0f} s antes do acontecimento",
        "7_desfecho": el["desfecho"],
        "8_entende_sem_live": "sim" if entende else ("não: fala de personagem do jogo" if npc >= 0.4 else
                                                     "não: conversa com o chat" if chat else "não: nada visível"),
        "9_gancho": f"1ª fala aos {primeira_fala:.1f} s" + ("; tela incomum" if raridade.get(antes, 0) > 0.6 else ""),
        "10_motivo_final": "desfecho com comentário" if len(pal_dep) >= 8 and diversidade > 0.55 else "sem evidência",
    }
    h = Historia(t, ini, fim, el, P)
    return h


# ------------------------------------------------------------------ D. avaliação editorial
PARAM = {"sem": 1.0, "mov": 0.6, "cam": 0.6, "ataque": 0.5, "fala_on": 0.4, "tela": 1.0,
         "w_rar": 0.5, "w_intencao": 1.0, "w_coment": 1.0}


def avaliar(h: Historia, p: dict = PARAM) -> Historia:
    m = h.elementos["medidas"]
    P = h.perguntas
    houve = P["3_inesperado"] != "sem evidência"
    tela = "legível" in h.elementos["acontecimento"]
    coment = min(1.0, m["palavras_pos"] / 25) * min(1.0, m["diversidade_pos"] / 0.7)
    gancho = 10 * (0.45 * (m["1a_fala_s"] <= 1.5) + 0.25 * (P["2_intencao"] != "sem evidência")
                   + 0.30 * min(1.0, m["raridade_cena"] + 0.3 * tela))
    interesse = 10 * min(1.0, 0.35 * houve + 0.35 * p["w_rar"] * m["raridade_cena"] / 0.5 * 0.5
                         + 0.25 * min(1.0, m["mudanca_visual"] / 0.25) + 0.25 * tela + 0.15 * (m["impacto_z"] > 3))
    humor = 10 * min(1.0, 0.4 * (p["w_intencao"] * (P["2_intencao"] != "sem evidência") * houve)
                     + 0.4 * p["w_coment"] * coment + 0.2 * (m["corpo_z"] > 3))
    clareza = 10 * max(0.0, 1 - 1.5 * m["npc_frac"] - 0.4 * min(1, m["chat"]) - 0.15 * min(2, m["ref_passado"])
                       - 0.3 * (not houve and not tela))
    desfecho = 10 * min(1.0, 0.6 * coment + 0.4 * (P["5_reacao"] != "sem evidência"))
    n = {"gancho": gancho, "interesse": interesse, "humor": humor, "clareza": clareza, "desfecho": desfecho}
    base = 0.25 * gancho + 0.25 * interesse + 0.20 * humor + 0.15 * clareza + 0.15 * desfecho
    ritmo = -2.0 * max(0.0, m["parado_frac"] - 0.35)         # tempo morto sem expectativa
    h.notas = {k: round(v, 2) for k, v in n.items()} | {"ritmo": round(ritmo, 2)}
    h.nota = round(base + ritmo, 2)
    obrig = {"3_inesperado": P["3_inesperado"], "5_reacao": P["5_reacao"], "8_entende_sem_live": P["8_entende_sem_live"]}
    falhas = [k for k, v in obrig.items() if v == "sem evidência" or str(v).startswith("não")]
    h.aprovado = not falhas
    h.motivo = "ok" if not falhas else "falta: " + ", ".join(falhas)
    return h


# ------------------------------------------------------------------ E/F. comparação e seleção
def analisar(lt: dict, transcricao: dict, p: dict = PARAM, max_por_30min: int = 60) -> list[Historia]:
    n = len(lt["emb"])
    fl = carregar_fala(transcricao, n)
    sg = sinais(lt, fl)
    chaves, _ = visao.textos()
    dom = lt["conc"].astype(np.float32).argmax(1)
    freq = np.bincount(dom, minlength=len(chaves)) / max(1, len(dom))
    raridade = {k: float(1 - min(1.0, freq[i] / 0.15)) for i, k in enumerate(chaves)}   # cena rara no vídeo → 1
    hs = [avaliar(reconstruir(i, lt, fl, sg, raridade, n * PASSO), p) for i in descobrir(lt, fl, sg, p, max_por_30min)]
    # uma história por acontecimento: funde janelas muito sobrepostas, fica a de maior nota
    hs.sort(key=lambda h: -(h.nota + 5 * h.aprovado))
    final: list[Historia] = []
    for h in hs:
        if all(min(h.fim, g.fim) - max(h.inicio, g.inicio) < 0.5 * min(h.fim - h.inicio, g.fim - g.inicio) for g in final):
            final.append(h)
    return final


def selecionar(hs: list[Historia], minimo: float = 7.0, maximo: int = 3) -> list[Historia]:
    return [h for h in hs if h.aprovado and h.nota >= minimo][:maximo]


# ------------------------------------------------------------------ v2: EPISÓDIOS (situação contínua) como candidatos
DEIXIS = re.compile(r"\b(olha|isso|esse|essa|aqui|ali|tem|cara|mano)\b", re.I)


def episodios(lt: dict, fl: Fala, sg: dict, dmin: float = 25, dmax: float = 120) -> list[tuple[float, float]]:
    """Fronteiras naturais: silêncio do streamer ≥ 3 s E (mudança de cena OU silêncio ≥ 8 s). Junta pedaços curtos,
    divide longos na maior pausa interna. Retorna (início, fim) em s."""
    n = len(fl.fala)
    sil = np.zeros(n)
    run = 0
    for i in range(n):
        run = run + 1 if fl.fala[i] == 0 else 0
        sil[i] = run * PASSO
    fronteiras = [0.0]
    for i in range(1, n):
        if sil[i] >= 3 and (sg["z"]["sem"][i] > 2.0 or sil[i] >= 8) and i * PASSO - fronteiras[-1] >= dmin:
            fronteiras.append(i * PASSO)
    fronteiras.append(n * PASSO)
    eps = []
    for a, b in zip(fronteiras, fronteiras[1:]):
        while b - a > dmax:                                   # divide na maior pausa entre a+dmin e a+dmax
            ia, ib = int((a + dmin) / PASSO), int((a + dmax) / PASSO)
            k = ia + int(np.argmax(sil[ia:ib])) if ib > ia else ib
            eps.append((a, k * PASSO)); a = k * PASSO
        eps.append((a, b))
    return [(a, b) for a, b in eps if b - a >= 12]


def historia_episodio(a: float, b: float, lt: dict, fl: Fala, sg: dict, raridade: dict, pesos: dict,
                      iso: np.ndarray | None = None) -> Historia:
    ia, ib = int(a / PASSO), int(b / PASSO)
    z = sg["z"]
    ev = (pesos["sem"] * np.clip(z["sem"][ia:ib], 0, 8) + pesos["mov"] * np.clip(z["mov"][ia:ib], 0, 8)
          + pesos["cam"] * np.clip(z["cam"][ia:ib], 0, 8) + pesos["ataque"] * np.clip(z["ataque"][ia:ib], 0, 8))
    ev[sg["meta"][ia:ib]] = 0
    i_ev = ia + int(np.argmax(ev)) if len(ev) else ia
    h = reconstruir(i_ev, lt, fl, sg, raridade, len(fl.fala) * PASSO)
    h.inicio, h.fim = a, b                                    # a história é a do episódio inteiro
    pal = [w for s, e, w in fl.palavras if a <= s < b]
    txt = " ".join(pal).lower()
    chaves, _ = visao.textos()
    conc = lt["conc"][ia:ib].astype(np.float32)
    jogo = ~sg["meta"][ia:ib]
    dom = conc.argmax(1)
    # novidade: a cena (fora de interface) mais rara do episódio, e quanto tempo ela fica na tela
    rar = list(iso[ia:ib][jogo]) if iso is not None and jogo.any() else [0]
    # reação ACOPLADA: depois de cada pico de evento, o streamer fala (começo de fala) ou se mexe em até 3 s
    picos = [ia + j for j in range(len(ev)) if ev[j] > 3 and ev[j] == ev[max(0, j - 6):j + 7].max()]
    acopl = [bool(sg["fala_on"][i:i + 7].any() or (z["cam"][i:i + 7] > 3).any()) for i in picos]
    frases = re.split(r"(?<=[.!?])\s+", " ".join(pal))
    logist = sum(bool(LOGISTICA.search(f)) for f in frases) / max(1, len(frases))
    m = h.elementos["medidas"]
    m.update({
        "dur": round(b - a, 1),
        "palavras_min": round(len(pal) / max(1, (b - a)) * 60, 1),
        "diversidade_ep": round(len(set(pal)) / max(1, len(pal)), 2),
        "deixis_frac": round(len(DEIXIS.findall(txt)) / max(1, len(pal)), 3),
        "novidade_max": round(float(np.percentile(rar, 90)), 2),
        "eventos": len(picos),
        "reacao_acoplada": round(sum(acopl) / max(1, len(acopl)), 2) if acopl else 0.0,
        "logistica_frac": round(logist, 2),
        "npc_frac": round(float(fl.npc[ia:ib].mean()), 2),
        "chat": len(CHAT.findall(txt)),
        "parado_frac": round(float(((fl.fala[ia:ib] == 0) & (lt["jogo_mov"][ia:ib] < np.median(lt["jogo_mov"]))).mean()), 2),
        "interface_frac": round(float(sg["meta"][ia:ib].mean()), 2),
    })
    return h


PARAM_EP = {"sem": 1.0, "mov": 0.6, "cam": 0.6, "ataque": 0.5}


def avaliar_episodio(h: Historia) -> Historia:
    m, P = h.elementos["medidas"], h.perguntas
    comentario = min(1.0, m["palavras_min"] / 120) * min(1.0, m["diversidade_ep"] / 0.6)
    tela_fala = min(1.0, m["deixis_frac"] / 0.08)            # fala SOBRE o que está na tela
    novidade = m["novidade_max"]
    houve = m["eventos"] > 0 or m["mudanca_visual"] > 0.08 or novidade > 0.8
    gancho = 10 * (0.4 * (m["1a_fala_s"] <= 1.5) + 0.3 * (P["2_intencao"] != "sem evidência") + 0.3 * novidade)
    interesse = 10 * min(1.0, 0.5 * novidade + 0.3 * min(1, m["eventos"] / 2) + 0.2 * tela_fala)
    humor = 10 * min(1.0, 0.35 * comentario + 0.35 * m["reacao_acoplada"] + 0.3 * (P["2_intencao"] != "sem evidência") * houve)
    clareza = 10 * max(0.0, 1 - 1.5 * m["npc_frac"] - 0.5 * min(1, m["chat"]) - 0.15 * min(2, m["ref_passado"])
                       - 0.3 * max(0, m["interface_frac"] - 0.5) - 0.3 * (not houve) - 1.0 * m["logistica_frac"])
    desfecho = 10 * min(1.0, 0.5 * comentario + 0.5 * m["reacao_acoplada"])
    n = {"gancho": gancho, "interesse": interesse, "humor": humor, "clareza": clareza, "desfecho": desfecho}
    ritmo = (-3.0 * max(0.0, m["parado_frac"] - 0.3) - 1.5 * max(0.0, (m["dur"] - 100) / 60)
             - 4.0 * max(0.0, m["logistica_frac"] - 0.1))     # explicação de missão/tarefa não é história
    h.notas = {k: round(v, 2) for k, v in n.items()} | {"ritmo": round(ritmo, 2)}
    h.nota = round(0.25 * gancho + 0.25 * interesse + 0.20 * humor + 0.15 * clareza + 0.15 * desfecho + ritmo, 2)
    falhas = []
    if not houve:
        falhas.append("nada acontece (sem evento nem cena incomum)")
    if m["npc_frac"] >= 0.4:
        falhas.append("dominado por fala de personagem do jogo")
    if m["chat"]:
        falhas.append("conversa com o chat")
    if comentario < 0.25:
        falhas.append("streamer quase não comenta")
    h.aprovado = not falhas
    h.motivo = "ok" if not falhas else "; ".join(falhas)
    return h


def analisar_v2(lt: dict, transcricao: dict, p: dict = PARAM_EP) -> list[Historia]:
    n = len(lt["emb"])
    fl = carregar_fala(transcricao, n)
    sg = sinais(lt, fl)
    chaves, _ = visao.textos()
    jogo = ~sg["meta"]
    dom = lt["conc"].astype(np.float32)[jogo].argmax(1)
    freq = np.bincount(dom, minlength=len(chaves)) / max(1, len(dom))
    raridade = {k: float(1 - min(1.0, freq[i] / 0.10)) for i, k in enumerate(chaves)}
    iso = isolamento(lt, sg["meta"])
    hs = [avaliar_episodio(historia_episodio(a, b, lt, fl, sg, raridade, p, iso)) for a, b in episodios(lt, fl, sg)]
    hs.sort(key=lambda h: -(h.nota + 3 * h.aprovado))
    return hs
