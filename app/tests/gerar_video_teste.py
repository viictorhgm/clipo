"""Gera um vídeo sintético de 3 min com eventos conhecidos (gabarito) para testar o motor
sem depender de nenhum conteúdo de terceiros. Usa as vozes pt-BR do macOS (`say`) e FFmpeg.

Eventos plantados:
  ~00:50  susto: grito alto + flash branco na tela + corte de cena
  ~01:40  risada: "kkkk" / "rá rá rá" + fala de risada
  ~02:25  discussão: falas rápidas "cala a boca", "foi você", "não fui eu"
Resto: narração calma, gameplay com pouco movimento.

Uso: python tests/gerar_video_teste.py [saida.mp4]
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from clipo.config import LIVES_DIR, bin_path  # noqa: E402

DUR = 180
FALAS = [
    # (tempo, texto, voz, ganho_db, velocidade)
    (2, "Fala galera, bem vindos a mais uma live. Hoje a gente vai jogar com calma.", "Luciana", 0, 175),
    (12, "Vou só pegar o carro aqui e dar uma volta pela cidade.", "Luciana", 0, 175),
    (24, "Tá tudo tranquilo por enquanto, nada demais acontecendo.", "Luciana", 0, 175),
    (36, "Deixa eu ver o mapa, acho que a missão é pra esse lado.", "Luciana", 0, 175),
    (49, "Aaaaaah! Meu Deus! Que susto, caraca! Socorro!", "Eddy (Português (Brasil))", 14, 230),
    (55, "Não acredito, explodiu tudo do nada!", "Eddy (Português (Brasil))", 10, 220),
    (66, "Bom, vamos continuar. Preciso achar outro carro.", "Luciana", 0, 175),
    (80, "Andando aqui pela praia, o pôr do sol tá bonito.", "Luciana", 0, 175),
    (92, "Olha esse cara dançando na rua.", "Luciana", 0, 175),
    (99, "Kkkkkk rá rá rá rá rá rá rá! Tô chorando, morri de rir!", "Grandpa (Português (Brasil))", 9, 260),
    (106, "Rá rá rá rá rá rá, que engraçado!", "Grandpa (Português (Brasil))", 8, 260),
    (115, "Ok, foco agora. Vamos pra missão principal.", "Luciana", 0, 175),
    (128, "Vou estacionar aqui e esperar meu parceiro.", "Luciana", 0, 175),
    (143, "Cala a boca! Foi você que bateu o carro!", "Rocko (Português (Brasil))", 9, 240),
    (147, "Não fui eu! Para com isso, tá maluco? Culpa sua!", "Flo (Português (Brasil))", 9, 245),
    (151, "Mentira! Presta atenção, deixa eu falar!", "Rocko (Português (Brasil))", 9, 245),
    (160, "Tá bom, tá bom. Bora seguir.", "Luciana", 0, 175),
    (170, "Valeu galera, até a próxima.", "Luciana", 0, 175),
]
GABARITO = {"susto": [48, 62], "risada": [98, 112], "discussao": [142, 156]}


def main(out: Path):
    ff = bin_path("ffmpeg")
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        inputs, filters = [], []
        for i, (t, txt, voz, ganho, rate) in enumerate(FALAS):
            f = td / f"f{i}.aiff"
            subprocess.run(["say", "-v", voz, "-r", str(rate), "-o", str(f), txt], check=True)
            inputs += ["-i", str(f)]
            filters.append(f"[{i + 1}:a]aresample=48000,volume={ganho}dB,adelay={t * 1000}|{t * 1000}[a{i}]")
        mix = "".join(f"[a{i}]" for i in range(len(FALAS)))
        # "gameplay": fractal lento; susto = flash branco + troca de cor; ação rápida no susto
        video = (
            f"[0:v]hue=h='if(between(t,50,64),180,0)':s='if(between(t,50,64),2,1)',"
            f"drawbox=x=0:y=0:w=iw:h=ih:color=white@1:t=fill:enable='between(t,49.6,50.2)+between(t,51,51.3)',"
            f"drawbox=x='mod(t*900,iw)':y=ih/3:w=260:h=200:color=orange@0.9:t=fill:enable='between(t,49,62)',"
            f"drawbox=x=iw-330:y=20:w=310:h=175:color=0x222244@1:t=fill,"
            f"drawtext=text='WEBCAM':x=main_w-250:y=95:fontsize=36:fontcolor=white,format=yuv420p[v]"
        )
        filt = ";".join(filters) + f";{mix}amix=inputs={len(FALAS)}:normalize=0,"\
            f"apad=whole_dur={DUR},atrim=0:{DUR}[a];" + video
        cmd = [ff, "-hide_banner", "-loglevel", "error", "-y",
               "-f", "lavfi", "-i", f"mandelbrot=s=1280x720:r=30:end_scale=0.5:end_pts={DUR * 4}",
               *inputs, "-filter_complex", filt, "-map", "[v]", "-map", "[a]",
               "-t", str(DUR), "-c:v", "h264_videotoolbox", "-b:v", "4M",
               "-c:a", "aac", "-b:a", "160k", str(out)]
        subprocess.run(cmd, check=True)
    out.with_suffix(".gabarito.json").write_text(json.dumps(GABARITO, indent=1))
    print(f"Gerado: {out}")


if __name__ == "__main__":
    dst = Path(sys.argv[1]) if len(sys.argv) > 1 else LIVES_DIR / "teste_sintetico_clipo.mp4"
    main(dst)
