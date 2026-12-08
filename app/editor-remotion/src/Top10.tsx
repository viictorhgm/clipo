import React from "react";
import { Audio } from "@remotion/media";
import { AbsoluteFill, Sequence, getRemotionEnvironment, staticFile } from "remotion";
import { CenaAbertura, CenaDetalhe, CenaFim, CenaNumero } from "./Cartelas";
import { CenaTeaser } from "./Teaser";
import { CenaClipe } from "./CenaClipe";
import { Deslize, Flash, Stinger } from "./Stinger";
import { MarcaDagua } from "./MarcaDagua";
import { COR, Cena, Dados } from "./tema";

const nomeCena = (c: Cena) =>
  c.tipo === "numero" ? `Número ${c.pos}` : c.tipo === "clipe" ? `Clipe ${c.pos ?? ""} (${c.clipe.id})` :
  c.tipo === "detalhe" ? `Detalhe ${c.n}` : c.tipo;

// marcaPosProducao=true (no render final): a marca é aplicada pelo FFmpeg depois (finalizar.py), quadro a quadro,
// porque o Chrome do render às vezes deixa de pintar imagens em quadros isolados (medido: 8/2580 quadros).
export const Top10: React.FC<{ dados: Dados; marcaPosProducao?: boolean }> = ({ dados, marcaPosProducao }) => {
  const S = dados.stinger;
  const Transicao = dados.transicao === "flash" ? Flash : dados.transicao === "deslize" ? Deslize : Stinger;
  return (
    <AbsoluteFill style={{ backgroundColor: COR.preto }}>
      {dados.cenas.map((c, i) => (
        <Sequence key={i} name={nomeCena(c)} from={c.inicio} durationInFrames={c.duracao} premountFor={90}>
          {c.tipo === "gancho" && <CenaClipe c={c.clipe} textoGancho={c.texto} />}
          {c.tipo === "clipe" && <CenaClipe c={c.clipe} pos={c.pos} selo={c.selo} textoGancho={c.titulo}
            inicioClipe={c.inicioClipe} semFlash={c.semFlash} />}
          {c.tipo === "detalhe" && (
            <CenaDetalhe n={c.n} total={c.total} rotulo={c.rotulo} criador={c.criador} fala={c.fala}
              vozIni={c.voz.inicio - c.inicio} vozDur={c.voz.dur} />
          )}
          {c.tipo === "teaser" && <CenaTeaser flashes={c.flashes} texto={c.texto} />}
          {c.tipo === "abertura" && <CenaAbertura titulo={c.titulo} />}
          {c.tipo === "numero" && (
            <CenaNumero pos={c.pos} rotulo={c.rotulo} criador={c.criador} fala={c.fala}
              vozIni={c.voz.inicio - c.inicio} vozDur={c.voz.dur} />
          )}
          {c.tipo === "fim" && <CenaFim linhas={c.linhas} />}
        </Sequence>
      ))}
      {dados.cenas.slice(1).map((c, i) => (
        <Sequence key={`st${i}`} name="Transição" from={c.inicio - S / 2} durationInFrames={S}>
          <Transicao />
        </Sequence>
      ))}
      {/* marca d'água: o Remotion NUNCA a desenha em render (etapa única = FFmpeg em clipo/entrega.py).
          No Studio aparece só como guia de posição. marcaPosProducao fica aceito por compatibilidade. */}
      {getRemotionEnvironment().isStudio && !marcaPosProducao && <MarcaDagua />}
      <Audio name="Trilha + efeitos" src={staticFile(dados.trilha)} />
      {dados.falas.map((fl, i) => (
        <Sequence key={`v${i}`} name={`Narração ${i + 1}`} from={fl.inicio} durationInFrames={fl.dur + 30}>
          <Audio src={staticFile(fl.src)} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};
