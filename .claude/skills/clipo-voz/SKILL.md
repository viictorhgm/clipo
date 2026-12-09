---
name: clipo-voz
description: Regras e configuração da narração por IA do CLIPØ (escolha de voz, ElevenLabs no Keychain, histórico de vozes rejeitadas, direção de leitura, mixagem e QC da voz). Use antes de gerar, trocar ou avaliar qualquer narração.
---

# Narração CLIPØ

## Regras do usuário
- Voz **masculina, brasileira, jovem adulta**, espontânea, de criador gamer ("um amigo contando algo absurdo").
  Nunca locutor, propaganda ou documentário. Fala pouco e **nunca por cima da fala do streamer**.
- Nunca clonar voz de pessoa real. Plano pago/assinatura só com autorização do usuário.
- Narração por IA fica desligada por padrão (`direcao_voz.NARRACAO_ATIVA`); o modo Stories liga com
  `CLIPO_NARRACAO=1` (pedido do usuário em 2026-12-09).

## Histórico (não repetir)
- Rejeitadas pelo usuário: Kokoro pm_alex ("robótica"), Edge Antonio ("artificial"), Chatterbox PT-BR ("insuficiente").
- Qwen3-TTS Base com referência fixa: consistente, mas "formaliza" gíria ("pro" → "para o", "tava" → "estava").
- Edge Andrew/Brian Multilingual: pronúncia perfeita na medição, mas são vozes en-US (sotaque precisa ser ouvido).
  Usar só como **provisória** para montagem.
- Prioridade do usuário: **ElevenLabs** (chave no Keychain: `security add-generic-password -a clipo -s clipo-elevenlabs -w`;
  o código lê com `voz_elevenlabs.chave()` e nunca exibe).

## Configuração ativa
**Voz principal APROVADA pelo usuário (2026-12-09): ElevenLabs "Jonas — Dinâmico, animado, amigável",
voice_id `wTABSOIKENuRDeLiHYDF`, modelo preferido `eleven_v4`** (reserva `eleven_v3`). Só créditos disponíveis; nunca
contratar plano.

`05_Identidade/voz-stories.json` → `{"nome", "motor", "voice_id", "modelo", "ajustes", "motivo", "data"}`.
Escolher comparando ≥5 vozes com o MESMO roteiro (`03_Para_Editar/vozes-stories-2026-12-09/roteiro.txt`) e medir com
`medir.py` (re-transcrição Whisper = pronúncia, desvio de F0 = entonação, pausas, ritmo). Medição não substitui ouvir:
a decisão final é do usuário.

## Direção de texto
- Frases curtas, pontuação dirigindo pausas ("…"), números por extenso quando o motor erra ("GTA seis").
- Cada fala cabe na ponte (preparar.py bloqueia se não couber). Encurtar o texto, não acelerar a voz.

## Mixagem
- Na ponte, áudio do jogo baixa para ~25% durante a narração; trilha a ~0,10 sob a voz. QC (`clipo.qualidade`):
  voz entre −24 e −10 LUFS, até 6 LU do nível dos clipes, erro de pronúncia ≤ 15%, nunca sobre cena de clipe.
