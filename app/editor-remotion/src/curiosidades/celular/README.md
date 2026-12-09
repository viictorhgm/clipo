# Curiosidade CLIPØ — O celular que quebrou o chão

A composição `ClipoCelular` reconstrói em animação original o bug de GTA VI confirmado pela Rockstar. O [roteiro](ROTEIRO.md) inclui fontes e opções de abertura.

## Prévia

Da raiz do CLIPØ, gere a trilha e os efeitos locais com o mesmo sintetizador do Stories e renderize a composição.

```sh
PYTHONPATH=app .venv/bin/python -m clipo.stories.sons app/editor-remotion/public/stories/curiosidade-celular 100
cd app/editor-remotion
npx remotion render src/curiosidades/celular/index.tsx ClipoCelular ../../.clipo/cache/curiosidade-celular.mp4
```

A saída acima é o render limpo. A entrega usa a marca e a normalização de áudio aplicadas pelo pipeline FFmpeg do CLIPØ. O áudio de Jonas depende de credencial e créditos disponíveis no ElevenLabs.
