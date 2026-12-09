# CLIPØ — contexto para o Claude Code

Painel local para gerar cortes verticais (webcam em cima, gameplay embaixo) de lives e vídeos
**autorizados**. O desenvolvimento é feito pelo VS Code; o **painel final roda no navegador**
(FastAPI servindo HTML/JS em localhost).

## Regras do usuário (obrigatórias)
- Ao concluir cada mudança de código, revisar o diff, rodar as verificações pertinentes e criar um commit com uma mensagem clara. Incluir apenas os arquivos da mudança.
- Com o remoto `origin` configurado, enviar cada commit concluído para `main` com `git push origin main`. Se o remoto estiver ausente ou o push falhar, informar o usuário. Nunca usar push forçado.
- Manter credenciais, ambientes locais, cache e mídia de produção fora do Git. O repositório de código é público por escolha do usuário. A publicação de vídeos segue a regra abaixo.
- Responder sempre em **português do Brasil**.
- **Nunca publicar** nada automaticamente; o usuário posta manualmente.
  (Módulo de publicação no YouTube preparado em 2026-11-18, mas SÓ envia/agenda com confirmação explícita do
  usuário a cada vez — `clipo publicar processar --confirmar`. Não autenticar a conta sem pedido.)
- **Não apagar nem recriar** arquivos existentes; preservar `05_Identidade/marca-dagua.png` sem alterações
  (SHA-256 `53e547bd44e87971317bcbbbebcef94ea2d9982e014f8fc1a1fa4f266eca4c6f`).
- Não desativar proteções do macOS. Antes de qualquer comando que peça senha de administrador,
  parar e explicar exatamente o que o usuário deve fazer.
- Avançar fase a fase e relatar os testes antes da próxima fase; não começar a Fase 2 sem autorização.
- Planejamento completo e requisitos R1–R4 em `PLANEJAMENTO.md` — atualizar lá quando surgirem requisitos.

## Estado atual (2026-11-18)
- Fase 0: **concluída**. Homebrew 7.0.14 (`~/.zprofile` com `brew shellenv`), ffmpeg 9.0.2 +
  `ffmpeg-full` (keg-only; tem libass/freetype, usado primeiro por `bin_path`), uv, Python 3.12 em `.venv/`.
  OpenCV fixado em `opencv-python<5` (OpenCV 5 removeu o CascadeClassifier; -headless conflitava com scenedetect).
- Fase 1 (motor de análise): `clipo verificar` 14/14 ✅, `pytest` 11 passed, vídeo sintético analisado
  (3 min em ~9 s com transcrição em cache): susto, discussão e risada do gabarito ficaram em 1º–3º lugar.
  Pendências: 5 falsos positivos "Risada" (notas 37–51) vindos do detector de risada no áudio;
  webcam automática erra no sintético (sem rosto, confiança 1%). Próximo: vídeo real de 2–5 min em `01_Lives/`.
  `01_Lives/Replay 2026-11-18 00-21-08.mov` (gravação de tela) **não serve para validar** — o usuário vai
  escolher um gameplay com voz/momentos engraçados/webcam; aguardar antes de testar.
  Link do YouTube com `--teste N` baixa só os N primeiros segundos (`<slug>-primeirosNs.mp4`, via
  `download_ranges` do yt-dlp). O vídeo explicativo `0yhO15vKSRs` (GTA 6) foi descartado pelo usuário.
  `config.py` põe a pasta do ffmpeg no PATH do processo ao importar (yt-dlp/mlx-whisper procuram pelo PATH).
- Teste real (autorizado pelo usuário): `vE_4fsWDvR8` (Paulinho o LOKO, GTA RP), 5 min →
  `02_Cortes_IA/irritei-...-dfb9cd-teste300s/` (resultado anterior preservado em `...-antes-ajustes/`).
  Motor v2 (2026-11-18, autorizado): risada só sem palavras transcritas; "normal" do volume ignora silêncio
  (< -40 dB); frases por palavra (ponto/pausa; vírgula segura até 1,2 s; segmento com maiúscula = frase nova);
  folga 0,25/0,5 s; sem sobreposição; pedido de curtida tira nota e sai do corte; webcam medida pela moldura
  (bordas fixas, `auto-moldura`); rosto em <10% das amostras = sem webcam; download separado da análise.
  23 testes. Limitação: humor sem palavras-chave/grito (ex.: c02 2:11) depende do áudio — sem análise semântica.
  Pendências da Fase 1 registradas em `PLANEJAMENTO.md` (seção "Pendências da Fase 1").
- Fase 2 **mínima** (só UM corte de teste, autorizado 2026-11-18): `03_Para_Editar/irritei-…-teste300s/c02-vertical.mp4`
  aguardando o usuário assistir. **Não gerar outros cortes nem novas funcionalidades sem autorização.**
  Prioridade editorial: lives do Tony, qualidade máxima. 25 testes.
- Feedback do 1º corte (2026-11-18): visual aprovado; marca d'água → preset v2 (25% visível, centralizada,
  16 px abaixo da divisão, fundo desfocado+escuro) em `c02-vertical-v2-marca.mp4` (original mantido).
  Seleção "só gritaria" → melhorias **registradas, não implementadas** em `PLANEJAMENTO.md`
  ("Melhorias necessárias na seleção"). Próximo passo: usuário valida o visual antes do MVP. 26 testes.
- **Etapas 0 e 1 da seleção feitas (2026-11-18)**: `clipo gabarito …` / `clipo avaliar …` (avaliacao.py,
  revisão às cegas com prévias em `avaliacao/`) e motor **v3** (portão de conteúdo, palavrão não pontua,
  edição frenética não vira ação, estrutura contexto→reação, penalidades). 36 testes. Linha de base v2 em
  `02_Cortes_IA/*-v2-linha-de-base/`. Precisão humana **pendente**: usuário deve avaliar m01–m08 do vídeo
  `vE_4fsWDvR8` (u01 = c02 "ruim", derivado do texto dele, a confirmar). Próximo grande teste: live do Tony.
  **Não** baixar LLM, nem frontend/live/pagamentos sem autorização. Qualidade audiovisual = requisito permanente
  (ver PLANEJAMENTO.md). Rodar `analisar` sobrescreve `cortes.json` da pasta (ajustes manuais ficam nas cópias).
- Teste pedido em 2026-11-18: alanzoka `gYCE3TsLfX8` (GTA V Parte 1, 2:27:04, 0:00–30:00). **Autorização NÃO
  estabelecida** → nada baixado/processado; aguardando o usuário confirmar autorização ou fornecer arquivo.
  Limpeza levantada (~159 MB recuperáveis), **nada excluído** sem confirmação.
- Teste 30 min BisteconeLive `qicAK6yHoYo` (autorizado; 1440p via `--qualidade 1440`): 15 candidatos, prévias às
  cegas m01–m15 em `02_Cortes_IA/bagunca-…-a983d7-teste1800s/avaliacao/` — **aguardando avaliação do usuário;
  não alterar o motor antes disso**. Problema principal achado: diálogo do jogo em inglês traduzido pelo Whisper.
- Feedback geral do Bistecone registrado (`gabarito.json` → `avaliacao_geral`). **Nova direção: GTA 6** (Descoberta,
  Ação, Humor, Curiosidade/Narrativa; cortes 60–90 s, até 120). Diagnóstico + plano v4 no PLANEJAMENTO.md
  ("Nova direção").
- **Motor v4 (S1,S2,S3,S5,S8) implementado** — 51 testes. Perfil `--perfil gta6` (arcos 60–90/120) em pasta
  `…-gta6`; perfil `curto` intacto. Trava contra sobrescrever outra versão (`--rotulo`). Prévias às cegas em
  `02_Cortes_IA/*-gta6/avaliacao/` — **aguardar avaliação do usuário antes de avançar** (S4, LLM etc.).
  ⚠️ No zsh, NUNCA passar opções via variável (`$args` não divide) — escrever cada comando por extenso.
- **Live do Tony `FxieCip9ZA8` (autorizada)**: captura em blocos pelo DVR (`clipo live capturar … --cookies chrome`,
  precisa de deno + yt-dlp-ejs). Correção de travamento em `arcos.construir` (Bistecone idêntico). Renders com
  plano fixo de webcam + `finalizar_tony.py` (sem falas de personagem na legenda). **Visual v3** (sem fundo atrás
  da marca; destaque #C65BFF) a partir do 2º corte; o 1º (`tony-0h32-primeiro-assalto.mp4`) já foi publicado —
  não sobrescrever. 56 testes. Detalhes no PLANEJAMENTO.md.
- Tony: **9 cortes finais** (VOD bloqueado por direitos da WMG; cena do clube não usada — dança privada). + `tony-7h27-clube-danca-privada.mp4` (Reels, manual) = 10 cortes. Publicação automática no YouTube DESCARTADA pelo usuário (módulo fica sem uso; 64 testes).; reservas e Kick (só investigado, nada implementado) no PLANEJAMENTO.md.
- **v5 piloto** (humor/timing/microedições) em `humor.py`/`montagem.py`, sem mudar o v4; 70 testes. Kick: metadados OK,
  download do VOD do Kosky falhou (API sem URL de VOD) — nada baixado; aguardando decisão do usuário.
- **Kosky (clipes da Kick, autorizados)**: 2 cortes em `04_Finalizados/kosky-clipes-kick-2026-11-18/`; erros do motor
  registrados no PLANEJAMENTO.md ("Caçador de virais").
- **Lote 2026-11-20**: 3 vídeos do Kosky em `04_Finalizados/lote-2026-11-20/` + RESUMO_POSTAGEM.md (nada publicado).
- **Operação Madrugada (2026-11-19)** — relatório completo em `OPERACAO_MADRUGADA.md`. Novos módulos EXPERIMENTAIS,
  não ligados ao motor principal (v4 segue padrão): `margens.py` (CORTE_SEGURO), `costura.py` (contexto de clipes
  vizinhos por áudio), `viral.py` (nota editorial contextual), `camlayout.py` (webcam por rosto persistente — corrige
  o minimapa), `memoria.py` (feedback editorial), `armazenamento.py` (só diagnóstico), `radar.py` (multicriador).
  `humor.microedicoes` agora é modo "seguro" por padrão. Regra do usuário: **corte um pouco longo > corte que perde
  a piada.** Comandos novos: `clipo armazenamento`, `clipo radar fotografar|tendencia`. 86 testes.
- **2026-11-19 (tarde)**: CORTE_SEGURO agora tem padrão **"padrao" (~2 s)**; "seguro" (2–5/3–7 s) só como opção.
  **Motor de Histórias** EXPERIMENTAL (`historias.py`, `historias_visual.py`; v4 segue padrão). Relatório e prévias em
  `03_Para_Editar/laboratorio-historias/` (RELATORIO_MOTOR_HISTORIAS.md). Resultado: melhor que o v4 para ranquear
  clipes curtos do Kosky (AUC 0,94 × 0,75), pior nas lives longas do Tony (visual atrapalha). Aguardando o usuário
  avaliar p1–p3 e autorizar (ou não) classificador de riso/LLM 4B — nada instalado. 91 testes.
- **Pé Grande do Tony (2026-11-19)** = `tony-6h25-bicho-misterioso-na-ilha.mp4`, principal caso de sucesso observado
  (26.578 views: Reels 22.400 / TikTok 2.678 / Shorts 1.500) — registrado na memória editorial (medições datadas).
  Hipóteses a testar em `03_Para_Editar/laboratorio-pe-grande/RELATORIO_PE_GRANDE.md`. NÃO ajustar pesos por 1 exemplo.
  P1–P3 do motor de histórias rejeitadas. 92 testes.
- **PRIORIDADE ABSOLUTA (2026-11-19): qualidade da seleção.** Pé Grande funcionou por ser engraçado/bem cortado
  (NÃO por mistério). P1/P2 sem graça, P3 era GTA 5. Seleção em etapas EXPERIMENTAL em `app/clipo/selecao.py`
  (pool v4∪histórias → dossiê c/ alertas e recorte 9:16 → julgamento humano/LLM se autorizado). Memória com
  camadas humano/motor/plataformas, referências e padrões. 3 cortes para revisão em
  `03_Para_Editar/novos-cortes-2026-11-19/` (não em 04). Relatório: `laboratorio-selecao-2026-11-19/`. 96 testes.
- **2026-11-19 (noite):** 3 cortes do Tony APROVADOS (salvo_para_postagem). Rodada de outros criadores: 4 cortes em
  revisão em `03_Para_Editar/rodada-criadores-2026-11-19/` (Paulinho ×3, Davy ×1; v4 achou 1/4). Layout com título
  (render `estilo` opcional, `ESTILO_TITULO_V3`, `app/clipo/titulo.py`, Poppins em `05_Identidade/fontes/`): v3
  aprovado, prévia v4 aguardando — NÃO é padrão. Juiz semântico local: benchmark pronto, aguardando autorização.
- **TOP 10 CLIPØ GTA 6 (piloto, 2026-11-19):** `03_Para_Editar/top10-gta6-piloto-2026-11-19/` (montar.py + roteiro.json;
  nunca sobrescreve). TTS Kokoro-82M pm_alex AUTORIZADO e instalado (.venv + `.clipo/modelos/kokoro/`, 326 MB).
  Só o #1 tem métrica real; não chamar de "viral" sem evidência. Aguardando o usuário assistir.
- **TOP 10 compilação Pé Grande + editor Remotion (2026-11-19):** fonte 1CU9Q4qchRg = compilação de terceiros SEM
  autorização (só análise; `preparar.py` bloqueia). Editor novo em `app/editor-remotion/` (Remotion; usar
  `PATH=/opt/homebrew/bin:$PATH`; Chrome for Testing fixado no config). Especial autorizado do Davy em
  `03_Para_Editar/top10-pe-grande-gta6-2026-11-19/render/especial-davy-gta6-v2.mp4`. Voz provisória (edge-tts, não
  publicar); ElevenLabs pronto sem chave; Chatterbox aguarda autorização. Aguardando o usuário assistir/decidir.
- **2026-11-20 — qualidade:** marca d'água piscava (Chrome do render não pintava `<Img>` com concorrência + logo
  por cena). Agora: camada global `MarcaDagua.tsx` + **marca aplicada pelo FFmpeg** em `finalizar.py` e conferida em
  TODOS os quadros (`app/clipo/marca_check.py`). Render final sempre com `--props='{"marcaPosProducao":true}'`.
  Voz: Chatterbox PT-BR e Qwen3-TTS instalados em `.clipo/venvs/` (isolados; modelos em `.clipo/modelos/hf/`);
  Qwen VoiceDesign muda de voz a cada frase (não usar como narrador). Amostras em
  `03_Para_Editar/vozes-narrador-2026-11-20/` — **aguardando escolha do usuário**. 3 conceitos (humor/curiosidades/
  melhores) em `03_Para_Editar/tres-conceitos-gta6-2026-11-20/` com prévias; **completos só após aprovação**. 100 testes.
- **2026-11-20 (tarde) — correção definitiva marca/voz** (`03_Para_Editar/correcao-marca-voz-2026-11-20/`):
  marca d'água tem ETAPA ÚNICA = FFmpeg em `app/clipo/entrega.py` (`clipo entregar --composicao <id> --dados … --saida …`):
  render limpo vai para `.clipo/cache/render-limpo/` (nunca para 03/04), Remotion só desenha a marca no Studio
  (`getRemotionEnvironment().isStudio`), QC obrigatório `app/clipo/qualidade.py` (`clipo qc`) bloqueia a entrega
  (reprovado → `.clipo/cache/reprovados/`). Áudio: ganho linear + limitador 4× (loudnorm estourava +2,7 dBTP).
  "Marca sumiu" = arquivos `*-bruto*` (sem marca) na mesma pasta das prévias + Especial Davy (some em 60% dos quadros).
  Voz: direção por emoção `app/clipo/direcao_voz.py`; ElevenLabs v4 preparado em `app/clipo/voz_elevenlabs.py`
  (sem chave; gerar exige `--confirmar-gasto`). Qwen3-TTS **Base** 8bit baixado (Apache 2.0, ~3 GB) p/ referência fixa.
  Narração antiga do Chatterbox dizia "Reta 6" (GTA) e ficava 18 LU acima dos clipes — QC agora pega as duas coisas.
- **2026-11-20 (noite) — PRIORIDADE = SELEÇÃO.** Narração por IA **DESATIVADA por padrão** (`direcao_voz.NARRACAO_ATIVA`,
  guarda em todos os narradores; QC bloqueia vídeo com falas; `CLIPO_NARRACAO=1` só com autorização). Áudio original.
  Pontuação editorial do usuário em `app/clipo/pontuacao_editorial.py` (gancho 25/interesse 25/humor 20/clareza 15/
  desfecho 15; <7 rejeita, 7–8,4 revisão, ≥8,5 prioritário). Ranking de 36 momentos (compilação 1CU9Q4qchRg = só
  análise, todos pendentes) em `03_Para_Editar/selecao-exigente-2026-11-20/`. Só 1 ≥8,5 (cão de jet ski, Ric
  Fazeres, NÃO autorizado). 3 testes autorizados do Tony, sem narração, aprovados no QC, em `…/testes/`
  (tubarão 3h50, foto 4h56, jacaré 6h28 = continuação inédita do Pé Grande) — **aguardando avaliação do usuário**.
  Entrega: loudness iterativo (limitador comia volume). 112 testes.
- **2026-11-20 (fim) — LAYOUT CLÁSSICO + COMPREENSÃO.** Layout aprovado = `render.render_clip` (visual v3, SEM bordas);
  clipes novos via `python -m clipo.entrega_classica` (render antigo intocado + áudio iterativo + QC; marca 85% com
  limite 0,80 calibrado no Pé Grande). O Remotion (bordas/degradê) NÃO é mais usado para clipes.
  Sistema de compreensão EXPERIMENTAL em `app/clipo/compreensao/` (CLIP ViT-B/32 ONNX 150 MB baixado; linhas do tempo
  em `.clipo/cache/compreensao/`; episódios + história + 10 perguntas). Avaliação com pré-registro em
  `03_Para_Editar/compreensao-2026-11-20/` (RELATORIO.md): acha os 4 aprovados no top 10 (antigos: 0–1), mas a fórmula
  pré-registrada falhou e o top automático ainda é ruim → **NÃO produzir cortes automáticos**; usar como triagem.
  Juiz semântico (`compreensao/juiz.py`) só com modelo AUTORIZADO. 118 testes.
- VS Code 1.141 com extensões Claude Code e Python instaladas; configuração em `.vscode/`.

## Estrutura
| Caminho | Uso |
|---|---|
| `01_Lives/` | entrada (vídeos locais ou baixados de links autorizados) |
| `02_Cortes_IA/<video>/` | saída da análise: `analise.json`, `cortes.json`, `relatorio.md`, `transcricao.*`, `webcam.json`, `webcam_preview.jpg` |
| `03_Para_Editar/`, `04_Finalizados/` | Fases 2+ |
| `05_Identidade/marca-dagua.png` | marca d'água oficial (centro-esquerdo, ~12% da largura, 70% opacidade — Fase 2) |
| `app/clipo/` | motor: ingest, transcribe (mlx-whisper), audio_signals, video_signals, text_signals, scoring, webcam, pipeline, cli |
| `app/tests/` | pytest + gerador de vídeo sintético |
| `.venv/`, `.clipo/cache/` | ambiente Python e cache (gerados) |

## Comandos
```bash
.venv/bin/clipo verificar
.venv/bin/clipo analisar 01_Lives/arquivo.mp4 --teste 180
.venv/bin/clipo analisar "https://youtu.be/ID" --autorizado
.venv/bin/clipo webcam 02_Cortes_IA/<pasta> --definir X Y L A
.venv/bin/clipo revisar 02_Cortes_IA/<pasta> c01 --aprovar
cd app && ../.venv/bin/python -m pytest -q
```

## Ambiente
MacBook Pro Apple M5, 16 GB RAM, macOS 26. FFmpeg/uv via Homebrew em `/opt/homebrew/bin`.
Otimizações: Whisper via MLX, decodificação VideoToolbox, quadros 320 px/4 fps em streaming,
áudio em blocos de 5 min; não rodar transcrição e render ao mesmo tempo.
- **2026-11-21 — juiz Qwen3-VL-4B + CLIPØ Director (EXPERIMENTAL, PAUSADO a pedido do usuário por aquecimento).**
  Modelo `mlx-community/Qwen3-VL-4B-Instruct-8bit` (Apache 2.0, 5,1 GB) em `.clipo/modelos/hf/`, mlx-vlm 0.7.9 isolado em
  `.clipo/venvs/vlm/`. Juiz: `app/clipo/compreensao/juiz_vlm.py` + `juiz_vlm_worker.py`; calibração em
  `03_Para_Editar/juiz-semantico-2026-11-20/` (calibracao_resumo.json: melhor variante = veredito direto, AUC 0,66; diferenças
  dentro do ruído). Director em `app/clipo/director/` (descoberta → ficha → contexto que faltou → filtros → pares) e
  `03_Para_Editar/director-2026-11-21/`. **Proteção obrigatória** `app/clipo/compreensao/recursos.py`: um modelo por vez
  (trava), pausa por temperatura/memória/swap, descanso a cada 25 itens, parada segura com `touch .clipo/cache/juiz/PARAR`.
  NUNCA usar caffeinate. Retomar: `.venv/bin/python 03_Para_Editar/director-2026-11-21/retomar.py` (só com ok do usuário).
  Triagem de teste: b05 93/93, b07 87/93, b09 e b13 0. Teste decisivo (b05 b07 b09 b13) ainda NÃO rodado. 131 testes.
- **2026-11-22 — MODO PRODUÇÃO** (`app/clipo/producao.py`; v4 intocado): live NOVA autorizada do Tony `aeQySTmE9qY`
  (transmitida 21/11 23:28, 8h24) em `01_Lives/tonyboy-aeQySTmE9qY-2026-11-21/` (17 blocos 1440p60). Recusa fontes de
  desenvolvimento (lista no módulo). Trava por bloco + parcial "vivo" (<120 s) nunca é tocado; análise 1 bloco por vez
  com `recursos` (pausa térmica/memória). Pausar só pelo PID do **python** (não do zsh) com TERM. QC: prefixo `tonyboy-`.
  Entrega em `PRODUCAO_RECENTE/2026-11-21-tonyboy-…/cortes/` (mp4 + .md com timestamp/títulos/legendas):
  01 hater no treino (1:55:16), 02 oi gatinho/graviola (2:28:58), 03 pintura misteriosa (5:26:20),
  04 nunca bati o carro (3:56:53) — AGUARDANDO o usuário. Limite: 5 cortes.
  16/17 blocos analisados e revisados; falta SÓ o b10 (4h28–5h00): download bloqueado pelo YouTube ("confirme que não é
  robô") — NÃO usar cookies sem o usuário pedir. Nada rodando.
  Retomar: `cd app && ../.venv/bin/python -m clipo.producao rodar https://youtu.be/aeQySTmE9qY --autorizado --cam 0.77,0.285,0.21,0.30`
  (+ `… baixar … --blocos 6-10` / `11-17` para downloads). Webcam desta live: plano em `PRODUCAO_RECENTE/…/planos/`.
- **2026-11-23 — REFINO DE TIMING** (EXPERIMENTAL, `app/clipo/refino.py`; v4 e `margens.py` intocados; 145 testes).
  Compilação 1CU9Q4qchRg usada SÓ para medir timing (lab: `03_Para_Editar/refino-cortes-2026-11-23/`, com pré-registro;
  v1 reprovou por tratar silêncio como fim; v2: fim só estende reação ou apara conteúdo morto comprovado — mapa/menu/chat).
  “chat”/“mapa” soltos NÃO são operacionais (desfecho do corte 04). Prévias leves 540p em
  `PRODUCAO_RECENTE/…/refino-previas/` (REFINO.md): 01 −4,1 s, 02 mantido, 03 −3,5 s, 04 −7,1 s (só cortes internos)
  — **AGUARDANDO o usuário**. Render final exige acrescentar cortes internos em `entrega_classica` (arquivos novos).
- **2026-12-09 — CLIPØ STORIES** (modo separado; v4 intocado). Código: `app/clipo/stories/` (preparar, sons sintetizados,
  narracao, rastreio da webcam por rosto) + `app/editor-remotion/src/stories/` (Story.tsx). Skills do projeto em
  `.claude/skills/`: clipo-identidade, clipo-stories (com tabela de erros→soluções), clipo-voz, clipo-engajamento,
  remotion-motion-graphics (haidrrrry, MIT) e remotion-best-practices (oficial). Fonte: compilação SnaKe GTA 6
  `WfaH3xD1lSY` em `01_Lives/snakegta6-…` — usuário autorizou TODOS os streamers dela (criadores.json `_fontes_compilacao`).
  Edição do 1º Stories (Cellbit) APROVADA; voz provisória (Edge Brian) REJEITADA → narração definitiva aguarda chave
  ElevenLabs/OpenAI no Keychain (`clipo-elevenlabs` / `clipo-openai`). Entregas em `04_Finalizados/Stories/2026-12-09-…/`
  (LEIA-ME_POSTAGEM.md; streamers A/B/C/D a confirmar em `_conferir_streamers.jpg`). QC novo `marca_rosto` + pico adaptativo
  na entrega. Métricas reais (quando houver) em `memoria/metricas_publicadas.json`. 151 testes.
