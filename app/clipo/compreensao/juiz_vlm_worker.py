"""Executor do juiz multimodal — roda SÓ no ambiente isolado .clipo/venvs/vlm (mlx-vlm + Qwen3-VL-4B local).
Não importa nada do CLIPØ. Lê a fila de pacotes, grava resposta-<versão>.json em cada um (pula os já feitos).
"""
import argparse
import hashlib
import json
import re
import resource
import sys
import time
from pathlib import Path

import mlx.core as mx
from mlx_vlm import load, stream_generate
from mlx_vlm.prompt_utils import apply_chat_template

import recursos as R                                   # mesmo diretório: proteção térmica/memória/trava


def extrair_json(txt: str):
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        return None
    bruto = m.group(0)
    for tentativa in (bruto, re.sub(r",\s*([}\]])", r"\1", bruto)):
        try:
            return json.loads(tentativa)
        except json.JSONDecodeError:
            pass
    return None


# Tokens do Qwen3 (conferidos com o tokenizador): 'sim' = 14781; 'não' começa com 'n' (77); 'nao' com 'na' (3376);
# 'incerto' com 'inc' (2840); dígitos '0'..'9' = 15..24.
T_SIM, T_NAO, T_INC = [14781], [77, 3376], [2840]
NOTAS = ("gancho", "interesse", "humor", "clareza", "desfecho")


def gerar(model, proc, prompt, imgs, max_tokens, extra):
    """Gera o texto e captura, no ponto de decisão, as probabilidades (em vez de só o token escolhido).
    O texto do stream chega atrasado; por isso o contexto é reconstruído pelos ids dos tokens."""
    tok = getattr(proc, "tokenizer", proc)
    texto, prob, ids, r = "", {}, [], None
    for r in stream_generate(model, proc, prompt, imgs or None, max_tokens=max_tokens, temperature=0.0, **extra):
        lp = r.logprobs
        if lp is not None and r.token is not None:
            cauda = tok.decode(ids[-40:]) if ids else ""
            m = re.search(r'"(\w+)": ?"$', cauda)              # início do valor de qualquer chave sim/não
            if m:
                chave = "sim" if m.group(1) == "publicar" else m.group(1)
                if f"p_{chave}" not in prob:
                    p = mx.exp(lp.reshape(-1).astype(mx.float32))
                    s_, n, i = (float(p[mx.array(t)].sum()) for t in (T_SIM, T_NAO, T_INC))
                    if s_ + n + i > 0.3:                           # só se a resposta for mesmo sim/não/incerto
                        prob[f"p_{chave}"] = s_ / max(1e-9, s_ + n + i)
                        if chave == "sim":
                            prob["p_incerto"] = i / max(1e-9, s_ + n + i)
            for k in NOTAS:
                if f"esp_{k}" not in prob and (cauda.endswith(f'"{k}": ') or cauda.endswith(f'"{k}":')):
                    p = mx.exp(lp.reshape(-1).astype(mx.float32))[15:25]
                    tot = float(p.sum())
                    if tot > 0.5:                                  # o próximo token é mesmo um dígito
                        prob[f"esp_{k}"] = float((p * mx.arange(10)).sum()) / tot
            ids.append(r.token)
        texto += r.text
    return texto, prob, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modelo"); ap.add_argument("--prompt"); ap.add_argument("--fila")
    ap.add_argument("--max-tokens", type=int, default=700)
    ap.add_argument("--rep", type=float, default=0.0, help="penalidade de repetição (0 = desligada)")
    a = ap.parse_args()
    modelo_txt = Path(a.prompt).read_text(encoding="utf-8")
    versao = hashlib.sha256(Path(a.prompt).read_bytes() + (f"rep={a.rep}".encode() if a.rep else b"")
                            + b"prob1").hexdigest()[:10]
    extra = {"repetition_penalty": a.rep, "repetition_context_size": 64} if a.rep else {}
    R.instalar_sinais()
    trava = R.Trava(esperar_s=0).__enter__()            # estritamente sequencial: um modelo por vez
    pacotes = [Path(p) for p in Path(a.fila).read_text().split("\n") if p.strip()]
    pendentes = [p for p in pacotes if not (p / f"resposta-{versao}.json").exists()]
    print(f"versão {versao}: {len(pendentes)}/{len(pacotes)} pendentes", flush=True)
    if not pendentes:
        return
    if not R.aguardar(lambda m: print(m, flush=True), "antes de carregar o modelo"):
        sys.exit(R.CODIGO_PAUSADO)
    mx.set_memory_limit(int(9e9))                       # teto de memória do MLX (Mac de 16 GB)
    t0 = time.time()
    model, proc = load(a.modelo)
    print(f"modelo carregado em {time.time() - t0:.1f}s", flush=True)
    for i, p in enumerate(pendentes):
        motivo = R.deve_parar()
        if motivo or not R.aguardar(lambda m: print(m, flush=True), f"item {i + 1}/{len(pendentes)}"):
            print(f"interrupção segura ({motivo or 'recursos'}): {i}/{len(pendentes)} feitos nesta execução; "
                  "o restante continua pendente no cache", flush=True)
            R.gravar_estado(status="interrompido", feitos=i, pendentes=len(pendentes) - i, motivo=motivo or "recursos")
            sys.exit(R.CODIGO_PAUSADO)
        if i and i % R.DESCANSO_CADA == 0:              # ciclo de trabalho: descanso periódico
            R.gravar_estado(status="descanso", feitos=i, pendentes=len(pendentes) - i)
            for _ in range(R.DESCANSO_S):
                if R.deve_parar():
                    break
                time.sleep(1)
        e = json.loads((p / "entrada.json").read_text())
        legenda = "\n".join(f"Imagem {k + 1}: {q['zona'].upper()} ({q['t_rel']:+.0f}s em relação ao início do corte)"
                            for k, q in enumerate(e["quadros"]))
        fala = e["fala"]
        if "{SEM_VOLUME}" in modelo_txt:                       # ablação: sem a marca de volume alto
            fala = "\n".join(x for x in fala.split("\n") if not x.startswith("(volume"))
        if "{SEM_FALA}" in modelo_txt:                         # ablação: só imagens
            fala = "(fala omitida)"
        imgs = [str(p / q["arquivo"]) for q in e["quadros"]]
        if "{SEM_IMAGENS}" in modelo_txt:                      # ablação: só fala
            imgs, legenda = [], "(sem imagens)"
        desc = (p / "descricao.txt").read_text(encoding="utf-8") if (p / "descricao.txt").exists() else "(sem descrição)"
        texto = modelo_txt.replace("{DESCRICAO}", desc).replace("{NADA}", "").replace("{SEM_VOLUME}", "").replace("{SEM_FALA}", "").replace("{SEM_IMAGENS}", "") \
                          .replace("{DURACAO}", f"{e['duracao']:.0f}").replace("{QUADROS}", legenda).replace("{FALA}", fala)
        prompt = apply_chat_template(proc, model.config, texto, num_images=len(imgs))
        t = time.time()
        txt, prob, r = gerar(model, proc, prompt, imgs, a.max_tokens, extra)
        out = {"versao": versao, "texto": txt, "json": extrair_json(txt), "prob": prob,
               "segundos": round(time.time() - t, 1),
               "tokens_entrada": getattr(r, "prompt_tokens", None), "tokens_saida": getattr(r, "generation_tokens", None),
               "pico_mlx_gb": round(mx.get_peak_memory() / 1e9, 2),
               "rss_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9, 2)}
        (p / f"resposta-{versao}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[{i + 1}/{len(pendentes)}] {p.parent.name}/{p.name} {out['segundos']}s "
              f"json={'ok' if out['json'] else 'FALHOU'} pico={out['pico_mlx_gb']}GB", flush=True)
        mx.clear_cache()
        R.gravar_estado(status="rodando", feitos=i + 1, pendentes=len(pendentes) - i - 1, prompt=Path(a.prompt).name,
                        recursos=R.estado())
        time.sleep(R.INTERVALO_S)
    R.gravar_estado(status="concluido", feitos=len(pendentes), pendentes=0, prompt=Path(a.prompt).name)


if __name__ == "__main__":
    main()
