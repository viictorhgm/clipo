"""Detecção da caixa da webcam por ROSTO PERSISTENTE + BORDAS FIXAS (corrige o caso do minimapa).

Erro que motivou (2026-11-19): a medição só por bordas fixas escolheu o MINIMAPA do GTA (também tem bordas
fixas) como webcam. Agora:
  1. procura rostos em várias amostras do vídeo; o rosto da webcam fica PARADO no mesmo lugar (rostos do jogo se
     mexem; o minimapa não tem rosto) → agrupa por posição e fica com o grupo mais frequente e mais estável;
  2. em volta desse rosto, acha as bordas fixas (mínimo do gradiente entre amostras) → caixa da webcam;
  3. confiança = fração de amostras com o rosto no grupo; abaixo do limite, testa os planos CONHECIDOS do criador
     (`PLANOS_CONHECIDOS`) pelo mesmo critério; se nada passar → status "revisar" (nunca chuta).
Saída em frações do quadro (x, y, w, h), igual aos planos do renderizador.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from .config import bin_path

LARG, ALT = 960, 540                         # análise em meia resolução (memória e tempo)
MIN_CONF = 0.25
PLANOS_CONHECIDOS = {                        # caixas medidas e conferidas visualmente (frações do quadro)
    "kosky": {"topo-esquerda": [0.002, 0.002, 0.2333, 0.2324], "meio-esquerda": [0.002, 0.2981, 0.2333, 0.2324]},
    "tonyboy": {"direita": [0.7797, 0.4194, 0.2129, 0.216]},
}


def amostras(path: str | Path, dur: float, k: int = 10) -> list[np.ndarray]:
    out = []
    for t in np.linspace(min(1.0, dur * 0.05), max(0.0, dur - 1.0), k):
        raw = subprocess.run([bin_path("ffmpeg"), "-v", "error", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                              "-vf", f"scale={LARG}:{ALT}", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                             capture_output=True).stdout
        if len(raw) == LARG * ALT:
            out.append(np.frombuffer(raw, np.uint8).reshape(ALT, LARG))
    return out


def rostos(frames: list[np.ndarray]) -> list[list[list[float]]]:
    from .video_signals import _detect_faces, _face_detector

    front, prof = _face_detector()
    return [_detect_faces(f, front, prof) for f in frames]


def grupo_persistente(faces: list[list[list[float]]], raio: float = 0.06) -> tuple[list[float] | None, float]:
    """Rosto que aparece mais vezes no MESMO lugar. Devolve (caixa média do rosto, fração de amostras)."""
    pontos = [(i, b) for i, fs in enumerate(faces) for b in fs]
    melhor, melhor_n = None, 0
    for _, b in pontos:
        cx, cy = b[0] + b[2] / 2, b[1] + b[3] / 2
        membros = {}
        for i, c in pontos:
            if abs(c[0] + c[2] / 2 - cx) < raio and abs(c[1] + c[3] / 2 - cy) < raio:
                membros.setdefault(i, c)
        if len(membros) > melhor_n:
            melhor_n, melhor = len(membros), np.mean(list(membros.values()), axis=0).tolist()
    return melhor, melhor_n / max(1, len(faces))


def bordas_fixas(frames: list[np.ndarray], q: float = 20) -> tuple[np.ndarray, np.ndarray]:
    """Bordas que persistem: percentil baixo do gradiente entre amostras (o mínimo puro some se UMA amostra
    tiver a tela trocada/coberta)."""
    fs = [f.astype(np.float32) for f in frames]
    gx = np.percentile(np.stack([np.abs(np.diff(f, axis=1)) for f in fs]), q, axis=0)
    gy = np.percentile(np.stack([np.abs(np.diff(f, axis=0)) for f in fs]), q, axis=0)
    return gx, gy


def com_rosto_em(rosto: list[float], faces: list[list[list[float]]], raio: float = 0.06) -> list[int]:
    cx, cy = rosto[0] + rosto[2] / 2, rosto[1] + rosto[3] / 2
    return [i for i, fs in enumerate(faces)
            if any(abs(b[0] + b[2] / 2 - cx) < raio and abs(b[1] + b[3] / 2 - cy) < raio for b in fs)]


def _picos(perfil: np.ndarray, k: int = 6, minimo: float = 6.0) -> list[int]:
    idx = [int(i) for i in np.argsort(perfil)[::-1][: k * 4] if perfil[i] >= minimo]
    sel: list[int] = []
    for i in idx:                                   # picos distintos (≥ 4 px de distância)
        if all(abs(i - j) >= 4 for j in sel):
            sel.append(i)
        if len(sel) == k:
            break
    return sel


def salto_v(S: np.ndarray, x: int, a: int, b: int, lado: int) -> float:
    """Variação temporal FORA menos DENTRO de um lado vertical (lado=-1: fora é à esquerda)."""
    if x <= 8 or x >= LARG - 8:
        return 0.0
    fora = S[a:b, x - 8:x - 2] if lado < 0 else S[a:b, x + 2:x + 8]
    dentro = S[a:b, x + 2:x + 8] if lado < 0 else S[a:b, x - 8:x - 2]
    return float(fora.mean() - dentro.mean())


def salto_h(S: np.ndarray, y: int, a: int, b: int, lado: int) -> float:
    if y <= 8 or y >= ALT - 8:
        return 0.0
    fora = S[y - 8:y - 2, a:b] if lado < 0 else S[y + 2:y + 8, a:b]
    dentro = S[y + 2:y + 8, a:b] if lado < 0 else S[y - 8:y - 2, a:b]
    return float(fora.mean() - dentro.mean())


def caixa_em_volta(rosto: list[float], gx: np.ndarray, gy: np.ndarray,
                   S: np.ndarray | None = None) -> list[float] | None:
    """Melhor RETÂNGULO de bordas fixas em volta do rosto: combina candidatos dos 4 lados e pontua cada
    retângulo pela força média de borda ao longo dos lados INTEIROS (linhas do cenário raramente cobrem o lado
    todo) e pela proporção perto de 16:9. A borda do quadro conta como lado."""
    fx, fy, fw, fh = rosto[0] * LARG, rosto[1] * ALT, rosto[2] * LARG, rosto[3] * ALT
    y0, y1 = int(max(0, fy - fh)), int(min(ALT - 1, fy + 2 * fh))
    x0, x1 = int(max(0, fx - fw)), int(min(LARG - 1, fx + 2 * fw))
    esq = [0] + [int(fx) - i for i in _picos(gx[y0:y1, : int(fx)].mean(axis=0)[::-1])]
    dir_ = [LARG] + [int(fx + fw) + i + 1 for i in _picos(gx[y0:y1, int(fx + fw):].mean(axis=0))]
    cima = [0] + [int(fy) - i for i in _picos(gy[: int(fy), x0:x1].mean(axis=1)[::-1])]
    baixo = [ALT] + [int(fy + fh) + i + 1 for i in _picos(gy[int(fy + fh):, x0:x1].mean(axis=1))]
    BORDA_QUADRO = 20.0

    def lado_v(x: int, a: int, b: int) -> float:
        return BORDA_QUADRO if x <= 0 or x >= LARG else float(gx[a:b, min(x, LARG - 2)].mean())

    def lado_h(y: int, a: int, b: int) -> float:
        return BORDA_QUADRO if y <= 0 or y >= ALT else float(gy[min(y, ALT - 2), a:b].mean())

    melhor, nota_max = None, -1e9
    for L in esq:
        for R in dir_:
            w = R - L
            if w < 2 * fw or w > 0.6 * LARG:
                continue
            for T in cima:
                for B in baixo:
                    h = B - T
                    if h < 1.5 * fh or h > 0.6 * ALT:
                        continue
                    prop = (w / LARG * 1920) / (h / ALT * 1080)
                    if not 1.3 <= prop <= 2.3:
                        continue
                    lados = [lado_v(L, T, B), lado_v(R, T, B), lado_h(T, L, R), lado_h(B, L, R)]
                    nota = float(np.mean(lados)) + 0.5 * min(lados) - 12 * abs(np.log(prop / (16 / 9)))
                    if S is not None:                       # fora muda (jogo), dentro quase não (quarto)
                        nota += 0.6 * (salto_v(S, L, T, B, -1) + salto_v(S, R, T, B, +1)
                                       + salto_h(S, T, L, R, -1) + salto_h(S, B, L, R, +1))
                    if nota > nota_max:
                        nota_max, melhor = nota, [L / LARG, T / ALT, w / LARG, h / ALT]
    return melhor


def iou(a: list[float], b: list[float]) -> float:
    ax1, ay1, bx1, by1 = a[0] + a[2], a[1] + a[3], b[0] + b[2], b[1] + b[3]
    iw = max(0.0, min(ax1, bx1) - max(a[0], b[0]))
    ih = max(0.0, min(ay1, by1) - max(a[1], b[1]))
    inter = iw * ih
    return inter / max(1e-9, a[2] * a[3] + b[2] * b[3] - inter)


def previa(path: str | Path, t: float, caixa: list[float], saida: Path) -> Path:
    """Quadro com a caixa desenhada — conferência visual ANTES do render final."""
    W, H = 1920, 1080
    x, y, w, h = (int(caixa[0] * W), int(caixa[1] * H), int(caixa[2] * W), int(caixa[3] * H))
    subprocess.run([bin_path("ffmpeg"), "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(path), "-frames:v", "1",
                    "-vf", f"scale={W}:{H},drawbox=x={x}:y={y}:w={w}:h={h}:color=red:t=6,scale=960:-1", str(saida)],
                   check=True)
    return Path(saida)


def fracao_com_rosto(caixa: list[float], faces: list[list[list[float]]]) -> float:
    x, y, w, h = caixa
    dentro = sum(1 for fs in faces if any(x <= b[0] + b[2] / 2 <= x + w and y <= b[1] + b[3] / 2 <= y + h for b in fs))
    return dentro / max(1, len(faces))


def detectar(path: str | Path, dur: float, criador: str | None = None, k: int = 10) -> dict:
    frames = amostras(path, dur, k)
    faces = rostos(frames)
    rosto, conf = grupo_persistente(faces)
    if rosto is not None and conf >= MIN_CONF:
        uso = com_rosto_em(rosto, faces)
        gx, gy = bordas_fixas([frames[i] for i in uso] if len(uso) >= 3 else frames)
        sel = [frames[i] for i in uso] if len(uso) >= 3 else frames
        S = np.std(np.stack([f.astype(np.float32) for f in sel]), axis=0)
        caixa = caixa_em_volta(rosto, gx, gy, S)
        if caixa is not None:
            out = {"status": "ok", "metodo": "rosto+bordas", "webcam": [round(v, 4) for v in caixa],
                   "confianca": round(conf, 2), "rosto": [round(v, 4) for v in rosto]}
            # âncora: se parecer com um plano JÁ CONFERIDO do criador, usa o plano exato
            if criador in PLANOS_CONHECIDOS:
                nome, plano = max(PLANOS_CONHECIDOS[criador].items(), key=lambda kv: iou(kv[1], caixa))
                if iou(plano, caixa) >= 0.5:
                    out.update(metodo=f"rosto+bordas → plano conhecido ({criador}: {nome})", webcam=plano,
                               iou_com_plano=round(iou(plano, caixa), 2))
            return out
    # plano conhecido do criador que contém o rosto na maior parte das amostras
    if criador and criador in PLANOS_CONHECIDOS:
        cand = sorted(((fracao_com_rosto(c, faces), nome, c) for nome, c in PLANOS_CONHECIDOS[criador].items()), reverse=True)
        if cand and cand[0][0] >= MIN_CONF:
            f, nome, c = cand[0]
            return {"status": "ok", "metodo": f"plano conhecido ({criador}: {nome})", "webcam": c, "confianca": round(f, 2)}
    return {"status": "revisar", "metodo": "nenhum", "webcam": None, "confianca": round(conf, 2),
            "motivo": "rosto persistente não encontrado com confiança — conferir manualmente antes do render"}
