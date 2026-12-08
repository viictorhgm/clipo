"""Fusão das três faixas (texto, áudio, imagem), escolha dos picos e montagem dos cortes
de 15–60 s com bordas ajustadas ao início/fim das frases."""
from __future__ import annotations

import re

import numpy as np

from .config import AnalysisConfig

ROTULOS = {
    "engracado": "Momento engraçado",
    "risada": "Risada",
    "grito": "Grito / exaltação",
    "susto": "Susto",
    "discussao": "Discussão",
    "gameplay": "Lance de gameplay",
}


def _or(*xs):
    """'OU' probabilístico: alto se qualquer sinal for alto, mais alto se vários forem."""
    acc = np.zeros_like(np.asarray(xs[0], float))
    for x in xs:
        acc = 1 - (1 - acc) * (1 - np.clip(np.asarray(x, float), 0, 1))
    return acc


def _smooth(x, sigma=1.5):
    r = int(3 * sigma)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(x, r, mode="edge"), k, mode="valid")


def fuse(audio: dict, visual: dict, text: dict, n: int, cfg: AnalysisConfig) -> dict:
    A = {k: np.asarray(v[:n], float) for k, v in audio.items()}
    V = {k: np.asarray(v[:n], float) for k, v in visual.items()}
    T = {k: np.asarray(v[:n], float) for k, v in text["por_segundo"].items()}

    z = np.zeros(n)
    dialogo = T.get("dialogo", z)
    fala_pers = T.get("cobertura_personagem", z)
    faixa_texto = _or(T["risada"], T["susto"], T["exaltacao"], T["discussao"], T["jogo"],
                      T["pedido_clipe"], 0.35 * T["fala_rapida"], 0.3 * dialogo, 0.2 * fala_pers)
    # v3: volume alto e grito pesam menos (volume ≠ humor); risada real continua forte
    faixa_audio = _or(0.6 * A["grito"], A["risada"], 0.8 * A["susto"], 0.25 * A["energia"])
    # v3: vídeo editado (cortes de cena o tempo todo) não pode virar "ação". O peso de corte de
    # cena e de "reação na webcam" cai conforme o ritmo de edição; clarão no mesmo segundo de um
    # corte de cena é a própria edição, não explosão.
    ritmo_cortes = float(V["corte_cena"].mean()) if n else 0.0
    f_edicao = float(np.clip(0.1 / max(ritmo_cortes, 1e-6), 0.15, 1.0))
    explosao = V["explosao"] * (1 - V["corte_cena"])
    faixa_visual = _or(0.5 * V["acao"], explosao, 0.35 * f_edicao * V["corte_cena"],
                       0.8 * f_edicao * V["reacao_cam"])
    # evidência de CONTEÚDO (fala com sentido de evento, interação ou risada real) — sem ela,
    # áudio e imagem sozinhos não conseguem levantar a nota
    # v4: diálogo de personagem conta como conteúdo FRACO (pode ser narrativa); nunca como reação
    conteudo = _or(T["risada"], T["susto"], T["discussao"], 0.7 * T["exaltacao"], 0.6 * T["jogo"],
                   T["pedido_clipe"], 0.4 * dialogo, A["risada"], 0.3 * fala_pers)
    perto = np.array([conteudo[max(0, i - 6): i + 7].max() if n else 0 for i in range(n)])
    gate = 0.4 + 0.6 * np.clip(2 * perto, 0, 1)

    cats = {
        "risada": _or(A["risada"], T["risada"]),
        "grito": _or(A["grito"], 0.7 * T["exaltacao"]),
        "susto": _or(A["susto"] * _or(V["explosao"], V["reacao_cam"], 0.5 * np.ones(n)), T["susto"]),
        "discussao": T["discussao"] * (0.5 + 0.5 * _or(A["energia"], T["fala_rapida"])),
        "gameplay": _or(T["jogo"] * (0.4 + 0.6 * _or(V["acao"], V["explosao"])), 0.6 * V["explosao"]),
    }
    cats["engracado"] = cats["risada"] * (0.6 + 0.4 * _or(T["exaltacao"], V["reacao_cam"], T["fala_rapida"]))

    hype = cfg.w_texto * faixa_texto + gate * (cfg.w_audio * faixa_audio + cfg.w_visual * faixa_visual)
    # silêncio longo derruba a nota (ninguém quer corte mudo)
    hype *= 1 - 0.6 * A["silencio"]
    # pedido de curtida/inscrição não é momento de corte
    if "engajamento" in T:
        hype *= 1 - np.clip(T["engajamento"] * 1.5, 0, 0.7)
    # v4 (S5): conversa operacional da live (salves, chat, PC/FPS) também não é momento
    op = T.get("operacional_frase", T.get("operacional"))
    if op is not None:
        hype *= 1 - np.clip(np.asarray(op, float) * 1.2, 0, 0.6)
    return {
        "texto": faixa_texto, "audio": faixa_audio, "visual": faixa_visual,
        "hype": _smooth(hype), "categorias": cats, "conteudo": conteudo,
        "fator_edicao": round(f_edicao, 3),
    }


# ---------------------------------------------------------------- bordas das frases
FIM_DE_FRASE = re.compile(r"[.!?…]+[\"'”»)]*$")
VIRGULA = re.compile(r"[,;:]$")
PAUSA_FRASE = 0.6   # pausa (s) entre palavras que já conta como fim de frase
PAUSA_VIRGULA = 1.2  # depois de vírgula a frase continua, a menos que a pausa seja longa


def sentence_units(transcript: dict, pausa: float = PAUSA_FRASE) -> list[dict]:
    """Frases de verdade, montadas palavra a palavra: termina em . ! ? … ou numa pausa
    ≥ `pausa`. Segmentos do Whisper que terminam em vírgula continuam a mesma frase, e
    blocos longos sem pontuação são quebrados nas pausas. Cada frase: inicio, fim, texto,
    n_palavras e `fechada` (terminou em pontuação final, e não só por pausa)."""
    units: list[dict] = []
    cur: dict | None = None
    ultima = ""

    def fecha(fechada: bool):
        nonlocal cur
        cur["fechada"] = fechada
        units.append(cur)
        cur = None

    for seg in transcript.get("segmentos", []):
        words = seg.get("words") or [{"w": seg["text"], "s": seg["start"], "e": seg["end"],
                                      "n": max(1, len(str(seg["text"]).split()))}]
        for i, w in enumerate(words):
            ws, we = float(w["s"]), float(w["e"])
            txt = str(w["w"]).strip()
            if cur is not None:
                gap = ws - cur["fim"]
                virgula = bool(VIRGULA.search(ultima))
                # segmento novo do Whisper começando com maiúscula = frase nova
                # (sem isso, falas sem ponto final grudam na fala seguinte)
                novo_seg = i == 0 and txt[:1].isupper() and not virgula
                if gap >= (PAUSA_VIRGULA if virgula else pausa) or novo_seg:
                    fecha(False)
            ultima = txt
            if cur is None:
                cur = {"inicio": ws, "fim": we, "texto": txt, "n_palavras": w.get("n", 1)}
            else:
                cur["fim"] = max(cur["fim"], we)
                cur["texto"] += " " + txt
                cur["n_palavras"] += w.get("n", 1)
            if FIM_DE_FRASE.search(txt):
                fecha(True)
    if cur is not None:
        fecha(False)
    return units


def frases_operacionais(units: list[dict], ocorrencias: list[dict], limiar: float = 0.2) -> list[bool]:
    """S5: marca FRASES operacionais (não palavras soltas, para não contaminar a reação vizinha):
    • >20% das palavras são do léxico operacional (chat, FPS, PC, live…);
    • começa com "salve"/"um salve" (salves para o chat);
    • lista de nomes próprios logo depois de um salve (ex.: "Marcos, Pegasinho, Camis")."""
    from .text_signals import norm

    marcadas = []
    ultimo_salve = -1e9
    for u in units:
        n_op = sum(1 for h in ocorrencias if h["cat"] == "operacional" and u["inicio"] - 0.05 <= h["t"] <= u["fim"] + 0.05)
        txt = norm(u["texto"])
        salve = txt.startswith("salve") or txt.startswith("um salve")
        palavras = u["texto"].split()
        nomes = sum(1 for w in palavras if w[:1].isupper()) / max(1, len(palavras))
        lista_nomes = u["inicio"] - ultimo_salve <= 10 and nomes >= 0.6 and len(palavras) >= 2
        op = n_op / max(1, u["n_palavras"]) > limiar or salve or lista_nomes
        if salve or lista_nomes:
            ultimo_salve = u["fim"]
        marcadas.append(bool(op))
    return marcadas


def operacional_por_segundo(transcript: dict, ocorrencias: list[dict], n: int) -> np.ndarray:
    units = sentence_units(transcript)
    out = np.zeros(n)
    for u, op in zip(units, frases_operacionais(units, ocorrencias)):
        if op:
            out[max(0, int(u["inicio"])): min(n, int(np.ceil(u["fim"])))] = 1.0
    return out


def _sentence_bounds(transcript: dict, pausa: float = PAUSA_FRASE) -> list[tuple[float, float]]:
    """(início, fim) de cada frase — ver `sentence_units`."""
    return [(u["inicio"], u["fim"]) for u in sentence_units(transcript, pausa)]


def snap_window(start: float, end: float, peak: float, duration: float,
                segs: list[tuple[float, float]], cfg: AnalysisConfig) -> tuple[float, float]:
    """Ajusta início/fim para não cortar frases, respeitando 15–60 s e mantendo o pico dentro.
    `segs` = frases (início, fim). Dá uma folga curta antes e depois sem invadir outra frase."""
    start, end = max(0.0, start), min(duration, end)

    # início: no meio de uma frase → volta para o começo dela; se a frase for longa demais
    # e terminar antes do pico, começa logo depois dela
    for a, b in segs:
        if a < start < b:
            if start - a <= 10:
                start = a
            elif b < peak:
                start = b
            # frase gigante (sem pontuação nem pausa) que contém o pico: mantém o início
            break
    # fim: no meio de uma frase → vai até o fim dela; se for longa demais e começar depois
    # do pico, termina antes dela
    for a, b in segs:
        if a < end < b:
            if b - end <= 10:
                end = b
            elif a > peak + 2:
                end = a
            break

    # respeita o máximo: corta no fim de frase mais tardio que caiba
    if end - start > cfg.max_clip:
        limit = start + cfg.max_clip
        ends = [b for a, b in segs if peak + 2 <= b <= limit and b > start]
        if ends:
            end = max(ends)
        else:  # nenhuma frase termina a tempo: janela de 60 s em volta do pico
            start = max(start, peak - cfg.max_clip * 0.6)
            end = min(end, start + cfg.max_clip)
    # respeita o mínimo: estende para o fim da frase seguinte, ou de forma simétrica
    if end - start < cfg.min_clip:
        need = cfg.min_clip - (end - start)
        nxt = [b for a, b in segs if b > end and b - start <= cfg.max_clip and b - start >= cfg.min_clip]
        if nxt:
            end = min(nxt)
        else:
            start = max(0.0, start - need * 0.4)
            end = min(duration, start + cfg.min_clip)
            if end - start < cfg.min_clip:
                start = max(0.0, end - cfg.min_clip)

    # folga: 0,25 s antes e 0,5 s depois (no máximo metade da pausa até a frase vizinha)
    prev_end = max((b for a, b in segs if b <= start + 1e-6), default=None)
    next_start = min((a for a, b in segs if a >= end - 1e-6), default=None)
    pad_s = 0.25 if prev_end is None else min(0.25, max(0.0, (start - prev_end) / 2))
    pad_e = 0.5 if next_start is None else min(0.5, max(0.0, (next_start - end) / 2))
    if end - start + pad_s + pad_e <= cfg.max_clip:
        start, end = start - pad_s, end + pad_e
    start = round(max(0.0, start), 2)
    end = round(min(duration, end), 2)
    return start, end


def _trim_engagement(start: float, end: float, peak: float, hits: list[dict],
                     segs: list[tuple[float, float]], cfg: AnalysisConfig) -> tuple[float, float]:
    """Tira do corte as frases com pedido de curtida/inscrição quando dá para fazer isso
    terminando (ou começando) numa fronteira de frase e mantendo o pico e o mínimo de 15 s."""
    for h in sorted(hits, key=lambda h: h["t"]):
        if h.get("cat") != "engajamento" or not (start <= h["t"] <= end):
            continue
        frase = next(((a, b) for a, b in segs if a - 0.05 <= h["t"] <= b + 0.05), (h["t"], h["t"]))
        if frase[0] > peak:
            ends = [b for a, b in segs if peak + 2 <= b <= frase[0] and b > start]
            if ends and max(ends) - start >= cfg.min_clip:
                end = max(ends) + min(0.5, max(0.0, (frase[0] - max(ends)) / 2))
        elif frase[1] < peak:
            starts = [a for a, b in segs if frase[1] <= a <= peak]
            if starts and end - min(starts) >= cfg.min_clip:
                start = min(starts) - min(0.25, max(0.0, (min(starts) - frase[1]) / 2))
    return round(start, 2), round(end, 2)


def _trim_fragmento_final(start: float, end: float, peak: float, units: list[dict],
                          cfg: AnalysisConfig) -> float:
    """Se o corte termina numa "frase" curta, sem pontuação, depois de uma pausa (ex.: "Seguinte"),
    isso é o começo do próximo assunto: termina na frase anterior."""
    dentro = [u for u in units if u["inicio"] >= start - 0.3 and u["fim"] <= end + 0.6]
    if len(dentro) < 2:
        return end
    ult, ant = dentro[-1], dentro[-2]
    if (not ult["fechada"] and ult["fim"] - ult["inicio"] < 0.8 and ult["inicio"] - ant["fim"] >= 1.0
            and ant["fim"] >= peak + 2 and ant["fim"] - start >= cfg.min_clip):
        return round(ant["fim"] + min(0.5, (ult["inicio"] - ant["fim"]) / 2), 2)
    return end


def _repeticao(toks, a: float, b: float) -> float:
    """Fração de trigramas repetidos na fala do trecho (0 = nada repete)."""
    ws = [w for w, s, e in toks if a <= s <= b]
    tri = [" ".join(ws[i:i + 3]) for i in range(len(ws) - 2)]
    return 1 - len(set(tri)) / len(tri) if tri else 0.0


def _trim_overlap(start: float, end: float, peak: float, clips: list[dict],
                  segs: list[tuple[float, float]], cfg: AnalysisConfig, tol: float = 2.0):
    """Evita cortes repetidos: se encostar em um corte já escolhido, recua até a fronteira
    de frase mais próxima fora dele; se não sobrar um corte válido com o pico, descarta."""
    for c in sorted(clips, key=lambda c: c["inicio"]):
        ov = min(end, c["fim"]) - max(start, c["inicio"])
        if ov <= tol:
            continue
        if c["inicio"] <= start < c["fim"] and peak >= c["fim"]:
            starts = [a for a, b in segs if a >= c["fim"]]
            start = min(starts) if starts else c["fim"]
        elif c["inicio"] < end <= c["fim"] and peak <= c["inicio"]:
            ends = [b for a, b in segs if b <= c["inicio"]]
            end = max(ends) if ends else c["inicio"]
        else:
            return None
        if end - start < cfg.min_clip or not (start <= peak <= end):
            return None
    return start, end


def _fmt(t: float) -> str:
    t = int(t)
    return f"{t // 3600:d}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def _reasons(f: dict, audio: dict, visual: dict, text: dict, a: int, b: int) -> list[str]:
    out = []
    sl = slice(a, b)
    lr = np.asarray(audio["loud_rel"][sl]); pr = np.asarray(audio["pitch_rel"][sl])
    pk = lambda arr: (float(np.max(arr[sl])), a + int(np.argmax(arr[sl])))
    v, t = pk(np.asarray(audio["grito"]))
    if v >= 0.4:
        out.append(f"Grito em {_fmt(t)}: voz {pr[t - a]:.1f}× mais aguda e +{lr[t - a]:.0f} dB acima do normal")
    v, t = pk(np.asarray(audio["risada"]))
    if v >= 0.4:
        out.append(f"Padrão de risada no áudio em {_fmt(t)}")
    v, t = pk(np.asarray(audio["susto"]))
    if v >= 0.4:
        out.append(f"Pico súbito de volume (susto/reação) em {_fmt(t)}")
    v, t = pk(np.asarray(visual["explosao"]))
    if v >= 0.5:
        out.append(f"Flash/explosão na tela em {_fmt(t)}")
    v, t = pk(np.asarray(visual["acao"]))
    if v >= 0.5:
        out.append(f"Gameplay com muito movimento em {_fmt(t)}")
    v, t = pk(np.asarray(visual["reacao_cam"]))
    if v >= 0.5:
        out.append(f"Reação forte na webcam em {_fmt(t)}")
    if float(np.max(np.asarray(visual["corte_cena"][sl]))) > 0:
        out.append("Mudança de cena detectada (PySceneDetect)")
    falas = [h for h in text["ocorrencias"] if a <= h["t"] < b]
    nomes = {"risada": "risada", "susto": "susto", "exaltacao": "exaltação", "discussao": "discussão",
             "jogo": "evento de jogo", "pedido_clipe": "pedido de clipe",
             "engajamento": "pedido de curtida/inscrição/divulgação (nota reduzida)",
             "palavrao": "palavrão (não pontua)",
             "operacional": "conversa operacional da live (nota reduzida)",
             "fala_personagem": "personagem do jogo (não conta como reação)"}
    by_cat: dict[str, list[str]] = {}
    for h in falas:
        by_cat.setdefault(h["cat"], [])
        if h["texto"] not in by_cat[h["cat"]]:
            by_cat[h["cat"]].append(h["texto"])
    for cat, ws in by_cat.items():
        out.append(f"Fala de {nomes[cat]}: “{', '.join(ws[:3])}”")
    return out


def _excerpt(transcript: dict, a: float, b: float, limit: int = 220) -> str:
    """Trecho da fala; diálogo provável de personagem aparece como [jogo] (com o texto original)."""
    partes = []
    for s in transcript["segmentos"]:
        if s["end"] > a and s["start"] < b:
            if s.get("fonte") == "personagem_provavel":
                partes.append(f"[jogo] {s.get('texto_original') or s['text']}")
            else:
                partes.append(s["text"])
    txt = " ".join(partes)
    return txt if len(txt) <= limit else txt[: limit - 1].rsplit(" ", 1)[0] + "…"


def select_clips(f: dict, audio: dict, visual: dict, text: dict, transcript: dict,
                 duration: float, cfg: AnalysisConfig) -> list[dict]:
    hype = f["hype"].copy()
    n = len(hype)
    units = sentence_units(transcript)
    segs = [(u["inicio"], u["fim"]) for u in units]
    from .text_signals import tokens as _tokens
    toks = _tokens(transcript)
    conteudo = np.asarray(f.get("conteudo", np.ones(n)), float)
    energia = np.asarray(audio.get("energia", [0] * n), float)
    palavrao = np.asarray(text["por_segundo"].get("palavrao", [0] * n), float)
    taken = np.zeros(n, bool)
    clips = []
    while len(clips) < cfg.max_candidates * 2:
        cand = np.where(taken, -1, hype)
        p = int(np.argmax(cand))
        if cand[p] <= 0.08:
            break
        # região do evento: segundos vizinhos com pelo menos metade da intensidade do pico
        lo = p
        while lo > 0 and hype[lo - 1] >= 0.5 * hype[p] and p - lo < 20:
            lo -= 1
        hi = p
        while hi < n - 1 and hype[hi + 1] >= 0.5 * hype[p] and hi - p < 25:
            hi += 1
        start, end = lo - cfg.pre_roll, hi + 1 + cfg.post_roll
        if end - start < cfg.target_clip * 0.75:
            extra = cfg.target_clip * 0.75 - (end - start)
            start -= extra * 0.6
            end += extra * 0.4
        start, end = snap_window(start, end, p, duration, segs, cfg)
        a, b = int(start), min(n, int(np.ceil(end)))
        taken[max(0, a - 3): min(n, b + 3)] = True  # picos dentro deste trecho não viram outro corte
        taken[max(0, p - 3): min(n, p + 4)] = True  # garante progresso mesmo se o pico ficar fora
        trimmed = _trim_overlap(start, end, p, clips, segs, cfg)
        if trimmed is None:
            continue
        start, end = _trim_engagement(*trimmed, p, text["ocorrencias"], segs, cfg)
        end = _trim_fragmento_final(start, end, p, units, cfg)
        a, b = int(start), min(n, int(np.ceil(end)))
        if b - a < 3:
            continue

        core = slice(max(0, p - 3), min(n, p + 4))
        peak_v = float(hype[p])
        mean_v = float(hype[a:b].mean())
        # v3: a média do trecho pesa mais que o pico (1 segundo de grito não decide o corte)
        raw = 0.45 * peak_v + 0.55 * mean_v
        score = 100 * (1 - np.exp(-2.6 * raw)) / (1 - np.exp(-2.6))
        faixas = {k: round(float(np.max(f[k][core])), 2) for k in ("texto", "audio", "visual")}
        ativas = sum(v >= 0.45 for v in faixas.values())
        avisos = []
        conteudo_max = float(conteudo[a:b].max()) if b > a else 0.0
        # bônus de concordância só quando a FALA é uma das faixas que concordam
        if ativas >= 2 and faixas["texto"] >= 0.3:
            score += cfg.agreement_bonus * (ativas - 1)
        elif ativas <= 1:
            score -= 8
        # estrutura contexto → acontecimento → reação (só com evidência na própria fala)
        antes = [u for u in units if start - 0.3 <= u["inicio"] and u["fim"] <= p]
        depois = [u for u in units if u["inicio"] >= p and u["fim"] <= end + 0.6]
        palavras_antes = sum(u["n_palavras"] for u in antes)
        reacao_depois = sum(u["fim"] - u["inicio"] for u in depois) >= 1.5 or \
            float(np.max(np.asarray(audio.get("risada", [0] * n), float)[p:b], initial=0)) >= 0.4
        if palavras_antes >= 8 and reacao_depois and conteudo_max >= 0.3:
            score += 6
            avisos.append("Estrutura completa: contexto antes, acontecimento e reação depois")
        else:
            if palavras_antes < 4:
                score -= 6
                avisos.append("⚠️ Pouco contexto antes do pico")
            if not reacao_depois:
                score -= 6
                avisos.append("⚠️ Sem reação/desfecho depois do pico")
        # gritaria sem conteúdo
        if float(energia[a:b].mean()) > 0.35 and conteudo_max < 0.35:
            score -= 10
            avisos.append("⚠️ Volume alto sem conteúdo identificado (gritaria) — nota reduzida")
        # repetição e excesso de palavrão
        rep = _repeticao(toks, start, end)
        if rep > 0.2:
            score -= min(15.0, 5 + 40 * (rep - 0.2))
            avisos.append(f"⚠️ Fala repetitiva ({int(rep * 100)}% de trechos repetidos) — nota reduzida")
        n_pal = sum(1 for w, s0, e0 in toks if start <= s0 <= end)
        # v4 (S5): conversa operacional (salves, chat, PC/FPS…) — medida por FRASE: uma palavra
        # solta ("PC") ao lado de uma reação não derruba o corte; frases operacionais dominando, sim
        op_fr = text["por_segundo"].get("operacional_frase")
        if op_fr is not None:
            fala_s = np.asarray(text["por_segundo"].get("cobertura_fala", [1.0] * n), float)[a:b] > 0.15
            frac_op = float(np.asarray(op_fr, float)[a:b][fala_s].mean()) if fala_s.any() else 0.0
            if frac_op > 0.25:
                score -= min(18.0, 6 + 40 * (frac_op - 0.25))
                avisos.append(f"⚠️ Conversa operacional da live ({frac_op * 100:.0f}% da fala) — nota reduzida")
        else:
            op_hits = sum(h.get("peso", 1.0) for h in text["ocorrencias"]
                          if h["cat"] == "operacional" and start <= h["t"] <= end)
            if n_pal and op_hits / n_pal > 0.04:
                score -= min(18.0, 6 + 60 * (op_hits / n_pal - 0.04))
                avisos.append("⚠️ Conversa operacional da live (salves/chat/PC) — nota reduzida")
        if n_pal and float(palavrao[a:b].sum()) / 3 / n_pal > 0.06:  # cada palavrão soma ~3 no kernel
            score -= 5
            avisos.append("⚠️ Muito palavrão em relação à fala — nota reduzida")
        # sem evidência de conteúdo na fala: nota limitada (áudio/imagem sozinhos não bastam)
        if conteudo_max < 0.25:
            score = min(score, 50.0)
            avisos.append("⚠️ Sem evidência de conteúdo na fala — nota limitada a 50")
        if max(text["por_segundo"]["pedido_clipe"][a:b] or [0]) > 0:
            score += 5
        eng = np.asarray(text["por_segundo"].get("engajamento", [0] * n)[a:b], float)
        if eng.size and eng.max() > 0:
            score -= 12 + 30 * float((eng > 0).mean())
        score = float(np.clip(score, 0, 100))
        if score < cfg.min_score:
            continue
        cats = {k: round(float(np.max(v[a:b])), 2) for k, v in f["categorias"].items()}
        cat = max(cats, key=cats.get)
        motivos = _reasons(f, audio, visual, text, a, b) + avisos
        if cfg.limit_seconds and end >= duration - 1.5 and any(e >= duration - 0.5 for _, e in segs):
            motivos.append("⚠️ Termina no limite do trecho analisado — a fala continua depois")
        clips.append({
            "inicio": start, "fim": end, "duracao": round(end - start, 2), "pico": float(p),
            "pontuacao": int(round(score)),
            "categoria": cat, "categoria_rotulo": ROTULOS[cat],
            "categorias": cats,
            "faixas": faixas,
            "faixas_concordando": int(ativas),
            "motivos": motivos,
            "trecho": _excerpt(transcript, start, end),
            "status": "pendente",
            "ajuste_manual": None,
        })
    clips.sort(key=lambda c: -c["pontuacao"])
    clips = clips[: cfg.max_candidates]
    for i, c in enumerate(clips, 1):
        c["id"] = f"c{i:02d}"
    return clips
