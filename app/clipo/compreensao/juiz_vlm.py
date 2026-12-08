"""Juiz semântico MULTIMODAL (Qwen3-VL-4B, local, MLX) — EXPERIMENTAL, isolado do motor v4.

Duas metades, para manter o modelo fora da .venv do CLIPØ:
  1. preparar()  (roda na .venv)       → pacote por candidato: quadros do jogo (com a webcam do streamer visível),
                                         contexto ANTES e DEPOIS, fala do streamer marcada no tempo, falas de
                                         personagem marcadas como [jogo], picos de volume.
  2. juiz_vlm_worker.py (roda em .clipo/venvs/vlm) → carrega o modelo UMA vez, responde às 7 perguntas em JSON,
                                         grava resposta-<versão>.json no pacote (cache; retomável).
  3. ler()/nota() (roda na .venv)      → lê as respostas e calcula a ordem.

O juiz NÃO decide sozinho: o resultado é uma lista para aprovação humana. Nenhum vídeo é gerado aqui.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / ".clipo/cache/juiz"
VENV = ROOT / ".clipo/venvs/vlm/bin/python"
WORKER = Path(__file__).with_name("juiz_vlm_worker.py")
MODELO = next(iter(sorted((ROOT / ".clipo/modelos/hf/hub/models--mlx-community--Qwen3-VL-4B-Instruct-8bit/snapshots")
                          .glob("*"))), None) if (ROOT / ".clipo/modelos/hf/hub").exists() else None
FFMPEG = "/opt/homebrew/bin/ffmpeg"

ANTES_S = 25.0      # contexto antes do início do candidato (piadas que dependem do que veio antes)
DEPOIS_S = 6.0      # olhar um pouco depois do fim (desfecho cortado?)
N_DENTRO = 8        # quadros dentro do candidato
LARG, ALT = 640, 360


_DUR: dict = {}


def duracao(video: Path) -> float:
    if video not in _DUR:
        _DUR[video] = float(subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries",
                                            "format=duration", "-of", "csv=p=0", str(video)],
                                           capture_output=True, text=True).stdout.strip() or 1e9)
    return _DUR[video]


PASSO_GRADE = 2.0


def grade(video: Path) -> Path:
    """Um quadro a cada PASSO_GRADE s, numa única decodificação (VideoToolbox). Cache por vídeo."""
    d = CACHE / "grade" / video.stem
    ok = d / "pronto"
    if not ok.exists():
        d.mkdir(parents=True, exist_ok=True)
        subprocess.run([FFMPEG, "-v", "error", "-y", "-hwaccel", "videotoolbox", "-i", str(video), "-vf",
                        f"fps=1/{PASSO_GRADE}:start_time=0,scale={LARG}:{ALT}", "-q:v", "3", "-start_number", "0",
                        str(d / "g%05d.jpg")], check=True)
        ok.write_text("ok")
    return d


def _quadro(video: Path, t: float, destino: Path) -> None:
    if destino.exists():
        return
    t = min(t, duracao(video) - 0.5)
    g = CACHE / "grade" / video.stem
    if (g / "pronto").exists():                                  # quadro mais próximo da grade (±1 s)
        f = g / f"g{int(round(t / PASSO_GRADE)):05d}.jpg"
        if not f.exists():
            f = max(g.glob("g*.jpg"))
        destino.write_bytes(f.read_bytes())
        return
    for tt in (t, t - 2, t - 6):                        # perto do fim do arquivo: recua até achar um quadro
        subprocess.run([FFMPEG, "-v", "quiet", "-y", "-ss", f"{max(0.0, tt):.2f}", "-i", str(video), "-frames:v", "1",
                        "-vf", f"scale={LARG}:{ALT}", "-q:v", "3", str(destino)])
        if destino.exists():
            return
    raise RuntimeError(f"sem quadro em {t:.1f}s de {video.name}")


def tempos_quadros(a: float, b: float, antes_s: float = ANTES_S, n_dentro: int = N_DENTRO) -> list[tuple[str, float]]:
    ts = [("antes", a - antes_s), ("antes", a - antes_s / 2.5)] if antes_s > 0 else []
    ts += [("dentro", a + (k + 0.5) * (b - a) / n_dentro) for k in range(n_dentro)]
    ts += [("depois", b + DEPOIS_S / 2)]
    return [(q, max(0.0, t)) for q, t in ts]


def _fala(transcricao: dict, a: float, b: float, rms: np.ndarray | None, passo: float = 0.5,
          antes_s: float = ANTES_S) -> str:
    linhas = []
    for s in transcricao["segmentos"]:
        if a - antes_s - (5 if antes_s > 0 else 0) <= s["start"] <= b + DEPOIS_S:
            quem = {"personagem_provavel": "[personagem do jogo] ", "incerto": "[?] "}.get(s.get("fonte"), "")
            zona = "ANTES " if s["start"] < a else ("DEPOIS" if s["start"] > b else "      ")
            linhas.append(f"{zona} {s['start'] - a:+6.1f}s  {quem}{s['text'].strip()}")
    if rms is not None and len(rms):
        i0, i1 = int(max(0, a - antes_s) / passo), int(min(len(rms) * passo, b + DEPOIS_S) / passo)
        seg = rms[i0:i1].astype(float)
        if len(seg):
            ref = np.median(rms.astype(float))
            altos = [i0 + i for i in np.flatnonzero(seg > ref + 12)]
            if altos:
                marcas, ult = [], -99
                for i in altos:
                    if i * passo - ult > 3:
                        marcas.append(f"{i * passo - a:+.0f}s")
                    ult = i * passo
                linhas.append("(volume muito alto — grito/explosão — em: " + ", ".join(marcas[:12]) + ")")
    return "\n".join(linhas) if linhas else "(sem fala transcrita)"


def preparar(video: Path, transcricao: dict, a: float, b: float, rms: np.ndarray | None = None,
             rotulo: str = "", antes_s: float = ANTES_S, n_dentro: int = N_DENTRO) -> Path:
    """Cria (ou reaproveita) o pacote do candidato [a, b] do vídeo. Retorna a pasta.
    antes_s: segundos de contexto anterior mostrados ao juiz (0 = sem contexto, para o teste de dependência)."""
    sufixo = ("" if antes_s == ANTES_S else f"-antes{antes_s:.0f}") + ("" if n_dentro == N_DENTRO else f"-q{n_dentro}")
    d = CACHE / "pacotes" / video.stem / f"{a:07.1f}-{b:07.1f}{sufixo}"
    d.mkdir(parents=True, exist_ok=True)
    qs = []
    for k, (zona, t) in enumerate(tempos_quadros(a, b, antes_s, n_dentro)):
        f = d / f"q{k:02d}.jpg"
        _quadro(video, t, f)
        qs.append({"arquivo": f.name, "zona": zona, "t_rel": round(t - a, 1)})
    entrada = {"video": str(video), "inicio": a, "fim": b, "duracao": round(b - a, 1), "quadros": qs,
               "fala": _fala(transcricao, a, b, rms, antes_s=antes_s), "rotulo_interno": rotulo}
    (d / "entrada.json").write_text(json.dumps(entrada, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def versao_prompt(caminho: Path, rep: float = 0.0) -> str:
    return hashlib.sha256(caminho.read_bytes() + (f"rep={rep}".encode() if rep else b"") + b"prob1").hexdigest()[:10]


def julgar(pacotes: list[Path], prompt: Path, max_tokens: int = 700, log: Path | None = None, rep: float = 0.0) -> None:
    """Roda o executor no ambiente isolado (bloqueante). Pacotes já respondidos nesta versão são pulados."""
    lista = CACHE / "fila.txt"
    lista.write_text("\n".join(str(p) for p in pacotes))
    cmd = [str(VENV), str(WORKER), "--modelo", str(MODELO), "--prompt", str(prompt), "--fila", str(lista),
           "--max-tokens", str(max_tokens), "--rep", str(rep)]
    env = {"HF_HUB_OFFLINE": "1", "HF_HOME": str(ROOT / ".clipo/modelos/hf"), "PATH": "/usr/bin:/bin",
           "TOKENIZERS_PARALLELISM": "false"}
    with open(log or (CACHE / "worker.log"), "a") as lg:
        r = subprocess.run(cmd, env=env, stdout=lg, stderr=subprocess.STDOUT)
    if r.returncode == 3:
        raise Pausado("execução pausada com segurança (temperatura/memória/PARAR); o feito está no cache — "
                      "rode o mesmo comando de novo para continuar")
    if r.returncode:
        raise subprocess.CalledProcessError(r.returncode, cmd)


class Pausado(RuntimeError):
    """O executor parou com segurança; nada se perde (o cache guarda cada item concluído)."""


def ler(pacote: Path, versao: str) -> dict | None:
    f = pacote / f"resposta-{versao}.json"
    return json.loads(f.read_text()) if f.exists() else None


PESOS = {"gancho": 25, "interesse": 25, "humor": 20, "clareza": 15, "desfecho": 15}


def nota_editorial(r: dict) -> float:
    """Nota 0–10 com os pesos do usuário a partir das notas do modelo (0 se a resposta não pôde ser lida)."""
    n = ((r or {}).get("json") or {}).get("notas") or {}
    try:
        return sum(PESOS[k] * float(n.get(k, 0)) for k in PESOS) / 100
    except (TypeError, ValueError):
        return 0.0


def decisao(r: dict) -> str:
    v = str(((r or {}).get("json") or {}).get("publicar", "")).strip().lower()
    return "sim" if v.startswith("sim") else ("nao" if v.startswith(("não", "nao")) else "incerto")


def p_sim(r: dict) -> float:
    """Probabilidade que o modelo dá a 'publicar = sim' (contínua; mais estável que o sim/não escrito)."""
    return float(((r or {}).get("prob") or {}).get("p_sim", 0.0))


def nota_esperada(r: dict) -> float:
    """Nota editorial (pesos do usuário) a partir do VALOR ESPERADO de cada nota (distribuição dos dígitos)."""
    pr = (r or {}).get("prob") or {}
    if not all(f"esp_{k}" in pr for k in PESOS):
        return nota_editorial(r)
    return sum(PESOS[k] * pr[f"esp_{k}"] for k in PESOS) / 100
