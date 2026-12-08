"""Sinais da transcrição: expressões de risada, susto, exaltação, discussão, eventos de jogo
e pedidos de clipe, além da velocidade da fala. Léxico em português do Brasil.
"""
from __future__ import annotations

import re
import unicodedata

import numpy as np

from .audio_signals import squash

# Cada entrada: categoria -> lista de padrões. Padrão com espaço = sequência de palavras;
# padrão sem espaço = regex aplicada a uma palavra.
LEXICO: dict[str, list[str]] = {
    "risada": [r"k{3,}", r"(ha){2,}h?", r"(he){2,}h?", r"(rs){2,}", r"risos?", r"risadas?",
               "to chorando", "morri de rir", "que engracado"],
    "susto": ["que susto", "meu deus", "minha nossa", "ai meu deus", r"socorro", r"caraca+",
              r"jesus", r"assustei", r"a{3,}h*", r"cagad[oa]", "do nada", "que isso"],
    # v3: palavrão e "meu" NÃO são exaltação (palavrão vira categoria própria, sem pontos;
    # "meu" é pronome comum: "meu irmão", "meu carro"). "bora" é bordão, não acontecimento.
    "exaltacao": ["nao acredito", "nao creio", r"uhu+", r"(vai ){2,}", r"corre+", "olha isso",
                  "olha so", r"insano", r"absurdo", r"lend[aá]rio", r"brabo", r"monstro"],
    "palavrao": [r"caralh\w*", r"porra", r"puta\w*", r"merda", r"bosta", r"cacete", r"desgra\w*"],
    # S5 (v4): conversa operacional da live (salves, chat, PC/FPS, plataforma) — reduz a nota
    "operacional": ["um salve", "salve pro", "salve pra", "salve pros", "salve pras", "salve de", "salve aos",
                    r"chat", r"fps", r"pc", "na live", "minha live", "a live", r"inscrit\w*", r"subs",
                    r"donate", r"doac\w*", r"pix", r"seguidor\w*", r"follow\w*", r"membros?", r"twitch",
                    r"discord", r"microfone", r"travando", r"travac\w*", r"lag", r"lagando", r"lagado",
                    r"stream\w*", "testando o", r"configurac\w*", r"prime", "qualidade da live"],
    "discussao": ["cala a boca", "para com isso", "para de", "ta maluco", "ta doido",
                  "voce que", "culpa sua", "foi voce", "nao fui eu", r"mentira", "deixa eu falar",
                  "escuta aqui", "presta atencao", "ce ta louco", r"absurdo"],
    "jogo": [r"morri", r"matei", r"ganhamos", r"ganhei", r"perdi", r"perdemos", r"clutch",
             r"headshot", r"explodiu", r"explodi", r"capotou", r"capotei", r"bateu", r"policia",
             r"fuga", r"fugir", r"roubei", r"assalto", r"tiro", r"atropelei", r"atropelou",
             r"derrubei", r"abati", "deu bom", "deu ruim", r"vitoria", r"derrota"],
    "pedido_clipe": [r"clipa", r"clipe", "corta isso", "clipem", "clipa isso"],
    # Não é momento: pedido de curtida/inscrição. Usado para BAIXAR a nota.
    "engajamento": [r"curti(u|ram|r|ndo|da|das)", r"inscrev\w*", r"inscricao", r"sininho",
                    "deixa o like", "deixa seu like", "da o like", "da um like", r"compartilh\w*",
                    "link na descricao", "link na bio", r"cupom", r"patrocin\w*", "codigo promocional",
                    "codigo de desconto"],
}

PESOS = {"risada": 1.0, "susto": 0.9, "exaltacao": 0.8, "discussao": 0.8,
         "jogo": 0.45, "pedido_clipe": 1.0, "engajamento": 1.0, "palavrao": 1.0,
         "operacional": 1.0, "fala_personagem": 1.0}
# fonte da fala (S3): personagem não conta como reação do streamer; incerto vale metade
PESO_FONTE = {"streamer_provavel": 1.0, "incerto": 0.5, "personagem_provavel": 0.0}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def _compile():
    out = {}
    for cat, pats in LEXICO.items():
        single, multi = [], []
        for p in pats:
            (multi if " " in p and not p.startswith("(") else single).append(p)
        out[cat] = ([re.compile(rf"^{p}$") for p in single], [p.split() for p in multi])
    return out


_LEX = _compile()


def tokens(transcript: dict) -> list[tuple[str, float, float]]:
    toks = []
    for seg in transcript["segmentos"]:
        words = seg.get("words") or []
        if not words:  # sem tempo por palavra: distribui no segmento
            ws = norm(seg["text"]).split()
            dur = (seg["end"] - seg["start"]) / max(1, len(ws))
            toks += [(w, seg["start"] + i * dur, seg["start"] + (i + 1) * dur) for i, w in enumerate(ws)]
            continue
        for w in words:
            for piece in norm(w["w"]).split():
                toks.append((piece, w["s"], w["e"]))
    return toks


def find_hits(toks) -> list[dict]:
    hits = []
    words = [t[0] for t in toks]
    for cat, (single, multi) in _LEX.items():
        for i, w in enumerate(words):
            if any(r.match(w) for r in single):
                hits.append({"cat": cat, "t": toks[i][1], "texto": w})
        for seq in multi:
            n = len(seq)
            for i in range(len(words) - n + 1):
                if words[i:i + n] == seq:
                    hits.append({"cat": cat, "t": toks[i][1], "texto": " ".join(seq)})
    # "vai vai vai" e repetições enfáticas de qualquer palavra
    for i in range(len(words) - 2):
        if words[i] == words[i + 1] == words[i + 2] and len(words[i]) > 1:
            hits.append({"cat": "exaltacao", "t": toks[i][1], "texto": f"{words[i]} {words[i]} {words[i]}"})
    return sorted(hits, key=lambda h: h["t"])


def _fonte_do_tempo(transcript: dict):
    segs = [(s["start"] - 0.05, s["end"] + 0.05, s.get("fonte", "streamer_provavel"))
            for s in transcript.get("segmentos", [])]

    def f(t: float) -> str:
        for a, b, fo in segs:
            if a <= t <= b:
                return fo
        return "streamer_provavel"
    return f


def analyze_text(transcript: dict, n_seconds: int) -> dict:
    toks = tokens(transcript)
    hits = find_hits(toks)
    fonte = _fonte_do_tempo(transcript)
    per = {cat: np.zeros(n_seconds) for cat in list(LEXICO) + ["fala_personagem"]}
    for h in hits:
        h["fonte"] = fonte(h["t"])
        peso = PESO_FONTE.get(h["fonte"], 1.0)
        if peso == 0.0:
            # fala de personagem: não é reação do streamer — vira sinal de possível narrativa
            h["cat_original"], h["cat"] = h["cat"], "fala_personagem"
            peso = 1.0
        h["peso"] = peso
        s = int(h["t"])
        if 0 <= s < n_seconds:
            per[h["cat"]][s] += peso
    rate = np.zeros(n_seconds)
    for _, s, _e in toks:
        if 0 <= int(s) < n_seconds:
            rate[int(s)] += 1
    # velocidade da fala relativa (média móvel de 3 s vs mediana dos segundos com fala)
    sm = np.convolve(rate, np.ones(3) / 3, mode="same")
    base = np.median(sm[sm > 0]) if (sm > 0).any() else 2.0
    fala_rapida = squash(sm / (base + 1e-6), 1.6, 0.2) * (sm > 0)

    # espalha cada ocorrência por ±2 s (a reação vem junto com a fala)
    kernel = np.array([0.3, 0.7, 1.0, 0.7, 0.3])
    out = {}
    for cat, arr in per.items():
        out[cat] = np.round(np.clip(np.convolve(arr, kernel, mode="same"), 0, 3) / 3 * PESOS[cat], 3)
    out_lists = {k: v.tolist() for k, v in out.items()}
    out_lists["fala_rapida"] = np.round(fala_rapida, 3).tolist()
    out_lists["dialogo"] = np.round(_dialogo(transcript, n_seconds), 3).tolist()
    out_lists["cobertura_personagem"] = np.round(
        word_coverage(transcript, n_seconds, fontes=("personagem_provavel",)), 3).tolist()
    out_lists["cobertura_fala"] = np.round(word_coverage(transcript, n_seconds), 3).tolist()
    out_lists["palavras_por_s"] = rate.astype(int).tolist()
    return {"por_segundo": out_lists, "ocorrencias": hits}


def word_coverage(transcript: dict, n_seconds: int, fontes: tuple[str, ...] | None = None) -> np.ndarray:
    """Fração de cada segundo ocupada por palavras transcritas (0 = sem fala, 1 = fala contínua).
    `fontes`: conta só segmentos dessas fontes (ex.: só fala de personagem)."""
    cov = np.zeros(n_seconds)
    tr = transcript if fontes is None else {"segmentos": [
        s for s in transcript.get("segmentos", []) if s.get("fonte", "streamer_provavel") in fontes]}
    for _, a, b in tokens(tr):
        a, b = max(0.0, a), min(float(n_seconds), b)
        s = int(a)
        while s < n_seconds and s < b:
            cov[s] += max(0.0, min(b, s + 1) - max(a, s))
            s += 1
    return np.clip(cov, 0, 1)


def _dialogo(transcript: dict, n_seconds: int) -> np.ndarray:
    """Sinal fraco de interação: perguntas/exclamações curtas em sequência (troca de falas).
    Conta frases terminadas em ? ou ! numa janela de ±5 s (3+ = diálogo vivo)."""
    marcas = np.zeros(n_seconds)
    for seg in transcript.get("segmentos", []):
        for w in seg.get("words") or []:
            if re.search(r"[?!]$", str(w["w"]).strip()) and 0 <= int(w["s"]) < n_seconds:
                marcas[int(w["s"])] += 1
    janela = np.convolve(marcas, np.ones(11), mode="same")
    return np.clip((janela - 1) / 3, 0, 1)
