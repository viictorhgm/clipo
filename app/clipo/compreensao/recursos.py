"""Proteção de recursos para o executor do modelo (roda em qualquer Python; sem dependências do CLIPØ).

- UM modelo por vez: trava exclusiva em .clipo/cache/juiz/modelo.lock (um 2º executor espera ou desiste).
- Antes de cada item, confere: estado térmico do macOS (NSProcessInfo.thermalState), aviso térmico do pmset,
  pressão de memória do kernel, memória livre e swap livre. Se algo passar do limite: pausa e espera esfriar/aliviar;
  se não aliviar em ESPERA_MAX_S, encerra com segurança (código 3) — o que já foi feito fica no cache.
- Pausa de descanso a cada N itens (ciclo de trabalho), para não manter o Mac em carga máxima contínua.
- Interrupção segura: arquivo .clipo/cache/juiz/PARAR ou sinal TERM/INT → termina o item atual e sai (código 3).
- Nunca usa caffeinate: se o Mac dormir, o trabalho simplesmente para e é retomado depois do cache.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import fcntl
import json
import re
import signal
import subprocess
import time
from pathlib import Path

DIR = Path(__file__).resolve().parents[3] / ".clipo/cache/juiz"
ARQ_PARAR = DIR / "PARAR"
ARQ_ESTADO = DIR / "estado.json"
TRAVA = DIR / "modelo.lock"

LIMITES = {
    "termico_max": 0,          # 0 normal · 1 razoável (ventoinha subindo) · 2 sério · 3 crítico → pausa a partir de 1
    "pressao_max": 1,          # kern.memorystatus_vm_pressure_level: 1 normal · 2 aviso · 4 crítico
    "livre_min_pct": 15,       # kern.memorystatus_level
    "swap_livre_min_mb": 300,
}
PAUSA_S = 90                   # espera entre checagens quando algo está acima do limite
ESPERA_MAX_S = 20 * 60         # depois disso, encerra com segurança
DESCANSO_CADA = 25             # itens
DESCANSO_S = 45
INTERVALO_S = 1.5              # folga mínima entre itens

CODIGO_PAUSADO = 3
_parar = {"sinal": False}


def _termico() -> int:
    try:
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary("/System/Library/Frameworks/Foundation.framework/Foundation")
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.sel_registerName.restype = ctypes.c_void_p
        msg = objc.objc_msgSend
        msg.restype = ctypes.c_void_p
        msg.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        pi = msg(objc.objc_getClass(b"NSProcessInfo"), objc.sel_registerName(b"processInfo"))
        msg.restype = ctypes.c_long
        return int(msg(pi, objc.sel_registerName(b"thermalState")))
    except Exception:
        return -1                                      # indisponível


def _sysctl(nome: str) -> str:
    return subprocess.run(["/usr/sbin/sysctl", "-n", nome], capture_output=True, text=True).stdout.strip()


def estado() -> dict:
    e = {"termico": _termico()}
    try:
        t = subprocess.run(["/usr/bin/pmset", "-g", "therm"], capture_output=True, text=True, timeout=5).stdout.lower()
        lim = re.search(r"cpu_speed_limit\s*=\s*(\d+)", t)
        e["aviso_pmset"] = (("warning level" in t and "no thermal warning" not in t)
                            or bool(lim and int(lim.group(1)) < 100))
    except Exception:
        e["aviso_pmset"] = False
    try:
        e["pressao"] = int(_sysctl("kern.memorystatus_vm_pressure_level") or 1)
        e["livre_pct"] = int(_sysctl("kern.memorystatus_level") or 100)
        m = re.search(r"free = ([\d.]+)M", _sysctl("vm.swapusage"))
        e["swap_livre_mb"] = float(m.group(1)) if m else 1e9
    except Exception:
        e.update(pressao=1, livre_pct=100, swap_livre_mb=1e9)
    return e


def problemas(e: dict) -> list[str]:
    p = []
    if e["termico"] > LIMITES["termico_max"]:
        p.append(f"temperatura elevada (estado térmico {e['termico']})")
    if e.get("aviso_pmset"):
        p.append("aviso térmico do macOS")
    if e["pressao"] > LIMITES["pressao_max"]:
        p.append(f"pressão de memória (nível {e['pressao']})")
    if e["livre_pct"] < LIMITES["livre_min_pct"]:
        p.append(f"pouca memória livre ({e['livre_pct']}%)")
    if e["swap_livre_mb"] < LIMITES["swap_livre_min_mb"]:
        p.append(f"swap quase cheio ({e['swap_livre_mb']:.0f} MB livres)")
    return p


def gravar_estado(**kw) -> None:
    try:
        ARQ_ESTADO.write_text(json.dumps({"quando": time.strftime("%Y-%m-%d %H:%M:%S"), **kw}, ensure_ascii=False, indent=1))
    except OSError:
        pass


def instalar_sinais() -> None:
    def h(signum, frame):
        _parar["sinal"] = True                         # termina o item atual e sai
    signal.signal(signal.SIGTERM, h)
    signal.signal(signal.SIGINT, h)


def deve_parar() -> str | None:
    if _parar["sinal"]:
        return "sinal de interrupção recebido"
    if ARQ_PARAR.exists():
        return f"arquivo {ARQ_PARAR.name} encontrado"
    return None


def aguardar(log=print, contexto: str = "") -> bool:
    """Espera os recursos voltarem ao normal. True = pode continuar; False = encerrar com segurança."""
    t0 = time.time()
    while True:
        if deve_parar():
            return False
        e = estado()
        p = problemas(e)
        if not p:
            return True
        if time.time() - t0 > ESPERA_MAX_S:
            log(f"recursos não aliviaram em {ESPERA_MAX_S // 60} min ({'; '.join(p)}) — encerrando com segurança")
            gravar_estado(status="encerrado_por_recursos", motivo=p, contexto=contexto, recursos=e)
            return False
        log(f"PAUSA {PAUSA_S}s: {'; '.join(p)}")
        gravar_estado(status="pausado", motivo=p, contexto=contexto, recursos=e)
        for _ in range(PAUSA_S):
            if deve_parar():
                return False
            time.sleep(1)


class Trava:
    """Garante um único executor de modelo por vez (entre processos)."""

    def __init__(self, esperar_s: float = 0):
        self.esperar_s, self.fh = esperar_s, None

    def __enter__(self):
        DIR.mkdir(parents=True, exist_ok=True)
        self.fh = open(TRAVA, "w")
        t0 = time.time()
        while True:
            try:
                fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except BlockingIOError:
                if time.time() - t0 >= self.esperar_s:
                    raise SystemExit("outro executor do modelo já está rodando — execução estritamente sequencial")
                time.sleep(5)

    def __exit__(self, *a):
        fcntl.flock(self.fh, fcntl.LOCK_UN)
        self.fh.close()
