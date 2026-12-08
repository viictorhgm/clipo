"""MODO PRODUÇÃO — live recente e AUTORIZADA → candidatos → (revisão editorial) → até 5 cortes no layout clássico.

Não altera o motor v4 nem os resultados de desenvolvimento: só ORQUESTRA o que já existe, um passo pesado por vez.
  1. fonte    confere metadados (data real da TRANSMISSÃO, não só da publicação) e recusa vídeos de desenvolvimento.
  2. blocos   baixa a live em blocos de 30 min (+2 min de sobreposição), 1440p60, sem recompressão. Nunca sobrescreve.
  3. análise  por bloco: `clipo analisar --perfil gta6` (Whisper + sinais) e depois a linha do tempo de compreensão
              (CLIP) — nunca os dois ao mesmo tempo.
  Entre cada passo: `compreensao.recursos` (trava de execução única, pausa por temperatura/pressão de memória/swap,
  descanso entre blocos, parada segura com `touch .clipo/cache/juiz/PARAR`). Sem caffeinate. Tudo retomável: o que
  já existe (bloco baixado, pasta de análise, cache .npz) é pulado.

Uso:
  .venv/bin/python -m clipo.producao fonte  <url>                       → só metadados
  .venv/bin/python -m clipo.producao rodar  <url> --autorizado [--blocos 0-16]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import ROOT, bin_path
from .compreensao import recursos as R

SAIDA = ROOT / "PRODUCAO_RECENTE"
LIVES = ROOT / "01_Lives"
BLOCO_S, SOBRA_S = 1800, 120
ALTURA = 1440
DESCANSO_BLOCO_S = 60
PARCIAL_VIVO_S = 120
BRT = timezone(timedelta(hours=-3))

# Vídeos usados para desenvolver/calibrar ou já transformados em cortes — NUNCA fonte do modo produção.
FONTES_DESENVOLVIMENTO = {
    "FxieCip9ZA8": "live do Tony usada na calibração (b01–b17) e nos cortes já produzidos",
    "vE_4fsWDvR8": "Paulinho — testes do motor v2/v3",
    "qicAK6yHoYo": "BisteconeLive — teste de 30 min",
    "1CU9Q4qchRg": "compilação de terceiros — só análise",
    "x50ONQrBPRM": "Davy — Pé Grande / especial",
    "czLjal_UA9Q": "Davy — aliens / especial",
    "cxuF5siTUQw": "Paulinho — rodada de criadores",
    "X2rtbJJEvVE": "Paulinho — rodada de criadores",
    "gYCE3TsLfX8": "alanzoka — sem autorização",
    "0yhO15vKSRs": "vídeo explicativo descartado",
}


def _id(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|/live/|/shorts/)([\w-]{11})", url)
    return m.group(1) if m else url


def fonte(url: str) -> dict:
    import yt_dlp
    vid = _id(url)
    if vid in FONTES_DESENVOLVIMENTO:
        raise SystemExit(f"{vid} é material de desenvolvimento ({FONTES_DESENVOLVIMENTO[vid]}) — escolha uma live nova.")
    with yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "noplaylist": True}) as y:
        i = y.extract_info(f"https://www.youtube.com/watch?v={vid}", download=False)
    ts = i.get("release_timestamp") or i.get("timestamp")
    inicio = datetime.fromtimestamp(ts, BRT) if ts else None
    return {"id": vid, "url": f"https://www.youtube.com/watch?v={vid}", "titulo": i.get("title"),
            "canal": i.get("channel"), "live_status": i.get("live_status"),
            "transmissao_inicio_brt": inicio.strftime("%Y-%m-%d %H:%M") if inicio else None,
            "data_transmissao": inicio.strftime("%Y-%m-%d") if inicio else None,
            "publicado": i.get("upload_date"), "duracao_s": i.get("duration"),
            "resolucao_max": f"{i.get('height')}p{i.get('fps')}", "views_na_consulta": i.get("view_count"),
            "consultado_em": time.strftime("%Y-%m-%d %H:%M")}


def _slug(t: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:40]


def pasta_producao(f: dict) -> Path:
    return SAIDA / f"{f['data_transmissao']}-{_slug(f['canal'] or 'live')}-{_slug(f['titulo'] or f['id'])}-{f['id']}"


def blocos(dur: float) -> list[tuple[int, float, float]]:
    out, k = [], 0
    while k * BLOCO_S < dur:
        out.append((k, max(0.0, k * BLOCO_S - SOBRA_S), min(dur, (k + 1) * BLOCO_S)))
        k += 1
    return out


def _hm(s: float) -> str:
    return f"{int(s // 3600)}h{int(s % 3600 // 60):02d}"


def arquivo_bloco(f: dict, k: int, a: float, b: float) -> Path:
    return LIVES / f"{_slug(f['canal'] or 'live')}-{f['id']}-{f['data_transmissao']}" / f"b{k + 1:02d}-{_hm(a)}-{_hm(b)}.mp4"


class Ocupado(RuntimeError):
    """Outro processo já está baixando este bloco."""


def _trava_bloco(dst: Path):
    """Trava exclusiva POR BLOCO (fcntl): dois baixadores nunca trazem o mesmo bloco nem escrevem no mesmo parcial.
    A trava some sozinha se o processo morrer, então não existe trava 'presa'."""
    import fcntl
    fh = open(dst.with_suffix(".trava"), "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.close()
        raise Ocupado(dst.name)
    return fh


def _guardar_parciais_abandonados(dst: Path, log) -> None:
    """Parcial sem dono (processo morreu) NÃO é sobrescrito: é renomeado e fica guardado.
    Parcial alterado há menos de PARCIAL_VIVO_S está sendo escrito por alguém (mesmo sem trava) → Ocupado."""
    parc = [p for p in dst.parent.glob(dst.stem + ".parcial*") if ".abandonado-" not in p.name and ".duplicado" not in p.name]
    if any(time.time() - p.stat().st_mtime < PARCIAL_VIVO_S for p in parc):
        raise Ocupado(dst.name)
    for p in parc:
        novo = p.with_name(f"{p.name}.abandonado-{time.strftime('%Y%m%d-%H%M%S')}")
        p.rename(novo)
        log(f"parcial abandonado preservado: {novo.name}")


def baixar(f: dict, k: int, a: float, b: float, log=print) -> Path:
    import yt_dlp
    from yt_dlp.utils import download_range_func
    dst = arquivo_bloco(f, k, a, b)
    if dst.exists():
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    trava = _trava_bloco(dst)                          # levanta Ocupado se outro baixador está neste bloco
    try:
        if dst.exists():
            return dst
        _guardar_parciais_abandonados(dst, log)
        return _baixar_travado(f, k, a, b, dst, log)
    finally:
        trava.close()


def _baixar_travado(f: dict, k: int, a: float, b: float, dst: Path, log) -> Path:
    import yt_dlp
    from yt_dlp.utils import download_range_func
    tmp = dst.with_suffix(".parcial")
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "outtmpl": str(tmp) + ".%(ext)s",
            "format": f"bv*[height<={ALTURA}][fps>=50]+ba[ext=m4a]/bv*[height<={ALTURA}]+ba/b",
            "merge_output_format": "mp4", "download_ranges": download_range_func(None, [(a, b)]),
            "ffmpeg_location": str(Path(bin_path("ffmpeg")).parent), "retries": 10, "fragment_retries": 10}
    log(f"baixando bloco {k + 1} ({_hm(a)}–{_hm(b)})")
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(f["url"], download=True)
    feito = next(tmp.parent.glob(tmp.name + ".*mp4"))
    feito.rename(dst)
    dst.with_suffix(".json").write_text(json.dumps(
        {"url": f["url"], "id": f["id"], "titulo": f["titulo"], "canal": f["canal"], "inicio_live_s": a, "fim_live_s": b,
         "formato": info.get("format_id"), "altura": info.get("height"), "fps": info.get("fps"),
         "transmissao_inicio_brt": f["transmissao_inicio_brt"], "capturado_em": time.strftime("%Y-%m-%d %H:%M:%S")},
        ensure_ascii=False, indent=1))
    return dst


def pasta_analise(video: Path) -> Path | None:
    achadas = sorted((ROOT / "02_Cortes_IA").glob(f"{video.stem}-*-gta6"))
    achadas = [p for p in achadas if (p / "cortes.json").exists() and (p / "transcricao.json").exists()]
    return achadas[0] if achadas else None


def analisar(video: Path, log=print) -> Path:
    p = pasta_analise(video)
    if p:
        return p
    log(f"analisando {video.name} (Whisper + sinais, perfil gta6)")
    subprocess.run([str(ROOT / ".venv/bin/clipo"), "analisar", str(video), "--perfil", "gta6", "--autorizado"],
                   check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
    p = pasta_analise(video)
    if not p:
        raise RuntimeError(f"análise de {video.name} não gerou a pasta esperada")
    return p


def compreender(video: Path, cam: list[float] | None, log=print) -> Path:
    from .compreensao import linha_do_tempo as LT
    npz = LT.DIR / f"{video.stem}.v{LT.VERSAO}.npz"
    if not npz.exists():
        log(f"linha do tempo de compreensão de {video.name} (CLIP)")
        LT.extrair(video, video.stem, cam=cam, log=lambda *a: None)
    return npz


def _pausar_se_preciso(log, contexto) -> None:
    if R.deve_parar() or not R.aguardar(log, contexto):
        R.gravar_estado(status="parado", contexto=contexto)
        log(f"parado com segurança em: {contexto} — retome com o mesmo comando")
        sys.exit(R.CODIGO_PAUSADO)


def rodar(url: str, ks: list[int] | None, cam: list[float] | None, log=print) -> Path:
    f = fonte(url)
    base = pasta_producao(f)
    base.mkdir(parents=True, exist_ok=True)
    (base / "fonte.json").write_text(json.dumps(f, ensure_ascii=False, indent=1))
    R.instalar_sinais()
    estado = base / "estado_producao.json"
    st = json.loads(estado.read_text()) if estado.exists() else {"blocos": {}}
    def ordem():
        """Blocos já baixados primeiro (análise não fica ociosa esperando download); depois os demais, em ordem."""
        todos = [x for x in blocos(f["duracao_s"]) if ks is None or x[0] in ks]
        while True:
            pend = [x for x in todos if not st["blocos"].get(str(x[0] + 1), {}).get("pronto")]
            if not pend:
                return
            prontos = [x for x in pend if arquivo_bloco(f, *x).exists()]
            yield (prontos or pend)[0]

    with R.Trava(esperar_s=0):
        for k, a, b in ordem():
            reg = st["blocos"].setdefault(str(k + 1), {"inicio_live_s": a, "fim_live_s": b})
            t0 = time.time()
            for etapa in ("baixar", "analisar", "compreender"):
                _pausar_se_preciso(log, f"bloco {k + 1} · {etapa}")
                R.gravar_estado(status="trabalhando", contexto=f"produção bloco {k + 1} · {etapa}", recursos=R.estado())
                if etapa == "baixar":
                    reg["video"] = str(esperar_ou_baixar(f, k, a, b, log).relative_to(ROOT))
                elif etapa == "analisar":
                    reg["analise"] = str(analisar(ROOT / reg["video"], log).relative_to(ROOT))
                else:
                    reg["compreensao"] = str(compreender(ROOT / reg["video"], cam, log))
                estado.write_text(json.dumps(st, ensure_ascii=False, indent=1))
            reg.update(pronto=True, segundos=round(time.time() - t0), recursos_fim=R.estado())
            estado.write_text(json.dumps(st, ensure_ascii=False, indent=1))
            log(f"bloco {k + 1} pronto em {reg['segundos'] // 60} min — descanso {DESCANSO_BLOCO_S}s")
            for _ in range(DESCANSO_BLOCO_S):
                if R.deve_parar():
                    break
                time.sleep(1)
    R.gravar_estado(status="concluido", contexto=f"produção {f['id']}")
    return base


def esperar_ou_baixar(f: dict, k: int, a: float, b: float, log=print) -> Path:
    """Se o baixador adiantado (`acao baixar`) já está trazendo este bloco, espera por ele em vez de baixar de novo."""
    dst = arquivo_bloco(f, k, a, b)
    while not dst.exists():
        try:
            return baixar(f, k, a, b, log)
        except Ocupado:
            pass                                       # um baixador está trazendo este bloco: espera
        if R.deve_parar():
            _pausar_se_preciso(log, f"bloco {k + 1} · esperando download")
        time.sleep(10)
    return dst


def baixar_todos(url: str, ks: list[int] | None, log=print) -> None:
    """Baixador adiantado: só rede + cópia (sem modelo, sem recompressão) — roda à frente da análise."""
    f = fonte(url)
    R.instalar_sinais()
    for k, a, b in blocos(f["duracao_s"]):
        if ks is not None and k not in ks:
            continue
        if R.deve_parar():
            log("baixador parado com segurança")
            return
        try:
            baixar(f, k, a, b, log)
        except Ocupado:
            continue                                   # outro baixador já está trazendo este bloco


def _fala(tr: dict, a: float, b: float) -> str:
    return " ".join(("[jogo] " if s.get("fonte") == "personagem_provavel" else "") + s["text"].strip()
                    for s in tr["segmentos"] if a <= s["start"] < b)


def candidatos(base: Path, log=print) -> list[dict]:
    """Junta os candidatos dos dois detectores funcionais (v4 arcos gta6 + compreensão v2) de todos os blocos prontos,
    em tempo ABSOLUTO da live, sem duplicar a sobreposição entre blocos. É TRIAGEM: a escolha final é editorial."""
    import numpy as np
    from .compreensao import historia as H
    st = json.loads((base / "estado_producao.json").read_text())
    out = []
    for k, reg in sorted(st["blocos"].items(), key=lambda x: int(x[0])):
        if not reg.get("pronto"):
            continue
        an = ROOT / reg["analise"]
        off = reg["inicio_live_s"]
        tr = json.loads((an / "transcricao.json").read_text())
        for c in json.loads((an / "cortes.json").read_text()):
            out.append({"bloco": int(k), "origem": "v4", "ini_bloco": c["inicio"], "fim_bloco": c["fim"],
                        "nota_motor": c["pontuacao"], "categoria": c.get("categoria_rotulo")})
        lt = dict(np.load(reg["compreensao"]))
        for h in H.analisar_v2(lt, tr)[:12]:
            out.append({"bloco": int(k), "origem": "compreensao_v2", "ini_bloco": round(h.inicio, 2),
                        "fim_bloco": round(h.fim, 2), "nota_motor": round(h.nota * 10, 1), "categoria": h.motivo[:80]})
        for c in out:
            if c["bloco"] == int(k) and "fala" not in c:
                c["fala"] = _fala(tr, c["ini_bloco"] - 15, c["fim_bloco"] + 5)[:1500]
                c["analise"] = reg["analise"]
                c["inicio_live"], c["fim_live"] = round(off + c["ini_bloco"], 1), round(off + c["fim_bloco"], 1)
    # sobreposição entre blocos: mesmo trecho absoluto visto por dois blocos → fica o de maior nota
    out.sort(key=lambda c: -c["nota_motor"])
    final = []
    for c in out:
        if not any(d["origem"] == c["origem"] and min(d["fim_live"], c["fim_live"]) - max(d["inicio_live"], c["inicio_live"])
                   > 0.5 * (c["fim_live"] - c["inicio_live"]) for d in final):
            final.append(c)
    final.sort(key=lambda c: c["inicio_live"])
    for i, c in enumerate(final, 1):
        c["id"] = f"k{i:03d}"
    (base / "candidatos.json").write_text(json.dumps(final, ensure_ascii=False, indent=1))
    log(f"{len(final)} candidatos (triagem) em {base / 'candidatos.json'}")
    return final


def _faixa(s: str | None) -> list[int] | None:
    if not s:
        return None
    a, _, b = s.partition("-")
    return list(range(int(a) - 1, int(b or a)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(prog="clipo.producao")
    ap.add_argument("acao", choices=["fonte", "baixar", "rodar", "candidatos"])
    ap.add_argument("url")
    ap.add_argument("--autorizado", action="store_true")
    ap.add_argument("--blocos", help="ex.: 1-3 (numeração a partir de 1)")
    ap.add_argument("--cam", help="caixa da webcam normalizada x,y,w,h (máscara da compreensão)")
    a = ap.parse_args()
    if a.acao == "fonte":
        print(json.dumps(fonte(a.url), ensure_ascii=False, indent=1))
    elif a.acao == "candidatos":
        candidatos(pasta_producao(fonte(a.url)))
    else:
        if not a.autorizado:
            raise SystemExit("confirme com --autorizado que esta live é autorizada para cortes")
        log = lambda m: print(time.strftime("%H:%M:%S"), m, flush=True)  # noqa: E731
        if a.acao == "baixar":
            baixar_todos(a.url, _faixa(a.blocos), log)
        else:
            cam = [float(x) for x in a.cam.split(",")] if a.cam else None
            print(rodar(a.url, _faixa(a.blocos), cam, log))
