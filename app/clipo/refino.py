"""REFINO DE CORTES — EXPERIMENTAL (2026-11-23). Não altera o motor v4 nem `margens.py`.

Recebe um intervalo [ini, fim] já escolhido (motor, Director ou humano) e procura os limites EDITORIAIS:
preparação → acontecimento (estopim) → reação final. Aprendido com o timing da compilação de referência
(1CU9Q4qchRg, só medição) e com os cortes aprovados pelo usuário; os números servem de ORIENTAÇÃO, nunca de
duração obrigatória.

Regras invioláveis (pedido do usuário):
  * nunca começar/terminar no meio de uma frase, risada ou reação;
  * silêncio NÃO é fim de cena se a reação continua logo depois (ou se risada/som do jogo ainda soam);
  * cortes internos só em trechos MORTOS (mapa/menu/carregamento/tela preta, ou silêncio longo sem ação) e
    nunca dentro de frase — a ordem do acontecimento é preservada;
  * se nada justificar a mudança, devolve o corte ORIGINAL (`mudou=False`).

Entradas: palavras com tempo (transcrição do bloco), sinais 1 Hz de `analise.json` e, se houver, a linha do tempo
CLIP 0,5 s (`.clipo/cache/compreensao/<bloco>.v1.npz`) para reconhecer mapa/menu.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

# ---- parâmetros (orientação; aprendidos/medidos em 03_Para_Editar/refino-cortes-2026-11-23/) -------------
PAUSA_FRASE = 0.6        # silêncio que separa frases
ELO_PREPARO = 1.2        # frase anterior “colada” (<1,2 s) ao início ainda faz parte da preparação
ELO_REACAO = 2.5         # falas de reação separadas por até 2,5 s continuam a mesma reação
ELO_REACAO_SOM = 4.5     # …ou até 4,5 s se risada/som do jogo continua no meio (silêncio ≠ fim)
ENTRADA = 0.6            # respiro antes da 1ª fala (compilação: mediana 2,5 s com setup visual; Davy 2,5 s)
SAIDA = 1.2              # respiro depois da última fala (compilação: mediana 2,0 s; Davy 0,7 s)
SAIDA_MAX_SOM = 4.0      # se risada/som ainda soa, espera até +4 s
AVANCO_MAX_FIM = 10.0    # nunca estende o fim mais que isso além do original
RECUO_MAX_INI = 5.0      # nunca recua o início mais que isso (v1: 10 s → errou o PS5)
MORTO_LIMIAR = 0.6       # prob. CLIP de mapa/menu/carregando/tela preta
MORTO_MIN = 1.5          # duração mínima para contar como tela morta
SILENCIO_INTERNO = 4.0   # silêncio sem ação com ≥ 4 s dentro do corte vira candidato a corte interno
MIN_MUDANCA = 0.5        # mudanças menores que isso não contam como melhora
CONCEITOS_MORTOS = ("mapa", "menu", "carregando", "tela_preta")
# v2: só agradecimento/doação/pedido — “chat”/“mapa” soltos NÃO contam (no clipe 04 “eu só bato quando olho o
# mapa ou o chat” é o DESFECHO da piada e a v1 cortaria 19 s)
RE_OPERACIONAL = re.compile(r"\b(donate|doa[çc][ãa]o|valeu,? \w+|tamo junto|salve pr[ao]|inscrev\w*|pix|"
                            r"obrigad[oa] pel[ao]|bom dia (pra|para) n[óo]s)\b", re.I)
#: começo de frase que muda de assunto depois do desfecho — não é reação, não estende o fim
RE_TRANSICAO = re.compile(r"^\W*(cad[êe]|bora|vamo|vamos|agora|deixa eu|calma a[íi],? rapaziada|t[áa],|beleza|"
                          r"enfim|partiu|bom,|ent[ãa]o,? (vamo|bora))\b", re.I)


# ---- dados -------------------------------------------------------------------------------------------
def carregar(pasta_bloco: Path, npz: Path | None = None) -> dict:
    """Lê palavras + sinais de uma pasta 02_Cortes_IA/<bloco>; npz CLIP opcional (auto-detectado)."""
    pasta_bloco = Path(pasta_bloco)
    tr = json.loads((pasta_bloco / "transcricao.json").read_text())
    a = json.loads((pasta_bloco / "analise.json").read_text())
    sig = {**{f"a_{k}": np.asarray(v, float) for k, v in a["sinais"]["audio"].items()},
           **{f"v_{k}": np.asarray(v, float) for k, v in a["sinais"]["visual"].items()},
           **{f"t_{k}": np.asarray(v, float) for k, v in a["sinais"]["texto"].items()}}
    if npz is None:
        from .config import CACHE_DIR
        stem = Path(a["video"]["path"]).stem
        cand = Path(CACHE_DIR) / "compreensao" / f"{stem}.v1.npz"
        npz = cand if cand.exists() else None
    return dados(tr, sig, npz)


def dados(tr: dict, sig: dict | None = None, npz: Path | None = None) -> dict:
    pal = [w for s in tr["segmentos"] for w in s.get("words", []) if w.get("e", 0) >= w.get("s", 0)]
    d = {"palavras": pal, "frases": frases(pal), "sig": sig or {}, "morto": []}
    if npz is not None:
        ids = json.loads((Path(__file__).parent / "compreensao" / "conceitos_ids.json").read_text())["chaves"]
        z = np.load(npz)
        c = z["conc"].astype(float)
        p = c[:, [ids.index(k) for k in CONCEITOS_MORTOS]].max(1)
        d["morto"] = trechos(z["t"], p > MORTO_LIMIAR, MORTO_MIN)
    return d


def trechos(t: np.ndarray, m: np.ndarray, minimo: float) -> list[tuple[float, float]]:
    out, i0 = [], None
    for i, v in enumerate(list(m) + [False]):
        if v and i0 is None: i0 = i
        if not v and i0 is not None:
            a, b = float(t[i0]), float(t[min(i, len(t) - 1)])
            if b - a >= minimo: out.append((a, b))
            i0 = None
    return out


def frases(pal: list[dict]) -> list[dict]:
    out, cur = [], []
    for w in pal:
        if cur:
            gap = w["s"] - cur[-1]["e"]
            fim_pont = cur[-1]["w"].rstrip().endswith((".", "?", "!"))
            if gap > PAUSA_FRASE or (fim_pont and gap > 0.25):
                out.append(cur); cur = []
        cur.append(w)
    if cur: out.append(cur)
    res = []
    for ws in out:
        txt = " ".join(w["w"].strip() for w in ws)
        res.append({"inicio": ws[0]["s"], "fim": ws[-1]["e"], "texto": txt, "op": bool(RE_OPERACIONAL.search(txt))})
    return res


# ---- sinais auxiliares -------------------------------------------------------------------------------
def _s(d, k, t0, t1, f=np.max):
    v = d["sig"].get(k)
    if v is None or not len(v): return 0.0
    a, b = max(0, int(t0)), min(len(v), int(np.ceil(t1)) + 1)
    return float(f(v[a:b])) if b > a else 0.0


def som_ativo(d, t0, t1) -> bool:
    """Risada/grito/som forte SEM fala → reação ainda acontecendo."""
    return max(_s(d, "a_risada", t0, t1), _s(d, "a_grito", t0, t1)) > 0.5


def acao_visual(d, t0, t1) -> bool:
    return max(_s(d, "v_explosao", t0, t1), _s(d, "v_acao", t0, t1)) > 0.5 or _s(d, "v_movimento_rel", t0, t1, np.mean) > 1.6


def morto_em(d, t) -> tuple[float, float] | None:
    return next(((a, b) for a, b in d["morto"] if a - 0.25 <= t <= b + 0.25), None)


def frase_em(d, t):
    return next((f for f in d["frases"] if f["inicio"] + 0.05 < t < f["fim"] - 0.05), None)


def estopim(d, ini, fim) -> float:
    """Acontecimento principal: maior pico combinado (energia, risada, grito, susto, exaltação), suavizado 3 s."""
    n = int(np.ceil(fim)) + 1
    tot = np.zeros(n)
    for k, p in (("a_energia", 1.0), ("a_risada", 1.0), ("a_grito", 0.7), ("a_susto", 1.0),
                 ("t_exaltacao", 0.6), ("t_susto", 0.8), ("t_risada", 0.8), ("v_explosao", 0.6)):
        v = d["sig"].get(k)
        if v is not None and len(v): tot[: min(n, len(v))] += p * v[:n]
    tot = np.convolve(tot, np.ones(3) / 3, "same")
    a, b = int(ini + 3), int(max(ini + 4, fim - 2))
    return float(a + int(np.argmax(tot[a:b]))) if b > a else (ini + fim) / 2


# ---- refino ------------------------------------------------------------------------------------------
def refinar(d: dict, ini: float, fim: float, est: float | None = None, limite: float | None = None) -> dict:
    fr = d["frases"]
    ini0, fim0 = ini, fim
    est = estopim(d, ini, fim) if est is None else est
    mot_i, mot_f, internos, sugestoes = [], [], [], []

    # INÍCIO ----------------------------------------------------------------------------------------
    f = frase_em(d, ini)
    if f: ini = f["inicio"]; mot_i.append(f"estava no meio da frase “{f['texto'][:45]}” → recua para o começo dela")
    m = morto_em(d, ini)
    if m and m[1] < est:
        ini = m[1]; mot_i.append(f"começava em tela de {_tipo_morto()} → entra quando a tela some")
    # pula conversa operacional no começo (donate, salve…) se ela vem antes do assunto
    while True:
        prim = next((x for x in fr if x["inicio"] >= ini - 0.05 and x["inicio"] < est), None)
        if not (prim and prim["op"] and prim["fim"] < est - 3): break
        ini = prim["fim"] + 0.1; mot_i.append(f"pulou conversa com o chat “{prim['texto'][:40]}”")
    # frase anterior colada → é preparação (não deixa a ideia começar pela metade). v2: no máx. 2 frases e
    # RECUO_MAX_INI s (v1 subia uma cadeia de 10 s e errava o PS5 por 9 s)
    for _ in range(2):
        ant = [x for x in fr if x["fim"] <= ini + 0.05]
        if not ant: break
        p = ant[-1]
        if p["op"] or ini - p["fim"] > ELO_PREPARO or ini0 - p["inicio"] > RECUO_MAX_INI or morto_em(d, p["inicio"]): break
        ini = p["inicio"]; mot_i.append(f"incluiu a preparação colada “{p['texto'][:45]}”")
    # respiro de entrada: até ENTRADA antes da 1ª fala, sem invadir a fala anterior
    prim = next((x for x in fr if x["fim"] > ini + 0.05), None)
    ant = [x for x in fr if x["fim"] <= ini + 0.05]
    lim_ant = ant[-1]["fim"] + 0.15 if ant else 0.0
    if prim and prim["inicio"] - ini > ENTRADA + 1.5 and not acao_visual(d, ini, prim["inicio"]) \
            and not som_ativo(d, ini, prim["inicio"]) and prim["inicio"] < est:
        novo = prim["inicio"] - ENTRADA
        mot_i.append(f"{novo - ini:.1f} s parados antes da 1ª fala → entra {ENTRADA} s antes dela")
        ini = novo
    elif prim and abs(prim["inicio"] - ini) < ENTRADA:
        ini = max(lim_ant, prim["inicio"] - ENTRADA)
    ini = max(0.0, ini)

    # FIM -------------------------------------------------------------------------------------------
    f = frase_em(d, fim)
    if f: fim = f["fim"]; mot_f.append(f"terminava no meio da frase “{f['texto'][:45]}” → vai até o fim dela")
    # v2 (2026-11-23, depois da reprovação do v1 no pré-registro): o fim NUNCA é aparado por pausa de fala —
    # silêncio não é fim de cena. Só ESTENDE para incluir reação que continua, e só APARA conteúdo morto
    # comprovado (tela de mapa/menu, conversa com o chat no final).
    while True:
        prox = next((x for x in fr if x["inicio"] >= fim - 0.05), None)
        if prox is None or prox["op"] or prox["fim"] - fim0 > AVANCO_MAX_FIM: break
        if RE_TRANSICAO.search(prox["texto"]): break          # “Cadê a Lucinda?” = outro assunto
        ult = max((x["fim"] for x in fr if x["fim"] <= fim + 0.05), default=fim)
        elo = ELO_REACAO_SOM if som_ativo(d, ult, prox["inicio"]) else ELO_REACAO
        if prox["inicio"] - max(ult, fim - SAIDA) > elo or morto_em(d, prox["inicio"]): break
        fim = prox["fim"] + SAIDA; mot_f.append(f"a reação continua: “{prox['texto'][:45]}” → incluída")
    dentro = [x for x in fr if x["inicio"] < fim and x["fim"] > ini]
    conteudo = [x for x in dentro if not x["op"]]
    ult = conteudo[-1]["fim"] if conteudo else fim
    if dentro and dentro[-1]["op"] and conteudo and fim - ult > 1.5:
        novo = ult + SAIDA
        mot_f.append(f"final era conversa com o chat (“{dentro[-1]['texto'][:35]}”) → sai {fim - novo:.1f} s antes")
        fim = novo
    m = next(((a, b) for a, b in d["morto"] if ult - 0.3 < a < fim - 0.3), None)
    if m:
        novo = max(ult + 0.3, m[0])
        mot_f.append(f"tela de {_tipo_morto()} a partir de {m[0]:.1f} s → sai antes dela (−{fim - novo:.1f} s)")
        fim = novo
    # respiro depois da última fala, sem encostar na próxima
    if conteudo and 0 <= fim - ult < 0.3:
        prox = next((x for x in fr if x["inicio"] > ult + 0.05), None)
        fim = min(ult + SAIDA, prox["inicio"] - 0.2) if prox else ult + SAIDA
    # risada/som ainda soando no ponto de corte → espera acabar (até SAIDA_MAX_SOM)
    t = fim
    while t < fim + SAIDA_MAX_SOM and som_ativo(d, t, t + 1) and not morto_em(d, t + 0.5): t += 1.0
    if t > fim: mot_f.append(f"risada/som ainda soando → +{t - fim:.0f} s"); fim = t
    if limite is not None: fim = min(fim, limite)

    # CORTES INTERNOS (só trechos mortos) -----------------------------------------------------------
    for a, b in d["morto"]:
        a2, b2 = max(a, ini) + 0.3, min(b, fim) - 0.3
        if b2 - a2 >= 1.5 and not any(x["inicio"] < b2 and x["fim"] > a2 for x in fr):
            internos.append({"de": round(a2, 2), "ate": round(b2, 2), "motivo": f"tela de {_tipo_morto()} sem fala"})
    falas = [x for x in fr if x["fim"] > ini and x["inicio"] < fim]
    for x, y in zip(falas, falas[1:]):
        a2, b2 = x["fim"] + 0.8, y["inicio"] - 0.8
        if b2 - a2 >= SILENCIO_INTERNO - 1.6 and y["inicio"] - x["fim"] >= SILENCIO_INTERNO \
                and not som_ativo(d, a2, b2) and not acao_visual(d, a2, b2) and a2 > ini and b2 < fim \
                and not any(i["de"] < b2 and i["ate"] > a2 for i in internos):
            sugestoes.append({"de": round(a2, 2), "ate": round(b2, 2), "motivo": f"{y['inicio'] - x['fim']:.1f} s de silêncio sem ação entre falas (sugestão — pode ser suspense)"})
    internos.sort(key=lambda i: i["de"])

    mudou = abs(ini - ini0) >= MIN_MUDANCA or abs(fim - fim0) >= MIN_MUDANCA or bool(internos)
    if not mudou: ini, fim = ini0, fim0
    return {"inicio": round(ini, 2), "fim": round(fim, 2), "estopim": round(est, 1),
            "original": [round(ini0, 2), round(fim0, 2)], "mudou": mudou,
            "delta_inicio": round(ini - ini0, 2), "delta_fim": round(fim - fim0, 2),
            "remover": internos, "duracao": round(fim - ini - sum(i["ate"] - i["de"] for i in internos), 2),
            "sugestoes_internas": sugestoes, "motivos_inicio": mot_i, "motivos_fim": mot_f}


def _tipo_morto() -> str:
    return "mapa/menu"


# ---- métricas ----------------------------------------------------------------------------------------
def corta_fala(d: dict, t: float) -> bool:
    """Ponto de corte cai dentro de uma palavra (frase cortada)."""
    return any(w["s"] + 0.05 < t < w["e"] - 0.05 for w in d["palavras"])
