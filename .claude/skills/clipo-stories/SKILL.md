---
name: clipo-stories
description: Fluxo do modo CLIPØ Stories (vídeo narrativo 60–90 s a partir de lives/compilações AUTORIZADAS de GTA: análise → roteiro → narração → montagem Remotion → entrega com marca + QC). Use quando o usuário pedir um "Stories", história, compilação narrada, "melhores momentos com narração" ou vídeo editado a partir de um link.
---

# CLIPØ Stories — como produzir (validado no 1º vídeo, 2026-12-09)

Leia antes: skills `clipo-identidade` (visual/áudio aprovados), `clipo-engajamento` (gancho, retenção, timing — OBRIGATÓRIO escrever 3 ganchos e escolher 1) e `CLAUDE.md` (regras do usuário). Edição do 1º Stories (Cellbit) aprovada pelo usuário = padrão mínimo.

## 0. Direitos (bloqueante)
- Só criadores com `autorizado: true` em `memoria/criadores.json`. Compilação de terceiros: o usuário precisa
  confirmar a autorização dos streamers; registrar em `_fontes_compilacao` e `01_Lives/<pasta>/AUTORIZACAO.txt`.
- Usar o CONTEÚDO dos streamers com edição própria; nunca republicar a edição de outro canal (memes, cartelas,
  legendas e zooms colados por ele ficam de fora).

## 1. Análise (assistir de verdade)
- `03_Para_Editar/stories-*/analisar_fonte.py`: transcrição por palavra, emendas, energia, folhas de quadros 1/2 s.
- Folhas densas (1 fps) do trecho candidato. Conferir **camiseta/ambiente da webcam**: compilações juntam lives de
  dias diferentes — nunca narrar como "um dia só".
- Falas duvidosas: 2 transcrições (Whisper + legenda automática do YouTube) e re-transcrição da janela isolada; só
  usar na legenda o que tiver confiança. Legendas do próprio jogo: ler no quadro.
- Medir por trecho: caixa da webcam, faixas pretas, legendas coladas, zooms do editor original
  (`rastrear_cam.py`). Glitch/luz piscando pode ser do jogo — conferir a 5 fps antes de cortar.

## 2. Roteiro (`roteiro.json`)
- Gancho in medias res (o momento mais absurdo, 3–6 s) → título curto → episódios com rótulo "n/N" → desfecho
  com placar/sting. Narração só em **pontes** sem fala do streamer; frases curtas, tom de amigo contando, sem CTA.
- Cada cena: `a/b` (s da fonte), caixas `cam`/`jogo`, `falas` [texto, ini, fim, inícios por palavra opcionais],
  `falas_jogo`, `zoom` (com propósito), `rotulo`, `repeticao` (gancho repetido de propósito).
- Não inventar acontecimentos/informações de GTA: narrar só o que se vê/ouve.

## 3. Comandos
```bash
cd app
../.venv/bin/python -m clipo.stories.preparar ../03_Para_Editar/<lab>/roteiro.json            # narração provisória
../.venv/bin/python -m clipo.stories.preparar ../03_Para_Editar/<lab>/roteiro.json --voz elevenlabs --confirmar-gasto
cd editor-remotion && PATH=/opt/homebrew/bin:$PATH npx remotion render <id> <limpo.mp4> --concurrency=4
cd .. && CLIPO_NARRACAO=1 ../.venv/bin/python -m clipo.entrega --limpo <limpo.mp4> --dados editor-remotion/src/dados/stories/<id>.json --saida ../04_Finalizados/Stories/<nome>.mp4
```
- Prévia rápida: `--scale=0.5`. Quadros: `npx remotion still <id> f.png --frame=N`.
- Voz escolhida: `05_Identidade/voz-stories.json` (ver skill `clipo-voz`). Narração provisória NUNCA vai para a entrega.

## 4. Revisão obrigatória (antes de entregar)
RENDERIZAR → folha de quadros do vídeo inteiro + quadros nas emendas → transcrever o áudio final → medir loudness →
corrigir → renderizar de novo. Checar: faixas pretas, webcam/chat dentro do recorte do jogo, legenda cobrindo ação,
narração por cima de fala, cortes no meio de frase/risada, duração (60–90 s; corte longo > piada perdida).

## 5. Erros já encontrados e a solução (NÃO repetir)
| Erro | Solução no código |
|---|---|
| Compilação junta lives de dias diferentes (camisetas diferentes) | conferir webcam por trecho; narrar como episódios separados |
| Editor da compilação muda posição/tamanho da webcam (zooms, telas pretas animadas) | `cam: "auto:<região>"` → `stories/rastreio.py` segue o rosto; região = extensão REAL da webcam (medir bordas) |
| Caixa da webcam pega jogo, chat ou alerta "ÚLTIMO SUB" | região de busca justa (sem chat/alerta); rosto a 58% da altura; caixa nunca maior que a região |
| Rosto falso pequeno (NPC) no rastreio | rosto ≥ 95 px; `cam_k`/`cam_min` por cena para webcam encolhida |
| Webcam grande no MEIO da tela → marca d'água na testa | `CamGrande` sempre na faixa de cima (0–720); QC `marca_rosto` bloqueia rosto sob a marca ≥ 1 s |
| Faixas de cinema do jogo (pretas) e legendas coladas pelo editor | medir conteúdo (`y` útil) por trecho; recorte do jogo até y≈1260 |
| Voz sobreposta pelo editor ("Ou será que não?") | `mudo` na cena + efeito próprio (`riser`); confirmar por transcrição isolada |
| Reação coberta por meme/deformação do editor | usar só o áudio dela sobre `replay` (velocidade < 1) |
| Áudio já estourado na fonte → pico > −1 dBTP após AAC | `entrega` mede o pico final e refaz com teto mais baixo (automático) |
| Whisper alucina em narração curta | tempo das palavras pela energia da voz quando a transcrição não bate |
| Efeito sonoro em cima da 1ª palavra da narração | whoosh termina antes da fala (−16 quadros, volume 0,32) |
| Cache de rastreio velho após mudar região | nome do cache inclui região/parâmetros |
| Estalo nas emendas | rampa de 3 quadros no áudio de cada cena |

## 6. Formatos validados nesta rodada
- **Corte com áudio original** (Pé Grande): gancho = 2–3 s do efeito sem a causa + texto; fim que emenda no começo.
- **Promessa → "O UNIVERSO:" → replay** (carro): 10–20 s, loop.
- **Compilação em escalada** (abraço): 3 momentos de streamers diferentes, rótulos n/3, melhor por último, gancho =
  prévia do último, placar "0 × N" no fim. Ação pura pode virar `jogoCheio` por 1–2 s.
