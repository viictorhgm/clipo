---
name: clipo-identidade
description: Identidade visual e sonora APROVADA do CLIPØ (layout 9:16 webcam/gameplay, legendas branco + roxo-rosa #C65BFF, marca d'água, fontes, zonas seguras, áudio). Use SEMPRE antes de editar, renderizar ou revisar qualquer vídeo do CLIPØ (cortes ou Stories). Vence skills genéricas de motion graphics em caso de conflito.
---

# Identidade CLIPØ (aprovada pelo usuário — não mudar sem pedido explícito)

## Layout 9:16 (1080×1920)
- **Clássico (aprovado):** webcam em cima **1080×720** (preenche a faixa, rosto inteiro), gameplay embaixo
  **1080×1200** (recorte central que evita a webcam). Referência de código: `app/clipo/render.py` (TOP_H = 720).
- **Proibido:** borda, linha, moldura, degradê ou "painel" em volta da webcam ou do jogo (o Remotion antigo foi
  abandonado por isso). Nada de grão/vinheta/"mesh" sobre a gameplay — as regras da skill
  `remotion-motion-graphics` valem só para elementos gráficos sobrepostos (títulos, rótulos, placares).
- Sem imagem no jogo (tela preta): webcam na FAIXA DE CIMA e o resto da tela com ela mesma desfocada
  (`CamGrande` em `src/stories/Story.tsx`). NUNCA webcam no meio da tela (a marca, fixa na divisão, cai no rosto —
  erro real de 2026-12-09; o QC `marca_rosto` bloqueia).
- Ação pura de 1–2 s pode ocupar a tela inteira (`jogoCheio`) como quebra de padrão.
- Recorte do jogo NUNCA pode incluir: webcam/chat do streamer, legendas coladas por terceiros, faixas pretas de
  cinema. Medir por trecho (fontes de compilação mudam o enquadramento).

## Legendas
- Branco, contorno preto grosso, **palavra falada em roxo-rosa `#C65BFF`**, blocos de **até 3 palavras/18 letras**,
  quebra em pontuação e pausas >0,45 s, centro em **y ≈ 1400** (fora dos 20% inferiores dos apps).
- Fonte: Poppins Bold (Remotion) / Avenir Next Bold (render clássico ASS). Títulos: Anton.
- Fala de personagem do JOGO: itálico menor com selo "JOGO", acima da legenda do streamer — nunca misturar.
- Palavrão na legenda: suavizar com asterisco (`c*ralho`); áudio original intacto.

## Marca d'água
- Arquivo oficial `05_Identidade/marca-dagua.png` (nunca alterar; SHA-256 53e547bd…6f). Só uma cópia redimensionada.
- **Uma única etapa:** FFmpeg em `app/clipo/entrega.py` (x 415, y 753, largura 250 em 1080×1920 = centralizada, logo
  abaixo da divisão), **sem fundo/caixa**, em todos os quadros. O Remotion só a mostra no Studio.

## Cores e fontes
- Destaque único por quadro: `#C65BFF`. Branco `#FFFFFF`, preto `#0B0710`. Rosa `#FF2E93` só em detalhes.
- Fontes livres em `app/editor-remotion/public/fontes/` (Anton, Poppins).

## Zonas seguras (TikTok/Reels/Shorts)
- Texto essencial fora dos ~200 px do topo, dos ~420 px de baixo e da coluna de botões (x > 940, y 900–1600).

## Áudio
- Áudio original do streamer sempre sincronizado. Entrega a **−14 LUFS**, pico ≤ −1 dBTP (ganho linear + limitador,
  iterativo — `entrega.normalizar_audio`). 60 fps quando a fonte permitir.
- Música/efeitos: só sintetizados no projeto (`app/clipo/stories/sons.py`) ou com licença comprovada.
