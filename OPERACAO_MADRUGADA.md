# OPERAÇÃO MADRUGADA — CLIPØ (início 2026-11-19)

Regras: nada é apagado, publicado ou conectado; v4 continua sendo o motor principal; vídeos finalizados
intocados; experimentos em pastas de laboratório; dependências pesadas/modelos só com autorização.

## Estado
- Fase atual: concluída — aguardando revisão do usuário
- Fases concluídas: 1, 2, 3, 4, 5, 6, 7, 8

## Checkpoints

### Fase 1 — Auditoria (concluída)
Dados: `03_Para_Editar/laboratorio-madrugada/auditoria_kosky.json`.

| Corte | Avaliação | Sobra no clipe antes/depois | Removido por cortes | v4 sugeriu? |
|---|---|---|---|---|
| bug "primeiro BR" | EXCELENTE | 2,3 s / 125 s | 0 | não (escolheu conversa posterior) |
| foto do pé | EXCELENTE | 1,6 s / 1,0 s | 0 | não (nenhum corte) |
| JBL | abaixo | 4,9 s / 1,4 s | 39,5 s | não |
| paraquedas | abaixo | 0 s / 0,7 s | 3 s | parcial (17–40 s: cortaria a queda) |
| chimpanzé | abaixo | 0 s / 3,1 s | 6 s | não |

Diagnóstico:
1. **Os 5 cortes foram escolha editorial manual**, não do motor. v4 não achou 4 dos 5; o único que achou, achou errado.
2. **Os 3 fracos usaram o clipe da Kick praticamente inteiro**: o problema é o recorte de ORIGEM (o espectador
   começou o clipe em cima da ação). O contexto existe, mas fora do arquivo. Margens dentro do clipe não resolvem.
3. Os 2 excelentes tinham setup e desfecho completos DENTRO do clipe.
4. JBL: 39,5 s removidos por cortes meus (inclusive o trajeto até o mar) + fim a 1,4 s do fim do clipe.
5. **Prova de conceito de recuperação de contexto**: clipe vizinho `clip_01M7RGCVM5N50K4ZMA46MD1V5S` (85 s) alinha
   com o chimpanzé por forma de onda (correlação 0,977) → +34 s de contexto ANTERIOR. A hora de criação da Kick
   NÃO indica o fim do clipe com precisão (previsão 71 s, real 34 s): serve para achar candidatos; o áudio confirma.
6. Kosky tem 841 clipes de GTA VI na Kick (todos 18/11). JBL e paraquedas: nenhum vizinho por hora de criação ±5 min.

### Fase 2 — Timing (concluída)
Novo: `app/clipo/margens.py` (CORTE_SEGURO: nunca no meio de frase; início −2 a −5 s incluindo frase anterior
não operacional; fim +3 a +7 s incluindo reação; espera risada/som sem fala terminar, até +5 s além; avisa
quando o corte encosta no limite do arquivo) e `app/clipo/costura.py` (vizinhos por hora de criação + alinhamento
por áudio: envelope + forma de onda; costura contínua sem tocar nos originais). Testes: `test_timing_costura.py` (8).
Suíte: 78 passed.

Avaliação contra 12 cortes aprovados (`laboratorio-madrugada/avaliar_timing.py`, resultados em `timing_resultados.json`):

| Método | Perdido (mediana) | Cobertura média | Sobra (mediana) | Sem perda (≤2 s) |
|---|---|---|---|---|
| v4 | 44,4 s | 0,59 | 0 s | 2/8 |
| v4 + CORTE_SEGURO | 34,2 s | 0,65 | 4 s | 3/8 |
| v5 | 47,7 s | 0,51 | 5,2 s | 0/8 |
| v5 + CORTE_SEGURO | 43,6 s | 0,57 | 9,2 s | 1/8 |

Leitura honesta: CORTE_SEGURO melhora sempre (−10 s de perda por ~4 s de sobra; nunca piora — só acrescenta).
Mas as perdas grandes (40–80 s) vêm da SELEÇÃO (máquina pega um pedaço de 23–66 s de uma história de 60–116 s);
4 dos 12 aprovados nem são tocados por candidato da máquina (bicho, clube, bug, foto-pé). v5 segue pior que v4 em timing.
Recomendação: ativar CORTE_SEGURO por padrão em cima do v4 (ganho seguro); o resto é problema de seleção (Fase 3).

### Fase 3 — Inteligência de viralização (concluída; EXPERIMENTAL, não ativada no motor principal)
Novo: `app/clipo/viral.py` — nota editorial explicável (0–100) que separa energia × humor × interesse ×
compartilhável. Dimensões a priori: humor (léxico v5), ironia/autodepreciação, PLANO → CONSEQUÊNCIA → REAÇÃO
(estrutura dos 2 excelentes), acontecimento do jogo, risada, clareza; penalidades: papo com chat, fala de
personagem dominando, gritaria sem conteúdo. Cada nota vem com motivos. Teste: `test_v5.py` (+1).

Avaliação de seleção (`laboratorio-madrugada/avaliar_selecao.py` + `avaliar_selecao_cego.py`):
- Kosky, 31 momentos rotulados (2 excelentes, 3 bons-com-timing-ruim, 26 descartados por qualidade; descartes por
  conteúdo/medianos fora da conta), agrupados por momento (o bug tem 7 clipes repetidos):

| Método | AUC excelentes×descartados | AUC positivos×descartados | top5 |
|---|---|---|---|
| A v4 | 0,75 | 0,80 | 5/5 |
| B v5 | 0,96 | 0,82 | 3/5 |
| C contextual | 0,98 | 0,97 | 4/5 |

- **Vazamento detectado e corrigido**: a 1ª lista de ironia tinha expressões tiradas dos próprios positivos
  ("cavei minha vaguinha", "primeiro BR", "esquisito", "preso por isso"). Com elas, AUC = 1,00 (inválido).
  Trocada por marcadores genéricos (+ removido "imagina" da intenção): AUC 0,98/0,97 — o ganho vem da ESTRUTURA.
  Risco residual: rótulos são editoriais (meus, com aprovação do usuário só em 5 casos) e o conjunto é pequeno.
- Tony (ranking do momento aprovado dentro de cada bloco de 30 min, n=8): v4 rank médio 4,5 (4 no top-3) ×
  C 5,2 (3 no top-3) → **C é pior que o v4 dentro de lives longas**.
- Conclusão: C serve para ranquear CLIPES PRONTOS (caçador de virais); v4 continua para lives.

Modelo local (multimodal): MLX instalado; mlx-lm/mlx-vlm/transformers NÃO. RAM 16 GB, livre ~4,6 GB com o
sistema em uso. Viável: modelo de texto 3–4B em 4 bits (~2–2,5 GB) via mlx-lm, rodando SOZINHO (nunca junto do
Whisper). VLM 3B 4 bits (~3 GB) é possível mas apertado. **PENDENTE de autorização** (pacote mlx-lm + download
de ~2 GB). Plano: "juiz" que lê a transcrição do candidato (+ 3–4 quadros, se VLM) com uma rubrica e dá nota;
comparar com C nos mesmos 31 momentos antes de qualquer uso.

### Fase 6 — Webcam e microedições (concluída)
**Webcam** — novo `app/clipo/camlayout.py`: rosto PERSISTENTE (agrupado por posição em 10 amostras; rosto do jogo
se mexe, minimapa não tem rosto) + moldura por bordas fixas (percentil 20, só nas amostras com o rosto) escolhida
como RETÂNGULO 16:9 com lados inteiros fortes + salto de variação temporal (jogo muda fora, quarto não muda dentro).
Âncora: se a detecção parecer (IoU ≥ 0,5) com um plano já conferido do criador, usa o plano exato. Sem confiança
→ status "revisar" (nunca chuta). `previa()` desenha a caixa para conferência antes do render.
Avaliação (`avaliar_webcam.py`, 6 casos conferidos visualmente, IoU com a caixa real):

| Caso | Antigo (só bordas) | Novo sem criador | Novo com criador |
|---|---|---|---|
| Kosky bug (topo-esq) | — | 0,99 | 0,97 |
| **Kosky chimpanzé (minimapa embaixo)** | **minimapa (0,00)** | **0,99** | 0,97 |
| Kosky JBL (meio-esq) | — | 1,00 | 0,97 |
| Kosky paraquedas (cena escura) | — | 0,56 | 0,97 |
| Kosky foto do pé | — | 1,00 | 0,97 |
| Tony bloco 2 (direita) | — | 0,98 | 0,93 |
~1,7 s por clipe (3,3 s no arquivo de 30 min). Iterações: 1ª versão 2/6 certos (borda mais forte por lado pegava
linhas do quarto); retângulo + percentil → 5/6 ≥0,70; + variação temporal → 5/6 ≥0,98.

**Microedições** — `humor.microedicoes(..., modo="seguro")` agora é o padrão: só corta silêncio morto ≥ 8 s (respiro
0,8 s), NUNCA a pausa de expectativa depois de intenção/pergunta (“pausa_preservada”); abaixo disso vira
“sugestao_corte” (não aplicada). Modo "agressivo" (antigo) continua disponível. Teste de regressão do paraquedas
em `test_v5.py`. Volume do trecho foi investigado como critério e DESCARTADO (não separa: queda do paraquedas
−17 dB vs silêncio real do Tony −10 dB). Casos reais: paraquedas (queda preservada), chimpanzé (fala do
funcionário vira sugestão), Tony cobra/bicho/velho (silêncios longos ainda cortados: 8–15 s).
Suíte: 80 passed.

### Fase 5 — Memória editorial (concluída)
Novo `app/clipo/memoria.py` + `memoria/memoria_editorial.json`. Chave = SHA-256 do MP4; cada vídeo liga criador,
fontes (URL + intervalos/segmentos), decisão de seleção ("editorial manual" em todos até hoje), avaliação
(excelente/bom/mediano/ruim), problemas (timing/contexto/visual/edição/conteúdo/áudio), notas e histórico.
Métricas por plataforma (YouTube Shorts/Reels/TikTok: views, retenção, compartilhamentos, curtidas, comentários,
data) começam VAZIAS e só aceitam números informados — nada é estimado. Teste: `test_memoria.py`.
Carregado com o feedback real: 15 vídeos — Kosky bug e foto = excelente; JBL/paraquedas/chimpanzé = mediano
(timing+contexto; JBL também edição); 9 do Tony = bom ("aprovados; os 2 do Kosky foram superiores"); clube = sem avaliação.

### Fase 7 — Armazenamento, só diagnóstico (concluída)
Novo `app/clipo/armazenamento.py` — NÃO existe função de exclusão (teste garante). Classifica: protegido (lives e
clipes originais, finalizados, identidade, código, docs, memória, análises, caches de transcrição) · regenerável
(WAV, varreduras .npz, prévias de avaliação) · intermediário (partes de render, .ass, layout, concat, partes de
download, cópias de trabalho) · laboratório (demos, descartados, ambiente nightly) · duplicado (tamanho + SHA-256;
mantém sempre a cópia protegida). Alertas < 20 GB / < 10 GB. Histórico em `memoria/armazenamento_historico.json`.
Testes: `test_armazenamento.py` (2). Suíte: 83 passed.
Diagnóstico real (`laboratorio-madrugada/armazenamento_diagnostico.json`): 172,8 GB livres (ok) · 01_Lives 25,5 GB
(protegido) · **≈6,4 GB recuperáveis sem tocar em protegidos** (regeneráveis 1,9 · intermediários 1,9 ·
laboratório 1,0 · cópias duplicadas de trabalho dos finais) · 20 grupos de duplicados (cópias de trabalho em
03_Para_Editar idênticas aos finais). Fora da estimativa, exigem aprovação explícita por serem originais: os
downloads COMPLETOS acidentais do incidente zsh (Bistecone 884 MB + Paulinho 796 MB) e os 15 blocos da live do Tony (~20 GB).

### Fase 4 — Radar multicriador (concluída; crescimento aguardando janela ≥10 min)
Novo `app/clipo/radar.py` + `memoria/criadores.json` + `memoria/radar_fotos.jsonl`. Só metadados (yt-dlp oficial).
Canais identificados (autorização declarada pelo usuário; "principal" = usado, "a confirmar"/"terceiro" = não usado):
- Kosky: kick.com/kosky (841 clipes de GTA VI listados).
- Tonyboy: @tonyboyoficial (streams/shorts) — nada de GTA VI recente (Warzone/Fortnite).
- **GameplayRJ = Davy Jones**: canal "Gameplayrj" (UCJAbkIY17zAmCTNQHH0bQoQ) — 26 vídeos + 22 lives de GTA VI.
  "Cortes do Davy Jones [OFICIAL]" e "Davy Jones GTA 6": a confirmar se são dele.
- Paulinho o LOKO: canal principal (UCdlJx-w37viXFNq__qZ7ARQ) — 2 lives "GTA 6 O ÍNICIO!". "Paulinho LOKO Lives"
  a confirmar; "CLIPES DE LIVES" = terceiro.
- **BlackoutZ** (grafia confirmada): canal "BlackoutZ" (UCltmTYqOHriItyMXg8f0anQ) — sem GTA VI recente; o
  secundário "Mais Blackoutz" tem "GTA VI - THE INSANE BEGINNING #1" (a confirmar se é dele).
Funções: fontes só de criadores autorizados e canais principais; fotografias com hora; crescimento REAL só com
2+ fotografias ≥10 min (senão mostra total e média desde a publicação, rotulados); repostagem por título parecido
em canal de terceiros; agrupamento de momentos repetidos por transcrição. Testes: `test_radar.py` (3).
Validação do agrupamento nos 60 clipes analisados do Kosky (Jaccard 0,25, padrão): bug 7/7 · JBL 3/3 · clube 6/9 ·
Mandy 4/7 · **0 intrusos**. Sobreposição relativa testada e rejeitada (juntava mais, mas com até 26 intrusos).
Bug corrigido pelo teste: data de publicação 0 era tratada como "sem data".

### Fase 8 — Laboratório (demos)
`03_Para_Editar/laboratorio-madrugada/` (originais intocados; decisões em `demos_madrugada.json`):
- `demo1-kosky-chimpanze-com-contexto.mp4` (79 s): fonte COSTURADA (clipe vizinho alinhado por áudio, +34 s) →
  começa no grito do funcionário (“Solta! O chimpanzé!”), que o corte do lote perdia. Achado honesto: dos 34 s
  recuperados, só ~4 s eram contexto da cena; o resto era o mapa do brechó (descartado).
- `demo2-kosky-jbl-integral-corte-seguro.mp4` (140 s): o clipe inteiro com CORTE_SEGURO, sem os 39,5 s de cortes
  internos que eu tinha feito (o v5 seguro não propôs nenhum corte).
- Ambas: webcam pela detecção nova (ancorada no plano conhecido do Kosky), −14,7/−14,0 LUFS. As duas acusaram
  "FIM NO LIMITE DA FONTE"; para o chimpanzé existe vizinho cobrindo +57 s depois (não baixado — pendência).
Recursos medidos: análise v4 do arquivo costurado (106 s) = 27 s, pico 1,17 GB; v5/C/margens < 0,1 s por corte;
detecção de webcam ~1,7 s por clipe (3,3 s no arquivo de 30 min); alinhamento por áudio 0,3 s; costura (reencode
CRF 14) 62 s; render de uma demo 1,5–2,5 min. Nada rodou em paralelo com transcrição.

---

## RESUMO PARA A REVISÃO (manhã de 2026-11-20)

### 1. O que melhorou de verdade (com evidência)
| Área | Antes | Depois | Evidência |
|---|---|---|---|
| Webcam | minimapa virou "webcam" no chimpanzé | 6/6 certos com plano do criador (IoU 0,93–0,97); 5/6 sem pista | `avaliar_webcam.py` |
| Microedições | v5 cortava a QUEDA do paraquedas | modo seguro preserva pausa de expectativa; corte só ≥ 8 s | teste de regressão + casos reais |
| Timing | v4: perda mediana 44,4 s; 2/8 sem perda | v4+CORTE_SEGURO: 34,2 s; 3/8 sem perda (+4 s de sobra) | `avaliar_timing.py` |
| Contexto fora do clipe | impossível | costura por áudio (correlação 0,98) | demo1 (chimpanzé) |
| Escolher clipe bom | v4 AUC 0,80 | nota contextual AUC 0,97 (sem vazamento) | `avaliar_selecao*.py` |

### 2. O que NÃO funcionou / limites honestos
- Nota contextual é PIOR que o v4 dentro de lives longas (rank médio 5,2 × 4,5) → não substitui o v4.
- CORTE_SEGURO não resolve perdas grandes (40–80 s): o problema é a máquina escolher um pedaço da história.
- 4 dos 12 cortes aprovados (bicho, clube, bug, foto) não são tocados por nenhum candidato da máquina.
- Todos os cortes de referência foram escolhas EDITORIAIS minhas; o motor ainda não chega sozinho a esse nível.
- Humor puramente visual continua invisível (sem modelo de visão).
- Contexto recuperado pode ser irrelevante (no chimpanzé, 30 dos 34 s eram o mapa do brechó).
- Detecção de webcam sem pista do criador falha em cena escura (paraquedas 0,56).
- Rótulos de avaliação são poucos (5 avaliados pelo usuário) e editoriais → números indicam tendência, não prova.
- Crescimento de views: mecanismo pronto e testado, mas a janela desta noite foi curta demais para medir algo real.

### 3. Testes
86 passando (eram 70): +8 timing/costura, +3 radar, +2 armazenamento, +1 memória, +2 v5 (nota contextual e
regressão do paraquedas). Bugs achados por testes e corrigidos: risada em andamento cortada pela margem;
data de publicação 0 tratada como ausente; duplicado mantinha a cópia não protegida.

### 4. Prontos para ativação (decisão sua)
1. CORTE_SEGURO por padrão em cima do v4 (ganho sem perda).
2. `camlayout.detectar(..., criador=…)` antes de todo render + prévia visual (substitui medição manual).
3. Caçador de clipes: costura automática de vizinhos + nota contextual para ranquear clipes prontos.
4. `clipo armazenamento` (já usável, só diagnóstico) e `clipo radar` (já usável).

### 5. Precisa de mais desenvolvimento / autorização
- Modelo local de linguagem (mlx-lm + ~2 GB) para entender humor de verdade — PENDENTE de autorização.
- Seleção do acontecimento inteiro (arco narrativo) para não perder 40–80 s de história.
- Confirmar canais secundários (Cortes do Davy Jones, Paulinho LOKO Lives, Mais Blackoutz).
- Baixar o vizinho do chimpanzé que cobre o desfecho (+57 s) e testar a costura dos dois lados.
- Limpeza real de ~7 GB (intermediários/laboratório/caches) — só com sua aprovação, item a item.

### Radar — resultado final da noite
4 fotografias em 10 min (378 itens). 38 itens mudaram de views na janela (ex.: clipe do clube 785 → 799), mas a
janela ficou abaixo do mínimo de 10 min → **0 crescimentos medidos** (correto: não inventa). Para medir de
verdade: `clipo radar fotografar` agora e de novo algumas horas depois, depois `clipo radar tendencia`.
