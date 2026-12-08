"""Juiz multimodal OPCIONAL (Etapa D com compreensão semântica de verdade) — precisa de modelo AUTORIZADO.

Entrada por candidato: a história reconstruída (estados da tela por CLIP, eventos, reação, desfecho), a fala do
streamer marcada no tempo ([jogo] = personagem) e, se o modelo enxerga, 6 quadros-chave (início, antes, evento,
depois, +6 s, fim). Saída: as 10 perguntas do editor + nota 0–10 por critério, em JSON.

Sem modelo instalado roda em --seco: grava os prompts (e quadros) para inspeção, sem baixar nada.
Modelos candidatos (Mac M5 16 GB, MLX; tamanhos medidos em 2026-11-19): Qwen3-VL-4B (3,1 GB, vê imagens),
Gemma-3-4B (3,4 GB, vê imagens), Qwen3-4B-4bit (2,3 GB, só texto). NADA disso está instalado.
"""
from __future__ import annotations

import json
from pathlib import Path

PROMPT = """Você é editor de cortes curtos (TikTok/Reels/Shorts) de lives de GTA 6 em português.
Gritar, palavrão, risada ou "meu Deus" NÃO tornam um momento bom. O que importa é o ACONTECIMENTO e a história.
Responda SÓ em JSON com estas chaves:
{{"antes": "...", "intencao": "...", "inesperado": "...", "por_que_funciona": "...", "reacao": "...",
 "precisa_contexto": "...", "desfecho": "...", "entende_sem_live": true/false, "gancho_2s": "...",
 "motivo_para_ver_ate_o_fim": "... ou vazio", "notas": {{"gancho": 0-10, "interesse": 0-10, "humor": 0-10,
 "clareza": 0-10, "desfecho": 0-10}}, "aprovar": true/false}}
Se não conseguir responder às perguntas com o que está abaixo, aprovar = false.

HISTÓRIA RECONSTRUÍDA PELO SISTEMA (sinais automáticos, podem errar):
{historia}

FALA DO STREAMER (s relativos ao início do corte; [jogo] = personagem do jogo, não é o streamer):
{fala}
"""


def montar(h, transcricao: dict) -> str:
    linhas = []
    for s in transcricao["segmentos"]:
        if h.inicio - 15 <= s["start"] <= h.fim + 5:
            marca = "│" if h.inicio <= s["start"] <= h.fim else " "
            quem = "[jogo] " if s.get("fonte") == "personagem_provavel" else ""
            linhas.append(f"{marca} {s['start'] - h.inicio:6.1f}s {quem}{s['text'].strip()}")
    hist = json.dumps({"elementos": h.elementos, "perguntas": h.perguntas}, ensure_ascii=False, indent=1)
    return PROMPT.format(historia=hist, fala="\n".join(linhas))


def julgar(hs, transcricao: dict, modelo: str | None, saida: Path, seco: bool = True) -> list[dict]:
    saida.mkdir(parents=True, exist_ok=True)
    out = []
    for i, h in enumerate(hs):
        prompt = montar(h, transcricao)
        (saida / f"prompt-{i:02d}-{h.inicio:.0f}s.txt").write_text(prompt, encoding="utf-8")
        if seco or not modelo:
            out.append({"inicio": h.inicio, "fim": h.fim, "seco": True})
            continue
        try:
            from mlx_lm import generate, load            # só existe se o usuário autorizar a instalação
        except ImportError as e:
            raise SystemExit("mlx-lm/modelo não instalados — precisa de autorização do usuário.") from e
        m, tok = load(modelo)
        txt = generate(m, tok, prompt=prompt, max_tokens=600)
        out.append({"inicio": h.inicio, "fim": h.fim, "resposta": txt})
    return out
