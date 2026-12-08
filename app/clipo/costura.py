"""Costura de clipes sobrepostos — recupera contexto que ficou FORA de um clipe (ex.: clipe da Kick cortado
por espectador em cima da ação).

1. `vizinhos`: candidatos pela hora de criação (só uma pista; a Kick não informa o trecho exato da live).
2. `alinhar`: confirma pelo ÁUDIO — envelope de energia (busca grossa em qualquer deslocamento) e depois forma
   de onda (refino). Só aceita com correlação alta (mesmo áudio), senão devolve None.
3. `costurar`: gera uma fonte contínua = começo do vizinho + clipe original (reencode de alta qualidade, sem
   tocar nos arquivos originais). Nunca sobrescreve.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from .config import bin_path

SR = 8000
ENV_HZ = 100
MIN_CORR_FINA = 0.85        # forma de onda: acima disso é o mesmo áudio


def vizinhos(entradas: list[dict], alvo: dict, antes_s: float = 900, depois_s: float = 300) -> list[dict]:
    """Clipes do mesmo canal criados perto do alvo (pista para achar contexto antes/depois)."""
    t = alvo["timestamp"]
    return sorted((e for e in entradas if e["id"] != alvo["id"] and t - antes_s <= e["timestamp"] <= t + depois_s),
                  key=lambda e: e["timestamp"])


def ler_audio(p: Path, sr: int = SR) -> np.ndarray:
    raw = subprocess.run([bin_path("ffmpeg"), "-v", "error", "-i", str(p), "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def _env(x: np.ndarray, sr: int = SR) -> np.ndarray:
    hop = sr // ENV_HZ
    n = len(x) // hop
    if n == 0:
        return np.zeros(0)
    e = np.log1p(np.abs(x[: n * hop]).reshape(n, hop).mean(1) * 100)
    return (e - e.mean()) / (e.std() + 1e-9)


def alinhar(a: np.ndarray, b: np.ndarray, sr: int = SR, trecho_s: float = 12.0) -> dict | None:
    """Onde o início de `b` cai dentro de `a` (segundos; negativo = b começa antes de a).
    Testa os dois sentidos (b dentro de a e a dentro de b)."""
    def um_sentido(x, y):
        ex, ey = _env(x, sr), _env(y, sr)
        k = int(min(len(ey), trecho_s * ENV_HZ))
        if k < 3 * ENV_HZ or len(ex) < k:
            return None
        c = np.correlate(ex, ey[:k], mode="valid") / k
        i = int(np.argmax(c))
        grosso = i / ENV_HZ
        # refino na forma de onda (±0,1 s)
        alvo_y = y[: int(min(len(y), trecho_s * sr))]
        melhor = (-1.0, grosso)
        for d in np.arange(-0.1, 0.1, 1 / sr * 2):
            s = int(round((grosso + d) * sr))
            if s < 0 or s + len(alvo_y) > len(x):
                continue
            w = x[s: s + len(alvo_y)]
            r = float(np.dot(w, alvo_y) / (np.linalg.norm(w) * np.linalg.norm(alvo_y) + 1e-9))
            if r > melhor[0]:
                melhor = (r, grosso + d)
        return {"offset": round(float(melhor[1]), 3), "corr_fina": round(melhor[0], 3), "corr_grossa": round(float(c[i]), 3)}

    r = um_sentido(a, b)
    if r and r["corr_fina"] >= MIN_CORR_FINA:
        return r
    r2 = um_sentido(b, a)                       # a começa dentro de b → b começa antes de a
    if r2 and r2["corr_fina"] >= MIN_CORR_FINA:
        return {**r2, "offset": -r2["offset"]}
    return None


def costurar(anterior: Path, clipe: Path, offset: float, saida: Path) -> Path:
    """`clipe` começa em `offset` s de `anterior`: saída = anterior[0:offset] + clipe inteiro (contínuo)."""
    saida = Path(saida)
    if saida.exists():
        raise FileExistsError(f"{saida} já existe — não vou sobrescrever.")
    saida.parent.mkdir(parents=True, exist_ok=True)
    graph = (f"[0:v]trim=0:{offset:.4f},setpts=PTS-STARTPTS[v0];[0:a]atrim=0:{offset:.4f},asetpts=PTS-STARTPTS[a0];"
             f"[1:v]setpts=PTS-STARTPTS[v1];[1:a]asetpts=PTS-STARTPTS[a1];"
             f"[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
    subprocess.run([bin_path("ffmpeg"), "-hide_banner", "-loglevel", "error", "-n", "-i", str(anterior), "-i", str(clipe),
                    "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium",
                    "-crf", "14", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                    str(saida)], check=True)
    return saida
