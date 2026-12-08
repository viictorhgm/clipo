# CLIPØ — Planejamento

Painel local no navegador para gerar cortes verticais de lives e vídeos **autorizados**.
Sem publicação automática: o usuário posta manualmente.

## Regras gerais
- Tudo roda localmente (custo recorrente R$ 0).
- Preservar as pastas e arquivos existentes (`01_Lives` … `05_Identidade`).
- Não desativar proteções do macOS. Comandos que pedem senha de administrador são explicados antes e o usuário digita a senha.
- Comunicação sempre em português brasileiro.

## Pastas
| Pasta | Uso |
|---|---|
| `01_Lives/` | Vídeos de entrada (locais ou baixados de links autorizados) |
| `02_Cortes_IA/` | Prévias dos cortes sugeridos |
| `03_Para_Editar/` | Cortes aprovados em edição |
| `04_Finalizados/` | MP4 finais |
| `05_Identidade/` | Marca d'água, fontes, presets visuais |
| `app/` | Código (a criar na Fase 1) |
| `.clipo/` | Banco SQLite, cache, temporários |
| `.venv/` | Python 3.12 isolado (uv) |

## Pipeline
1. **Entrada**: arquivo local **ou link do YouTube** (ver R1).
2. **Ingestão**: ffprobe, áudio WAV 16 kHz, proxy 480p.
3. **Sinais**: transcrição (mlx-whisper, tempo por palavra) · áudio (volume, gritos/risadas, silêncios) · imagem (PySceneDetect, movimento/flashes via OpenCV, expressão na webcam).
4. **Pontuação combinada** (ver R3) → candidatos de 15–60 s com motivo.
5. **Revisão manual** no painel: aprovar, rejeitar, editar.
6. **Render**: 1080×1920, webcam em cima, gameplay embaixo, legenda animada ASS, **marca d'água** (ver R4), loudnorm −14 LUFS, MP4 H.264/AAC.

## Requisitos adicionais

### R1 — Links do YouTube além de arquivos locais
- Campo no painel para colar link; download com `yt-dlp` (instalado apenas quando a Fase 1 chegar nesse ponto) para `01_Lives/`.
- O usuário confirma que o conteúdo é próprio ou autorizado antes de baixar.
- **Live em andamento** — limitações e opções:
  - Uma live ainda no ar não tem arquivo final; o YouTube só disponibiliza o VOD completo depois que ela termina (e às vezes leva horas para processar).
  - Opção A (recomendada): esperar terminar e processar o VOD.
  - Opção B: gravar a partir de agora com `yt-dlp --live-from-start` (quando o canal permite DVR) ou do ponto atual, e analisar em blocos de ~10 min enquanto grava. Mais pesado e sujeito a quedas.
  - Opção C: analisar só um trecho já transmitido (janela de DVR, limitada a poucas horas).
  - O painel mostra o estado ("ao vivo", "processando", "VOD pronto") e explica essas opções.

### R2 — Teste com vídeo curto antes de live inteira
- Primeira validação da Fase 1 com um vídeo de **2 a 5 minutos**.
- O painel terá um modo "teste rápido" (analisa só os primeiros N minutos) para validar layout, legenda e marca d'água antes de processar horas de vídeo.

### R3 — Seleção combinando transcrição, áudio e imagem, com revisão manual
- Pontuação por janela de 1 s = soma ponderada de três faixas: **texto**, **áudio**, **visual**. Nenhuma faixa sozinha decide.
- Cada corte mostra a nota de cada faixa e o motivo ("pico de áudio + risada + corte de cena").
- Timeline com mapa de calor das três faixas; o usuário pode criar um corte manualmente em qualquer ponto, ajustar início/fim e reordenar.
- Pesos ajustáveis no painel e recalibrados com o histórico de aprovações/rejeições.

### R4 — Marca d'água oficial CLIPØ
- Arquivo: `05_Identidade/marca-dagua.png` — usar **exatamente o PNG original**, preservando transparência (sem recompressão ou conversão do arquivo-fonte).
- Aplicada automaticamente em **todos** os cortes.
- **Preset v2 (feedback do usuário após assistir o 1º corte, 2026-11-18) — substitui os valores iniciais abaixo:**
  logo **visível com ~25% da largura** (270 px; margens transparentes do PNG recortadas só no filtro),
  **centralizada horizontalmente, 16 px abaixo da divisão webcam/gameplay** (y = 736 em 1080×1920),
  opacidade 85%, atrás dela um fundo discreto (área desfocada + véu preto 30%, padding 16×8 px) para não
  "vazar" o que está embaixo (ex.: logo do servidor do jogo). Em cenas sem divisão (zoom no rosto), a
  posição é a mesma — decisão pendente do usuário.
- (Valores iniciais, substituídos pelo preset v2:)
- Posição inicial: **centro-esquerdo** (vertical centralizada, encostada à esquerda com margem).
- Margem de segurança para TikTok/Reels/Shorts: evitar a coluna direita de botões (~15% da largura), o rodapé de legenda/descrição (~20% inferior) e o topo (~10%). Margem esquerda inicial ≈ 5% da largura (54 px em 1080).
- Tamanho inicial: **≈12% da largura** do vídeo (~130 px em 1080), mantendo proporção.
- Opacidade inicial: **70%**.
- Ajustáveis no painel: tamanho, posição (arrastar + presets), opacidade; salvos como preset.
- Prévia no player mostra a marca com os mesmos parâmetros antes de exportar, com guia opcional das zonas cobertas pelos apps.
- No MP4 final: FFmpeg `overlay` com `scale` e `colorchannelmixer=aa=0.70` (alfa preservado, formato `rgba`).
- **Status:** salvo em 2026-11-18 como cópia byte a byte de "Logo neon CLIPØ com palmeiras tropicais.png" (2172×724, RGBA, SHA-256 53e547bd…c6f).

### R5 — Prioridade editorial: cortes de altíssima qualidade (canal CLIPØ)
- Foco inicial: **lives do Tony** (registrado em 2026-11-18). Qualidade do corte > quantidade.

## Pendências da Fase 1 (registradas em 2026-11-18, corrigir depois)
Levantadas no teste real com `vE_4fsWDvR8` (5 min, motor v2). Resultados: `02_Cortes_IA/irritei-…-dfb9cd-teste300s/`.
1. **Sem compreensão semântica do humor (prioridade alta).** O motor só "entende" texto por palavras-chave
   (léxico) + tom de voz. Piadas sem grito nem palavra-chave (ironia, zoeira, resposta inesperada — ex.: o
   "personagem de cabelo rosa", 2:11) dependem do áudio para pontuar. Proposta: análise semântica local da
   transcrição em janelas (LLM local via MLX, sem custo recorrente) com nota de "graça/gancho/clímax" por
   trecho + justificativa; calibrar com os cortes aprovados/rejeitados (Fase 7).
2. **Fim de corte em chamada do narrador/editor**: em vídeos editados, falas do editor ("se preparem, porque…")
   entram no fim do corte quando o Whisper não pontua. Precisa de noção de "assunto" (semântica) ou diarização.
3. **Palavra solta do próximo assunto** ("Seguinte") agrupada pelo Whisper no fim da frase anterior.
4. **Falso positivo por edição**: cortes de cena/zoom de vídeos editados inflam a faixa visual (ex.: conversa
   morna com a polícia, nota 61). Em lives cruas (Tony) deve pesar menos, mas precisa de validação.
5. **Rótulo de categoria impreciso**: "Lance de gameplay"/"Grito" escolhidos pelo maior sinal, não pelo que
   o momento é. Depende do item 1.
6. **Webcam variável em vídeo editado**: o motor assume uma webcam fixa; vídeos editados trocam o formato
   (tela cheia, círculo, retângulo pequeno). Lives cruas normalmente têm webcam fixa.
7. **Sem diarização** (quem fala): não distingue streamer, convidados e personagens do RP.
8. **Validação pendente com live real do Tony** (horas de duração, webcam fixa, sem edição).

## Fase 2 mínima (autorizada em 2026-11-18: UM corte de teste)
- `app/clipo/render.py` + `clipo renderizar <pasta> <id> [--plano JSON]`. Saída em `03_Para_Editar/<pasta>/`.
- Teste: c02 do vídeo `vE_4fsWDvR8` (2:15,3–2:43,0) → `c02-vertical.mp4` (1080×1920, 60 fps, H.264 CRF 17,
  AAC 192k, −13,7 LUFS). Layout por cena: `webcam` (cam em cima 1080×720 + gameplay 1080×1200), `rosto`
  (9:16 no rosto, com recorte que acompanha o movimento) e `jogo` (16:9 inteiro sobre fundo desfocado).
- **Limitações registradas:**
  1. Planejamento automático do layout por cena **não é confiável em vídeo editado** (29 "cenas" falsas;
     rostos de personagens do GTA lidos como webcam). O teste usou plano conferido quadro a quadro
     (`c02.plano.json`). Lives cruas do Tony (webcam fixa) devem usar a detecção global da Fase 1 — validar.
  2. Ampliação: webcam pequena (482×272) vira 1080×720 e zooms da edição ~2,4× → imagem macia (fonte 1080p
     AV1 ~2,9 Mbps). Com live original (melhor bitrate) melhora.
  3. Legenda = transcrição do Whisper sem revisão (pode ter palavra errada; palavrões aparecem). Falta editor
     de legenda (Fase 5).
  4. Overlays de terceiros dentro da webcam (patrocínio de apostas "blaze") aparecem no corte.
  5. Trocas de layout seguem os cortes da edição original — muitas trocas em 28 s.
  6. Posição da legenda fixa (y=1400); em closes cobre o queixo.

## REQUISITO PERMANENTE — Qualidade audiovisual (registrado em 2026-11-18)
A qualidade do vídeo é **tão importante quanto a seleção dos cortes**. Todo render deve:
1. Capturar a **melhor qualidade disponível** da fonte autorizada (hoje o download limita a 1080p e prefere
   MP4 — revisar: escolher o maior bitrate/resolução disponível e só depois reduzir no render).
2. Exportar em **1080×1920 (9:16)**.
3. **Preservar 60 FPS** quando a fonte tiver (nunca inventar quadros).
4. Manter a **nitidez** da webcam e da gameplay; **não esticar, distorcer nem cortar rostos** ou elementos
   importantes (HUD essencial, legendas do jogo, personagem principal).
5. **Evitar recompressões intermediárias**: uma única codificação final, direto do arquivo original
   (prévias de revisão são separadas e nunca viram fonte do corte final).
6. **H.264** com **CRF/bitrate configuráveis** (padrão atual: CRF 17, preset slow, High@4.2, GOP 2 s,
   `+faststart`), compatível com TikTok, Reels e Shorts.
7. **Áudio sincronizado**, volume equilibrado (loudnorm −14 LUFS, pico −1,5 dBTP), **AAC 48 kHz**.
8. **Sem upscaling artificial desnecessário**: ampliar só o mínimo para preencher o layout; registrar o
   fator de ampliação de cada área (webcam, gameplay, closes).
9. **Verificação automática pós-render** (a implementar): resolução, FPS, codec/perfil, pix_fmt, bitrate,
   duração de áudio vs. vídeo (dessincronia > 1 quadro = erro), loudness, e fator de ampliação.
10. **Avisar quando a fonte limitar o resultado** (ex.: fonte 1080p a ~2,9 Mbps, webcam de 482×272 ampliada
    2,2× — caso do teste `vE_4fsWDvR8`).
Estado: o renderizador da Fase 2 mínima já cumpre 2, 3, 5, 6, 7; itens 1, 8, 9, 10 estão pendentes.
Alterações no motor de análise **não tocam** o renderizador.

## Ajustes visuais pendentes (registrados em 2026-11-18 — NÃO renderizar agora)
> **Itens 1 e 2 FEITOS em 2026-11-18 (preset visual v3, pedido após o 1º corte publicado do Tony).** O fundo escuro vinha do filtro do FFmpeg (o PNG oficial já tem alfa real e não foi alterado). Destaque da legenda = #C65BFF (ASS `&H00FF5BC6`). Item 3 (fonte) continua pendente.
O visual atual (`c02-vertical-v2-marca.mp4`) é suficiente para os testes. Quando o render voltar a ser prioridade:
1. **Marca d'água sem fundo preto**: remover a caixa (desfoque + véu escuro) atrás da logo, mantendo
   tamanho (~25% visível) e posição (centralizada, 16 px abaixo da divisão). Conferir legibilidade sobre
   fundos claros e sobre o logo do servidor do jogo.
   **Manter a logo centralizada logo abaixo da divisão** entre webcam e gameplay.
2. **Legendas brancas com destaque roxo vibrante** (hoje: destaque amarelo-alaranjado). Usar o roxo/magenta
   da identidade CLIPØ (amostrar a cor exata do PNG oficial, sem alterá-lo).
3. **Fonte moderna próxima da identidade CLIPØ** (letras largas, itálico/pesadas, estilo do "CLIPØ" do logo),
   no lugar da Avenir Next. Usar fonte com licença livre para uso comercial e guardá-la em `05_Identidade/`.
4. **Preservar a legibilidade e a sincronização das legendas** em qualquer mudança de estilo.

## Melhorias necessárias na seleção de momentos (feedback de 2026-11-18 — registrar, NÃO implementar ainda)
Feedback após assistir o c02: o corte "contém principalmente o streamer gritando, mas não apresenta uma
situação muito chamativa". O motor atual pontua **intensidade** (volume, tom, palavras-chave, movimento),
não **interesse**. Direção para a próxima evolução:
1. **Grito/volume não é prova de momento bom.** Rebaixar o peso do áudio isolado; grito sem contexto
   (sem preparação nem desfecho) deve ser penalizado, não premiado.
2. **Valorizar contexto e humor de verdade**: acontecimento inesperado, interação engraçada entre pessoas,
   reação com significado (a pessoa reage *a algo* que o espectador também vê/entende), virada/punchline.
3. **Estrutura narrativa preparação → acontecimento → reação/desfecho.** O corte precisa conter as três
   partes; janelas que só têm a reação (ou só a preparação) perdem nota. Bordas escolhidas pela estrutura,
   não só pelo pico.
4. **Penalizar**: trechos repetitivos (mesma frase/grito em loop), sem contexto para quem chega agora,
   "só gritaria", pedidos de curtida, conversa operacional (ex.: pedir número no tablet da polícia).
5. **Compreensão semântica** (ver Pendência 1 da Fase 1): avaliar a transcrição em janelas com um modelo
   local (MLX), pedindo nota separada para *contexto*, *humor/inesperado*, *desfecho* e uma frase de
   justificativa; combinar com os sinais atuais (que viram só "detector de candidatos").
6. **Linguagem honesta**: a nota é intensidade de sinais, não previsão de viralidade. Nunca chamar um corte
   de "viral" pela nota. (Aplicado: aviso no `relatorio.md`.)
7. **Calibração com feedback real**: guardar o que o usuário aprovou/rejeitou e por quê (ex.: c02 = "só
   gritaria") como gabarito para medir a nova seleção antes/depois — começando pelas lives do Tony.

## Proposta: seleção semântica de cortes (2026-11-18 — PRIORIDADE MÁXIMA, aguardando aprovação)
**Diagnóstico (vídeo de teste, 5 min, motor v2):** nos 6 cortes, o hype veio 52% da imagem, 30% do áudio e
só 18% do texto — e o "texto" é léxico (palavrões e "meu" contam como exaltação). O c02 teve texto 0,00 no
pico: foi escolhido por áudio alto + cortes de edição (188 dos 300 s marcados como "corte de cena"), e
ganhou +12 de "concordância" entre áudio e imagem sem nenhum conteúdo.
**Solução recomendada:** 2 estágios — sinais atuais viram só *gerador de candidatos e de bordas*; um
**LLM local (MLX, 7–9B em 4 bits, ~5 GB)** lê a transcrição numerada com marcas de eventos e dá notas por
critério (contexto, acontecimento, humor/inesperado, reação com significado, desfecho; penalidades:
repetição, só gritaria, operacional, pedido de curtida), escolhendo início/fim por número de frase.
Opcional e desligado por padrão: API paga, só com consentimento explícito.
**Plano incremental (cada etapa só avança se a métrica melhorar e os testes passarem):**
- Etapa 0 — Gabarito + `clipo avaliar` (Precisão@5, cobertura dos momentos marcados, % "só gritaria",
  bordas com preparação e desfecho, tempo e memória). Medir o v2 atual como linha de base.
- Etapa 1 — Correções baratas na heurística (v3): sem bônus de concordância sem texto, cortes de cena
  normalizados pelo ritmo de edição, palavrão ≠ exaltação, "meu" fora do léxico, penalidade de repetição,
  nota pela média e não pelo pico.
- Etapa 2 — Benchmark local de 2 modelos (velocidade, memória, JSON válido, acerto no gabarito).
- Etapa 3 — Juiz semântico atrás de `--semantico`, com cache e fallback para v3.
- Etapa 4 — Bordas narrativas (preparação → acontecimento → desfecho).
- Etapa 5 — Calibração com aprovações/rejeições (Fase 7); visão (VLM) e diarização depois.

## Etapas 0 e 1 da seleção — executadas em 2026-11-18
**Etapa 0 — gabarito e avaliação** (`app/clipo/avaliacao.py`):
- `clipo gabarito preparar <pasta> --versoes A B` junta os cortes de várias versões, **às cegas** (ids m01…,
  ordem embaralhada; quem sugeriu cada um fica em `gabarito_mapa.json`) e gera prévias 720p em `avaliacao/`.
- `clipo gabarito marcar <pasta> mXX bom|medio|ruim --motivo … --bordas ok|inicio|fim|ambas`;
  `clipo gabarito momento <pasta> --inicio 1:10 --fim 1:40` (momento que o usuário cortaria → cobertura).
- `clipo avaliar <pasta> --versoes A B` → `avaliacao.md`.
- **Automáticas** (sem pessoa): nº de cortes, sobreposição, duplicação por texto, começa/termina no meio da
  frase, termina em fragmento de outro assunto, pedido de curtida, palavrões, repetição, nota dependente de
  áudio/imagem, tempo. **Humanas** (só com avaliação): precisão@5, precisão geral, cobertura dos momentos
  marcados, taxa de "só gritaria", bordas percebidas, graça/contexto/desfecho. Sem avaliação = "pendente".
- Gabarito real do vídeo `vE_4fsWDvR8`: único veredito existente = c02 "ruim (só gritaria)", **derivado do
  texto do usuário** (item u01, a confirmar). 8 itens aguardando avaliação às cegas.
- Linha de base preservada: `02_Cortes_IA/*-v2-linha-de-base/` (e `*-antes-ajustes/` = v1).
**Etapa 1 — heurísticas v3** (`scoring.py`, `text_signals.py`; versão do motor = 3):
- Palavrão virou categoria própria (não pontua); "meu" e "bora" saíram da exaltação; "evento de jogo" 0,6→0,45;
  divulgação (link na bio, cupom, patrocínio) junto com pedido de curtida.
- Áudio: grito 1,0→0,6; volume 0,5→0,25; susto 0,8. Imagem: corte de cena e "reação na webcam" escalados
  pelo ritmo de edição (fator 0,15–1); clarão no mesmo segundo de um corte de cena não conta; ação 0,7→0,5.
- **Portão de conteúdo**: áudio+imagem só valem inteiros se houver conteúdo na fala (léxico de evento, diálogo
  com ?/!, risada real) a até ±6 s. Sem conteúdo no corte: nota máxima 50.
- Nota: média 55% / pico 45% (antes 35/65). Bônus de concordância só se a fala concordar.
- Estrutura contexto→acontecimento→reação: +6 se completa; −6 sem contexto antes; −6 sem reação depois.
- Penalidades: gritaria sem conteúdo −10; repetição −5 a −15; excesso de palavrão −5.
- Bordas: fim em fragmento de outro assunto ("Seguinte") é removido.
**Resultado (mesmas condições, transcrição e imagem em cache):** sintético: 3/3 eventos, 0 falsos positivos
(igual ao v2). Real (5 min): v2 = 6 cortes, 2 com problema de borda, 3 dependentes de áudio/imagem; v3 = 2
cortes, 0 problemas automáticos. **Mas**: o c02 rejeitado continua no v3 (nota 75→48, 2º lugar) e o v3
derrubou momentos que podem ser bons (abertura 0:00, "Tu é ladrão…" 0:45, insultos 4:40) por falta de
evidência lexical — risco de perda de cobertura que **só a avaliação humana** confirma. Precisão real: pendente.

## Teste 30 min — BisteconeLive `qicAK6yHoYo` (2026-11-18, motor v3 sem alterações, autorizado pelo usuário)
- Fonte: "BAGUNÇA EM LOS SANTOS | GTA 5 INÍCIO DE GAMEPLAY" (1:02:08, reposição de live da Twitch, webcam fixa
  + chat na tela). Baixados só 0:00–30:00 em **1440p30 AV1 (~5,5 Mbps), 1,28 GB, 20 min de download** (novo
  `--qualidade`, padrão segue 1080). A fonte não tem 60 fps.
- Análise 284 s (6,3× tempo real: Whisper 64 s, imagem 218 s); RSS máx. 0,85 GB; "peak memory footprint" do
  macOS 7,1 GB (inclui memória unificada da GPU/MLX do Whisper). Sem erros.
- 15 candidatos (limite `max_cortes`=15), notas 37–72; 0 problemas automáticos de borda/sobreposição.
  Webcam: auto-moldura 56%, posição certa (direita, abaixo do chat), caixa ~4% justa à esquerda/topo.
- Resultados: `02_Cortes_IA/bagunca-…-a983d7-teste1800s/` (relatorio.md, avaliacao.md, prévias às cegas
  m01–m15 em `avaliacao/`). Avaliação humana **pendente**.
- **Problemas novos achados (registrar, não corrigidos):**
  1. **Diálogo do jogo vira "fala"**: cenas em inglês são traduzidas pelo Whisper (idioma fixo `pt`), com confiança
     por palavra baixa (21% das palavras < 0,6). 4/15 candidatos têm 44–70% de palavras assim (c02, c03, c04, c14
     — 2º, 3º e 4º lugares). Ideias: descartar/pesar por confiança da palavra, detecção de idioma por segmento,
     separar voz do streamer (diarização) — para a próxima etapa.
  2. **Fala operacional da live** pontua: salves para o chat ("Um salve de Letícia, Miguel…"), teste de PC/FPS
     ("Estamos testando o PC", "E aí, FPS? Tudo ok, chat?").
  3. **Mesmo acontecimento fatiado em 2 cortes** (c05 8:03–8:40 e c06 8:38–9:12, tiroteio do Trevor).
  4. **Repetição não detectada** em c11 ("A mala canta, rapaz!" repetido; 60 s).
  5. Chat da Twitch na tela ("KKKKKK") é um sinal de reação do público ainda não usado (OCR — futuro).

## Nova direção: CLIPØ especializado em GTA 6 (2026-11-18 — diagnóstico e plano, AGUARDANDO AUTORIZAÇÃO)
**Feedback geral do usuário (teste Bistecone 30 min)**: razoavelmente bom, alguns momentos interessantes, mas
falsos positivos; Whisper confundiu falas de personagens com o streamer; cortes curtos demais; momentos bons
também são descobertas/acontecimentos de gameplay. Registrado em `gabarito.json` → `avaliacao_geral`
(sem notas individuais).
**Categorias-alvo**: Descoberta · Ação · Humor · Curiosidade/Narrativa. **Duração**: alvo 60–90 s, até 120 s se a
narrativa justificar, sem esticar; momento que não sustenta 60 s é registrado como "curto natural".
**Diagnóstico (medido no teste de 30 min):**
- Duração: média 31 s (máx. 60), 0/15 ≥ 60 s — config atual mira 30 s. Os 15 cortes são pedaços de ~5 arcos
  maiores (ex.: tiroteio do Trevor 7:36–9:12 = 96 s virou c13+c05+c06).
- Vozes: 21% das palavras com confiança < 0,6. Experimento (24 trechos): confiança alta → 12/12 "pt"; confiança
  baixa → 8/12 detectados como **inglês** pelo próprio Whisper (com o texto original) — custo ~0,75 s/trecho.
  Estéreo (lado/meio): streamer 0,32 × jogo 0,19 (mediana), muita sobreposição → só sinal auxiliar.
  Minimapa ausente **não** separa vozes (NPCs falam durante a jogabilidade; streamer fala nas cutscenes) → serve
  para marcar cenas de história. **Legendas do jogo em PT aparecem na tela** durante falas de personagens →
  OCR (Apple Vision, nativo do macOS) = melhor sinal de "voz de personagem" + texto oficial correto.
- Fala operacional da live (salves, PC/FPS, perguntas ao chat) pontua como conteúdo.
**Arquitetura proposta (v4):** (1) ingestão; (2) "quem fala" por trecho — streamer / personagem / outro jogador /
música-rádio-efeitos — combinando OCR de legenda, idioma por trecho + confiança do Whisper, assinatura de voz do
streamer (embeddings pequenos), movimento da boca na webcam, classificador de eventos sonoros; nada é descartado,
cada trecho ganha rótulo; (3) sinais por categoria (glossário GTA 6 editável, novidade visual por embeddings,
eventos sonoros de ação, OCR de chat "KKKK"/textos de missão, cutscene); (4) construtor de arcos 60–90/120 s
(preparação → acontecimento → conclusão, corte por densidade de conteúdo, junta candidatos vizinhos);
(5) juiz semântico LLM local opcional; (6) ranking com diversidade + avaliação às cegas.
**Etapas seguras sem baixar modelos (propostas):** S1 perfis de duração configuráveis; S2 construtor de arcos;
S3 rótulo de fonte da fala v0 (confiança + idioma por trecho com o Whisper já instalado, texto original guardado);
S4 OCR de legendas do jogo e do chat (Apple Vision — exige só o pacote pip `pyobjc-framework-Vision`, sem modelo);
S5 penalidade de fala operacional; S6 categorias provisórias + glossário GTA 6 editável; S7 nº de candidatos
proporcional à duração + diversidade; S8 métricas de duração/arco no `clipo avaliar`.
**Depois, com aprovação:** benchmark de LLMs locais (7–9B e 3–4B em 4 bits via MLX; licença, memória, tok/s,
JSON válido, PT/EN, alucinação sobre GTA 6, precisão no gabarito), embeddings de voz, classificador de áudio,
embeddings visuais. Estimativa total v4: ~10–15 min por 30 min de vídeo, pico ~6 GB, estágios sequenciais.

## Motor v4 — S1, S2, S3, S5, S8 implementados (2026-11-18, autorizado; S4/LLM/render NÃO)
- **S1 perfis** (`--perfil curto|gta6`; padrão `curto` = valores originais). gta6: preferência 60–90 s, até 120,
  `min_clip` 20 (abaixo de 60 só como "curto natural"), até 30 candidatos. Saída em pasta própria `…-gta6`;
  **trava**: `analisar` recusa gravar sobre resultados de outra versão/perfil (`--rotulo` cria pasta nova).
- **S2 arcos** (`arcos.py`): parte dos MESMOS momentos do perfil curto; junta só se ≤12 s, sem 6 s de tempo
  morto contínuo e sem ponte operacional; estende por frases contínuas (pausa ≤4 s, não operacionais) até 60 s
  (máx. 25 s antes / 20 s depois); senão "curto natural". Nota = melhor momento (+2/momento extra, máx. +4) −
  tempo morto acrescentado pelo arco. Duração não dá pontos.
- **S3 quem fala v0** (`fontes.py`): confiança ≥0,75 = streamer; abaixo, Whisper detecta idioma do trecho
  (≠pt = personagem, guarda texto original; pt <0,5 = incerto). Fala de personagem não conta como reação;
  conta como conteúdo fraco (narrativa). Relatório mostra `[jogo] texto original`. Cache `.fontes.json`.
- **S5 operacional**: léxico (salve, chat, FPS, PC, live, inscritos…) avaliado por FRASE (inclui salves e listas
  de nomes); reduz hype e nota (>25% da fala do corte). Palavra solta não contamina a reação vizinha.
- **S8 métricas** (`clipo avaliar`): duração (média, faixas, curtos naturais), tempo morto, fala operacional,
  diálogo de jogo, fragmentação, arcos com vários momentos e **cobertura entre versões**.
- **Resultado automático (mesma fonte e cache)**: Bistecone 30 min — v3: 15 cortes, média 31 s, 0 ≥60 s,
  6 vizinhos fragmentados; v4-gta6: 10 cortes, média 71 s (5 de 60–90, 3 de 90–120, 2 curtos naturais),
  2 vizinhos, 7 arcos com vários momentos, cobre 15/15 cortes do v3, 0 problemas de borda. Quem fala: streamer
  83%, personagem 14%, incerto 3%. Paulinho: 2 cortes de ~63 s, 0 problemas de borda. Sintético: 3/3 eventos
  nos dois perfis. Tempo: separação de vozes ~95 s por 30 min (1ª vez; depois cache); RSS ~1,35 GB.
  **Qualidade percebida: pendente** — prévias às cegas em `…-gta6/avaliacao/`.
- Problemas que continuam: salves com nota 36 (último lugar, ainda acima do mínimo); corte com ~33% de diálogo
  de jogo limitado a 50 por "sem conteúdo"; o c02 do Paulinho (rejeitado pelo usuário) segue dentro de um arco;
  outros jogadores em PT e personagens dublados não são separados (precisa S4/voz).
- Incidente: uma execução com variáveis no zsh baixou os vídeos COMPLETOS (Bistecone 884 MB, Paulinho 796 MB)
  e criou `…-ded-3ad1d9/`, `…-32d574/` + ~195 MB de cache. Nada sobrescrito; aguardando autorização para excluir.

## Live do Tony `FxieCip9ZA8` (2026-11-18, autorizado pelo usuário) — produção de até 10 cortes
- Live com restrição de idade: leitura via `--cookies chrome` (só leitura; nunca postar). Instalados `deno`
  (Homebrew) e `yt-dlp-ejs` (.venv) — necessários para o yt-dlp resolver os desafios JS do YouTube.
- **Captura em blocos pelo DVR** (`clipo live status|capturar`, `app/clipo/live.py`): fragmentos DASH `&sq=N`
  de 5 s desde o início da live; baixa só o intervalo pedido (vídeo 1440p60 VP9 + áudio AAC), junta sem
  recompressão, grava `.json` com a posição na live; nunca sobrescreve. Blocos de 30 min com 90 s de
  sobreposição em `01_Lives/tony-FxieCip9ZA8-2026-11-18/`.
- **Correção no construtor de arcos (travamento)**: frase curtíssima dentro do fim do momento + frase colada
  → laço sem fim em `arcos.construir`. Agora cada frase entra no máximo uma vez por arco. Comprovado que não
  altera resultados que terminavam (Bistecone gta6 repetido em pasta temporária: 10 cortes idênticos).
- **Layout**: a detecção automática por cena falhou no Tony (rostos de personagens viraram "webcam"). Usado
  plano fixo medido `03_Para_Editar/tony-…/plano-webcam-tony.json` (`--plano`), sem mudar o renderizador.
- **Legenda**: trechos `personagem_provavel` ficam fora da legenda (o jogo já mostra a dele; a "tradução" do
  Whisper sairia como fala do streamer) — `03_Para_Editar/tony-…/finalizar_tony.py`.
- Entregas em `04_Finalizados/tony-FxieCip9ZA8-2026-11-18/`. `tony-0h32-primeiro-assalto.mp4` saiu com o
  visual v2 (já publicado pelo usuário; não sobrescrever). Os seguintes usam o visual v3.

- **Resultado (até 6:00 de live, 12 blocos analisados)**: 7 cortes em `04_Finalizados/tony-FxieCip9ZA8-2026-11-18/`
  (0h32 assalto [visual v2, publicado], 0h58 chegada, 1h39 cobra, 1h52 escopeta, 2h58 velho, 3h33 carro, 4h29 aura).
  Blocos 1, 11, 12 fracos (pré-jogo/chat/missões). Reservas não renderizadas: 0:46 "teste de NPC", 2:02 "a polícia
  tem sua descrição", 4:31 "sobrou algo pro Betinho". Limitações: alertas do LivePix aparecem no gameplay; erros
  pontuais de transcrição em gritos; volume −12,8 a −15,2 LUFS em cortes curtos (loudnorm linear).

- **Continuação 6:00+ (2026-11-18)**: blocos 13–15 (até 7:30) capturados; a live terminou (`post_live`) durante a
  captura do bloco 16 → DVR indisponível (7:30–fim só quando o VOD for publicado). +2 cortes: `tony-6h25-bicho-misterioso-na-ilha.mp4`
  (112 s; a criatura não aparece com clareza, tensão pelo áudio) e `tony-7h22-chegando-na-balada-flopada.mp4` (116 s).
  Total: **9 cortes**. Reserva: 7:20 "carros de luxo na porta da balada" (imagem fraca). Lição: o `pgrep` das filas
  casava com o próprio comando do Monitor (nome do log no argumento) — usar padrões que não apareçam em outros comandos.

## Kick (investigação 2026-11-18 — NADA implementado/baixado; aguarda autorização)
- yt-dlp 2026.10.26 já tem extratores `kick:vod` (kick.com/<canal>/videos/<uuid>), `kick:live`, `kick:clip`;
  usam `impersonate=True` (Cloudflare) → falta `curl_cffi` no .venv (`yt-dlp[curl-cffi]`, pacote pequeno).
- CLIPØ hoje só aceita YouTube (`ingest.YOUTUBE_RE`) ou arquivo local. Adaptação mínima: generalizar o
  reconhecimento de link (YouTube|Kick) em `ingest.py`, mesmo caminho do yt-dlp (`download_ranges` funciona com
  HLS), sufixos de nome iguais. Análise, arcos, render, `plano` de webcam e finalização são reaproveitados sem
  duplicar código (só um plano de webcam por streamer).
- Qualidade: VOD da Kick é HLS (variante "source", normalmente H.264 + AAC) → baixar a melhor variante e juntar
  sem recompressão (`-c copy`); render final continua no nosso pipeline.
- Restrições: autorização do criador; Termos de Uso da Kick; VODs só para inscritos exigem login (não contornar);
  VODs podem expirar; cuidado com conteúdo de apostas/cassino (regras do TikTok/Instagram/YouTube).

## Fim da live do Tony e cena do clube (2026-11-18)
- VOD bloqueado pelo YouTube (reivindicação da WMG) e DVR desligado → 7:30–fim irrecuperável. 15 blocos (0–7:30).
- Cena do clube (7:27–7:30, fim do bloco 15): a parte engraçada acontece durante uma dança privada em close
  (lingerie fio-dental, foco no quadril) → alto risco de restrição de idade/remoção no YouTube; desfecho perdido
  depois de 7:30. **Não renderizada.** Total da live: 9 cortes (não forçar o 10º).
- **Atualização (pedido do usuário, para o Instagram Reels, postagem MANUAL)**: renderizado
  `tony-7h27-clube-danca-privada.mp4` (27,8 s) = 2 partes do bloco 15 (1751,6–1764,4 e 1784,0–1799,0) com corte
  seco que remove 18 s sem fala de close na dançarina; juntadas sem recompressão (partes e lista em 03_Para_Editar).
  Publicação automática no YouTube: **descartada pelo usuário** (módulo fica no código, sem uso).

## Publicação no YouTube Shorts — preparada, NÃO conectada (2026-11-18)
- `app/clipo/publicacao.py` + `clipo publicar aprovar|planejar|fila|processar|conectar`; testes simulados em
  `test_publicacao.py`. Registro em `.clipo/publicacao/registro.json` (chave = SHA-256 do MP4).
- Fluxo: aprovado → enviado_privado (videos.insert) → conferido (videos.list) → agendado (videos.update publishAt).
  Horários (Brasília): 10:00, 12:30, 15:30, 19:00, 21:30; folga mínima de 60 min.
- Escopos OAuth: youtube.upload + youtube.force-ssl (necessário para agendar DEPOIS de conferir).
- Envio real só com: bibliotecas do Google instaladas (autorização), client_secret.json, `clipo publicar conectar`
  e `processar --confirmar`. Projetos de API não auditados só publicam como PRIVADO (auditoria do YouTube).
- Sugestões de títulos do Tony: `03_Para_Editar/tony-…/sugestoes_publicacao.md`.

## Kick — piloto Kosky (2026-11-18, autorizado; trecho 1:00–1:30)
- VOD `01a1ee2f-…` (13:25:36, público): yt-dlp leu metadados e formatos (melhor: 1080p60 H.264 ~9,9 Mbps,
  ~2,1 GB/30 min). O DOWNLOAD falhou: a API de reprodução passou a devolver `playback_url.vod` vazio
  ("Failed to obtain m3u8 URL"); canal não estava ao vivo. `curl_cffi` instalado (autorizado) não resolveu.
  Sondagem de endpoints não documentados foi bloqueada pelo ambiente — encerrada. NADA baixado.
  Próximos passos possíveis: tentar de novo mais tarde; atualizar o yt-dlp (com teste de regressão do YouTube);
  ou o usuário fornecer o trecho como arquivo local.
- 2026-11-19 00:34: yt-dlp 2026.10.26 já é a versão estável mais recente do PyPI (nada a atualizar). Novo teste
  pelo procedimento normal: mesmo erro. Parado; aguardando o usuário fornecer o VOD como arquivo local em
  `01_Lives/kosky-01a1ee2f-2026-11-18/` (pasta criada, vazia).
- 2026-11-19: usuário confirmou que o VOD toca no navegador. Última tentativa normal e UMA tentativa com
  `--cookies-from-browser chrome` (autorizada): mesmo erro. Parado. Nightly do yt-dlp NÃO instalada (sem autorização).
- 2026-11-19: nightly 2026.11.17.232707 testada em ambiente ISOLADO (`.clipo/ytdlp-nightly`; projeto segue na
  estável 2026.10.26). Uma tentativa sem cookies: mesmo erro. Parado — falta obter o arquivo por outra via autorizada.

## Motor v5 (piloto, 2026-11-18) — `app/clipo/humor.py` + `app/clipo/montagem.py` (v4 intacto)
- Roda por cima de uma análise pronta. Humor por contexto (ironia, provocação, absurdo, exagero, risada após
  fala, setup→reação, troca de vozes); grito/palavrão sozinhos não contam. Timing setup→payoff→reação
  (pausa só interrompe se for tempo MORTO: sem fala, empolgação, ação e som). Microedições com motivo:
  corte seco (silêncio morto ≥3,5 s), zoom na webcam (risada após payoff), replay (evento visual excepcional
  sem fala); pausa cômica só sugestão; efeito sonoro nunca (sem recurso licenciado).
- Avaliação nos 15 blocos do Tony (referência = 10 cortes aprovados; viés a favor do v4):
  seleção empatou (6×6 aprovados no top-3); v5 subiu escopeta 11º→2º e chegada 6º→2º, mas derrubou
  cobra/assalto (humor situacional sem frase de piada). Timing: erro mediano início/fim v4 7,4/5,4 s × v5 13,1/11,4 s
  → v5 NÃO substitui o arco v4. Microedições: removem 5–33 s de silêncio morto em 7 de 9 cortes, preservando
  tensão sonora (grito do bicho, briga). Demos para validação visual: `03_Para_Editar/v5-piloto/` (bicho 112→80 s,
  cobra 71→56 s) + `demos_v5.json` com as decisões.

## Caçador de virais — piloto Kosky (2026-11-19)
- Descoberta só por metadados (yt-dlp, extratores oficiais): 60 clipes públicos em kick.com/kosky/clips; 48 de
  GTA VI, todos de 18/11 07:59–21:31 (mesma live do VOD autorizado). Métricas verificadas: views, duração, data;
  views/h calculado. Curtidas/comentários indisponíveis na Kick (não estimados). YouTube: busca leve sem métricas
  → só referência (reedições de terceiros não são reutilizáveis).
- Lista: `03_Para_Editar/kosky-cacador/candidatos_kosky.md` (top 20 + 5 provisórios). Metadados em `.clipo/cacador/`.
- Download dos clipes para análise/edição BLOQUEADO pelo ambiente (exige permissão explícita do usuário).
  Nada baixado nem renderizado.
- 2026-11-19 (autorizado pelo usuário: reutilizar/reeditar clipes dos streamers parceiros): top 20 baixados para
  `01_Lives/kosky-clipes-kick-2026-11-18/`, analisados com v4 (perfil curto) + v5. 20 clipes = ~11 momentos distintos
  (02/11/18 = mesmo bug; 01/05/10/13/20 = mesmo clube; 04/14 = mesma cena).
- Renderizados (decisão editorial; layout por clipe — webcam muda de lugar ao longo da live):
  `04_Finalizados/kosky-clipes-kick-2026-11-18/kosky-primeiro-brasileiro-a-quebrar-o-gta6.mp4` (53,3 s) e
  `kosky-foto-do-pe-dos-npc.mp4` (18,4 s). Sem microedições (v5 não achou motivo). Decisões em `03_Para_Editar/kosky-…/decisoes.json`.
- **Erros do motor para corrigir depois**: (1) no clipe do bug, v4 e v5 NÃO acharam o melhor trecho (0–55 s: bug +
  ironia "primeiro do Brasil… cavei minha vaguinha"); v4 escolheu conversa posterior, v5 deu humor 0 — o humor é
  ironia/autopromoção sem palavra-chave nem grito. (2) "imagina": piada falada baixo, sem grito → v4 não sugeriu
  nenhum corte. (3) humor situacional visual (planta "evaporou", caminhão) é invisível para a análise atual.
- Não renderizados: clube "constrangido em live" (mais visto, engraçado, mas dançarina sem sutiã em close em boa parte
  do clipe — decisão do usuário); chuveiro (nudez); "Mandy/Rockstar" (médio, sexualizado).

## Lote 2026-11-20 (caçador de virais, 2026-11-19)
- Descoberta: Kosky tem ≥253 clipes de GTA VI na Kick (todos da live de 18/11); +40 baixados (aprovação do usuário),
  total 60 analisados (v4 curto + v5) ≈ 20 momentos distintos (muitos duplicados). Tony: nada novo de GTA VI.
  Outros criadores BR (Davy Jones, Paulinho, Alanzoka, Casimiro, Flow, SanInPlay…) só listados — sem autorização
  confirmada (`03_Para_Editar/lote-2026-11-20/candidatos_outros_criadores.md`). Busca por data do YouTube retornou vazia.
- Produzidos 3: `04_Finalizados/lote-2026-11-20/` (JBL 97 s, paraquedas 37 s, chimpanzé 64 s) + fichas .md +
  RESUMO_POSTAGEM.md. Descartados por conteúdo: cadeira motorizada (atropela cachorro/idosa), clube (nudez),
  chuveiro (nudez), Mandy/orca (médios), animal afogado.
- Microedições v5 revisadas uma a uma: 2 aceitas, 2 rejeitadas (v5 queria cortar a queda do paraquedas e o pedido
  do NPC — não enxerga ação visual no céu/mar nem contexto na legenda do jogo).
- **Erro de layout**: medição automática pegou o MINIMAPA (bordas fixas) como webcam no clipe do chimpanzé → 1ª
  versão movida para `03_Para_Editar/lote-2026-11-20/descartado-minimapa/`. Sempre conferir a faixa de cima
  visualmente antes de entregar.

## Operação Madrugada (2026-11-19) — ver `OPERACAO_MADRUGADA.md`
Regra nova do usuário: **prefiro um corte um pouco mais longo do que um corte que perde a piada.**
Referências: excelentes = Kosky bug e foto do pé; medianos = JBL/paraquedas/chimpanzé (timing+contexto).
Resultados-chave: (1) os 3 medianos usaram o clipe da Kick inteiro — o contexto estava FORA da fonte; costura por
áudio recupera (prova: +34 s no chimpanzé); (2) CORTE_SEGURO reduz perda mediana 44→34 s sem piorar nada; (3) nota
contextual (viral.py) separa clipes bons/ruins muito melhor que o v4 (AUC 0,97 × 0,80), mas é PIOR dentro de lives
longas — fica para o caçador de clipes; (4) webcam por rosto persistente acerta 6/6 com plano do criador.

## Fases
| Fase | Entrega |
|---|---|
| 0 | Homebrew, FFmpeg, uv, Python 3.12 isolado, testes do ambiente |
| 1 | Ingestão (arquivo + link), transcrição, sinais, pontuação combinada — validado com vídeo de 2–5 min |
| 2 | Render vertical, legenda animada, marca d'água, MP4 |
| 3 | Backend FastAPI, fila, SQLite |
| 4 | Painel (tema escuro, paleta pôr do sol/neon), prévia com marca d'água |
| 5 | Editor: corte, legenda, recorte, marca d'água, pesos |
| 6 | Skill `clipo-editor` |
| 7 | Calibração pelas aprovações/rejeições |


## Motor de Histórias Virais (protótipo, 2026-11-19)
Pedido do usuário: identificar acontecimentos completos (setup → desfecho → reação), com análise visual e contextual,
sem só aumentar o léxico. Decisão do usuário: margem padrão de ~2 s (CORTE_SEGURO "padrao"); "seguro" só como opção.
Relatório completo: `03_Para_Editar/laboratorio-historias/RELATORIO_MOTOR_HISTORIAS.md`.
- Entra no principal (candidatos, se aprovado): ranqueamento de clipes prontos do caçador; penalidade de gritaria por
  contraste; "começo natural" e aviso de contexto fora do arquivo.
- NÃO entra: os sinais visuais nas lives longas (pioraram o Tony); a calibração por criador.
- Pendente de autorização: classificador de riso AudioSet (~350 MB) e LLM 4B MLX (~2,3 GB) para julgar o sentido.
- Pendente de avaliação: prévias p1–p3.

## Pé Grande do Tony — principal caso de sucesso observado (2026-11-19)
- `tony-6h25-bicho-misterioso-na-ilha.mp4` (b13 1640,71–1752,66 s, 112 s).
- Números reais informados pelo usuário em 2026-11-19: Reels 22.400 · TikTok 2.678 · Shorts 1.500 = **26.578**.
  Gravados na memória editorial (medição datada) e marcado como `caso_principal`.
- Relatório: `03_Para_Editar/laboratorio-pe-grande/RELATORIO_PE_GRANDE.md` (medidas em `medidas.json`).
- O que o corte tem:
  - gancho inusitado no 1º segundo ("tem um dinossauro aqui dentro");
  - mistério sem resposta e final em aberto;
  - descoberta no GTA 6;
  - menor energia e menos fala de todos os cortes (silêncio tenso de 23 s).
- v4 não teve candidato; o motor de histórias o pôs em 36º de 54.
- Hipóteses H1–H6 a TESTAR (descoberta > ação genérica; gancho em 2 s; final aberto; silêncio tenso; efeito
  Reels/conta; fala com o chat). **Pesos NÃO alterados**; v4 segue padrão.
- Conflito registrado: "começo natural / sem contexto" (dos inferiores do Kosky) × abrir no gancho (Pé Grande).
- Prévias P1–P3 do motor de histórias foram REJEITADAS pelo usuário (registradas como "ruim", motivo não informado).
- Memória: `metricas()` agora guarda série datada em `medicoes`; novos `desempenho()`, `marcar_caso()`,
  `chave_por_arquivo()`. 92 testes.
- Faltam: números dos outros cortes postados e medições em 24 h/72 h/7 d.

## PRIORIDADE ABSOLUTA (2026-11-19): escolher momentos que um bom editor escolheria
- **Correção do editor sobre o Pé Grande:** funcionou por ser engraçado, interessante e bem cortado; NÃO atribuir a
  mistério. O padrão "mistério" ficou *inconclusivo*. Não virar detector de mistério.
- **Feedback registrado como dado:**
  - P1 e P2 = sem graça; P3 = jogo errado (GTA 5);
  - gritaria, palavrão e movimento ≠ graça;
  - conversa calma pode ser ótima;
  - corte longo vale se continuar interessante.
- **Diagnóstico**, em blocos nunca usados para ajuste (b05, b07, b09, b12, b14):
  - o v4 não teve candidato para nenhum dos 3 momentos escolhidos;
  - o motor de histórias os pôs em 8º–13º;
  - no topo: cutscene traduzida pelo Whisper (marcada como streamer), ruído, chat.
  - Causas: nota acústica, piada na tela invisível ao motor, atribuição de voz, nenhuma semântica, sem checagem de
    jogo nem do recorte 9:16.
- **Implementado (experimental; v4 segue padrão):** `app/clipo/selecao.py`, com seleção em etapas.

  | Etapa | O que faz |
  |---|---|
  | 1. Candidatos | v4 ∪ histórias top-k (k=25 → 12/12 bons, ~28 por bloco) |
  | 2. Dossiê | contexto, medidas, alertas, recorte vertical, `identificar_jogo` |
  | 3. Julgamento | humano, ou LLM local SE autorizado |

- **Memória editorial:**
  - três camadas separadas (humano / motor / plataformas);
  - motivos de rejeição novos, jogo, status;
  - referências externas (14, só metadados) e padrões com status e evidências.
- 96 testes.
- **3 cortes novos para REVISÃO** em `03_Para_Editar/novos-cortes-2026-11-19/`:
  - app de namoro (b09);
  - selfie com desentupidor (b05);
  - PS5 / jogo dentro do jogo (b07, aposta média).

  Lab: `03_Para_Editar/laboratorio-selecao-2026-11-19/` (RELATORIO_SELECAO.md, dossiês, comparação, referências).
- **Pendente:**
  - avaliação dos 3 cortes pelo usuário;
  - autorização (ou não) de LLM 4B/VLM local para a Etapa 3;
  - métricas 24 h / 72 h / 7 d de tudo que for postado.

## Prévia de layout com TÍTULO sobreposto (2026-11-19) — NÃO é padrão ainda
- **Pedido:** título sobreposto na divisão webcam|gameplay. Sem faixa nem fundo. Webcam e gameplay **idênticos** ao
  visual v3 aprovado.
- **Implementado** como `estilo` opcional em `render.render_clip` (`render.ESTILO_TITULO_V1`). Sem `estilo`, o ASS e
  a marca saem idênticos à versão anterior (verificado; cópia em `.clipo/cache/render.py.antes-titulo-2026-11-19`).

  | Elemento | Prévia |
  |---|---|
  | Título | Futura Condensed ExtraBold 96, rosa #FF3EA5, contorno 6, sombra 4, até 2 linhas, centrado em y=720 |
  | Marca | 22% menor (270→210 px), 110 px à esquerda, logo abaixo do título |
  | Legenda | 84→74 (−12%), y 1400→1460 |

- **Prévias:** `03_Para_Editar/previa-layout-titulo-2026-11-19/previa-titulo-app-de-namoro-v2.mp4`; a v1 é a mesma
  com Futura comum, mais fraca.
- **Pendente:** aprovação visual do usuário antes de virar padrão.
- **Prévia 3 (2026-11-19):** `previa-titulo-app-de-namoro-v3.mp4` + `quadro-previa-v3.jpg`.
  - **Título** "O TINDER DO GTA 6 💀" desenhado em PNG por `app/clipo/titulo.py` (Pillow, instalado no .venv, ~4 MB):
    Futura Condensed ExtraBold 86 (−10%), degradê rosa, contorno ameixa, sombra suave, emoji Apple.
  - **Marca:** 216 px (−20% vs v3), ~130 px à esquerda, opaca, com sombra suave no formato da logo (sem caixa).
    Na prévia 2 ela existia, mas sumia visualmente sobre fundo claro.
  - **Legenda:** Avenir Next Demi Bold 70, contorno 4,5, y=1480.
  - `render.ESTILO_TITULO_V2` é opcional; sem `estilo`, o padrão continua idêntico (verificado). Não aplicado a
    outros cortes.
- **Layout v3 APROVADO pelo usuário (2026-11-19)**, com 2 ajustes testados na **prévia 4**
  (`previa-titulo-app-de-namoro-v4.mp4` + `quadro-previa-v4.jpg`):
  - marca 70 px mais à esquerda (x=232), mesmo tamanho e transparência;
  - legenda em **Poppins SemiBold 66** (OFL, `05_Identidade/fontes/`, usada via `fontsdir`, nada instalado no
    sistema), espaçamento 1,5, contorno 4, sombra 2,5, blur 0,7.
  - Título, divisão, enquadramento, áudio e duração inalterados. `render.ESTILO_TITULO_V3` é opcional; ainda NÃO é
    padrão nem foi aplicado a outros cortes.

## Rodada de OUTROS CRIADORES (2026-11-19)
- **Aprovações registradas:** app de namoro, selfie com desentupidor e PS5 = aprovados pelo usuário, status
  `salvo_para_postagem` (sem métricas).
- **4 cortes em revisão** em `03_Para_Editar/rodada-criadores-2026-11-19/` (por criador/fonte):
  - Paulinho: sinuca, perfil psicopata, táxi realista;
  - Davy: primeira morte.

  Todos são GTA 6 (título + interface). O v4 achou só 1 de 4.
- **Fontes:**
  - trechos baixados de VODs dos canais PRINCIPAIS (~2 GB em `01_Lives/paulinho-*`, `01_Lives/davyjones-*`);
  - trechos escolhidos por comentários com marcação de tempo;
  - Kosky esgotado, BlackoutZ só Fortnite.
- **Juiz semântico:** `03_Para_Editar/laboratorio-juiz-semantico/benchmark_juiz.py` está pronto, com 15 itens rotulados
  (dev/teste). Roda em modo seco; a execução real espera autorização para `mlx-lm` + modelo.

  Tamanhos reais em 2026-11-19:

  | Modelo | Tamanho |
  |---|---|
  | Qwen3-4B-4bit | 2,28 GB |
  | Qwen3-VL-4B | 3,11 GB |
  | Gemma-3-4B | 3,44 GB |
  | Qwen3-8B | 4,62 GB |

## Série TOP 10 CLIPØ — GTA 6 (piloto, 2026-11-19)
- **Pedido:** ranking vertical de 60–90 s, com narrador por IA, edição completa e só material autorizado.
- **Entrega:** `03_Para_Editar/top10-gta6-piloto-2026-11-19/top10-clipo-gta6-piloto-v2.mp4`
  - 116 s, 1080×1920, 60 fps, −14 LUFS;
  - relatório em `RELATORIO_PILOTO.md`;
  - nada publicado.
- **"Piloto reduzido"** no sentido de evidência: só o #1 (Pé Grande) tem métrica real. Os outros 9 são autorizados e
  avaliados (4 ainda em revisão), com ordem editorial. O vídeo não usa a palavra "virais".
- **Clipes externos virais de GTA 6:** só compilações de terceiros ou lives em inglês, sem autorização. Ficaram registrados
  como pendentes em `pesquisa/`. TikTok e Instagram não foram consultados (exigem login).
- **TTS autorizado pelo usuário:**
  - Kokoro-82M (Apache 2.0), voz pm_alex;
  - `kokoro-onnx`, `onnxruntime`, `phonemizer` e `espeakng-loader` no `.venv`;
  - modelo de 326 MB em `.clipo/modelos/kokoro/`.
- **Renderizador próprio** (`montar.py`: Pillow + OpenCV + FFmpeg). Trilha e efeitos sintetizados (`sons.py`), sem licença
  de terceiros. Remotion avaliado e descartado (Node, npm e Chrome headless).
- **Pendências:**
  - duração acima da meta (decidir entre Top 7 e cortes mais curtos);
  - voz pouco "engraçada";
  - métricas dos cortes postados para um ranking real;
  - avaliação dos 4 cortes em revisão.

## TOP 10 da compilação "Pé Grande" + editor Remotion (2026-11-19)
- **Fonte pedida:** `1CU9Q4qchRg`, do canal "Pai Também Joga".
  - É uma compilação de terceiros, com cerca de 15 criadores e a marca do compilador gravada.
  - Só o Davy Jones é autorizado.
  - **Top 10 planejado** (`RELATORIO_TOP10.md`), mas **não renderizado**: aguarda autorização.
  - O vídeo foi baixado só para análise (`01_Lives/paitambemjoga-…/SOMENTE_ANALISE_NAO_REUTILIZAR.txt`), e o
    preparador bloqueia essa fonte.
- **Fonte equivalente autorizada:** Pé Grande do Davy (x50ONQrBPRM, 8:50:32) e aliens (czLjal_UA9Q, ~1:58:00),
  achados pelos comentários com tempo.
  - Viraram o **Especial** de teste do editor: `03_Para_Editar/top10-pe-grande-gta6-2026-11-19/render/especial-davy-gta6-v2.mp4`.
- **Remotion:**
  - plugin oficial `remotion@remotion` instalado (só skills em Markdown; carrega na próxima sessão do Claude Code);
  - Node 26 via Homebrew;
  - projeto em `app/editor-remotion/` (Remotion 4.0.545 + @remotion/media, transitions, fonts);
  - **Chrome for Testing obrigatório no macOS 26** (o headless-shell padrão fecha).
- **Voz:** Kokoro rejeitado pelo usuário.
  - O Especial usa edge-tts Antonio **provisório** (endpoint não oficial, não publicar).
  - ElevenLabs integrado sem chave (Keychain `clipo-elevenlabs`).
  - Chatterbox local (~4,5 GB) aguarda autorização.
- **Fonte Anton (OFL)** adicionada em `05_Identidade/fontes/`.

## Qualidade: marca d'água, narrador e 3 conceitos (2026-11-20)
- Marca d'água: causa = falha de pintura de imagem no Chrome do render com concorrência (logo sumia ~40% dos quadros
  em ciclos) + logo desenhado por cena. Correção: camada global + overlay FFmpeg (`finalizar.py`) + verificação
  quadro a quadro (`app/clipo/marca_check.py`, `test_marca_check.py`). Prévias: 0 falhas.
- Narrador: Chatterbox PT-BR (MIT) e Qwen3-TTS 1.7B VoiceDesign 8 bits (MLX) em ambientes isolados. 3 amostras com
  o mesmo texto + medições (`03_Para_Editar/vozes-narrador-2026-11-20/RELATORIO_VOZES.md`). Pendente: escolha do usuário.
- Seleção: 29 candidatos com ID único (`03_Para_Editar/tres-conceitos-gta6-2026-11-20/CANDIDATOS.md`), 12 da
  compilação 1CU9Q4qchRg pendentes de autorização. Checador de duplicados por intervalo + hash perceptual multi-escala.
- 3 conceitos distintos (A humor sem narrador, B curiosidades com cartela "detalhe", C melhores com teaser+contagem),
  prévias em `previas/`. Completos só após aprovação de voz e edição.

## Correção definitiva: marca d'água, controle de qualidade e voz (2026-11-20, tarde)
Requisitos permanentes (R-QC), valem para TODO formato futuro:
- **Marca d'água em etapa única (FFmpeg)** — `app/clipo/entrega.py`. O Remotion nunca desenha a marca em render.
  Render limpo só em `.clipo/cache/render-limpo/`; pré-checagem bloqueia render limpo que já tenha marca (duplicaria).
- **QC obrigatório antes de qualquer MP4 final** — `app/clipo/qualidade.py` / `clipo qc`: formato 1080×1920 60 fps
  yuv420p; duração (vídeo × áudio × roteiro); marca em TODOS os quadros (piscada de 1 quadro reprova) + busca de
  marca duplicada; telas pretas; áudio (−14 LUFS ±1,5, pico real ≤ −1 dBTP, 0 saturação); voz (nível vs clipes ±6 LU,
  pronúncia via Whisper ≤ 15% de erro, nunca por cima de clipe); legendas (áudio do clipe alinhado à origem ≤ 50 ms);
  trechos repetidos; direitos (`memoria/criadores.json`). Reprovado → `.clipo/cache/reprovados/`, entrega bloqueada.
- Testes pequenos (10–20 s) até corrigir a causa; nada de 5 versões parecidas.
- Narração só onde agrega (curiosidades, rankings, contexto curto). Humor puro: áudio original + legendas.
- Direção vocal por frase (neutro, curioso, surpreso, irônico, divertido, suspense) — `app/clipo/direcao_voz.py`.
Pendências: escolha de voz pelo usuário; ElevenLabs v4 depende de chave/plano; mixagem das prévias B/C (narração 18 LU
acima dos clipes) e pronúncia "GTA" a corrigir antes de qualquer completo.

## Compreensão de momentos (2026-11-20) — ver `03_Para_Editar/compreensao-2026-11-20/RELATORIO.md`
- Requisito do usuário: entender ACONTECIMENTOS (antes, intenção, inesperado, reação, desfecho, contexto, gancho), não
  palavras/gritos. Layout clássico sem bordas é o padrão (entrega_classica).
- Protocolo obrigatório para qualquer mudança de seleção: rótulos com origem (humano × Claude), blocos de calibração ≠
  validação, fórmula PRÉ-REGISTRADA antes da validação, comparação com v4/histórias/palavras nos mesmos blocos.
- Resultado v2: 4/4 aprovados no top 10 (antigos 0–1/4); fórmula pré-registrada falhou; top automático ruim.
- Pendências: rótulos do usuário (3 testes + 8 dossiês); autorização de juiz semântico local (Qwen3-VL-4B 3,1 GB /
  Gemma-3-4B 3,4 GB); v3 (silêncio tenso, chat proporcional, interface) medida em material NOVO.
