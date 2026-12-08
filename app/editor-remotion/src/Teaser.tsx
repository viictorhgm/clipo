import React from "react";
import { AbsoluteFill, Easing, interpolate, Sequence, useCurrentFrame } from "remotion";
import { CenaClipe } from "./CenaClipe";
import { COR, Clipe } from "./tema";

// Melhores momentos (conceito C): abre com "flashes" de ~0,5 s dos momentos que vêm depois (sem revelar o final),
// cortes secos no ritmo + texto-chamada. Nada de cartela parada no começo.
export const CenaTeaser: React.FC<{ flashes: { clipe: Clipe; inicioClipe: number; dur: number }[]; texto: string }> =
  ({ flashes, texto }) => {
  const f = useCurrentFrame();
  let acc = 0;
  return (
    <AbsoluteFill style={{ backgroundColor: COR.preto }}>
      {flashes.map((fl, i) => {
        const de = acc;
        acc += fl.dur;
        return (
          <Sequence key={i} from={de} durationInFrames={fl.dur} layout="none">
            <CenaClipe c={fl.clipe} inicioClipe={fl.inicioClipe} semFlash zoomExtra={1.12} />
          </Sequence>
        );
      })}
      <div style={{ position: "absolute", top: 880, width: 1080, display: "flex", justifyContent: "center" }}>
        <span style={{ fontFamily: "Anton", fontSize: 96, lineHeight: 1.05, color: COR.branco, padding: "4px 28px",
          background: COR.roxo, boxShadow: `10px 10px 0 ${COR.preto}`, rotate: "-3deg", textAlign: "center",
          scale: String(interpolate(f, [0, 9], [1.5, 1], { extrapolateRight: "clamp", easing: Easing.bezier(0.2, 1.4, 0.4, 1) })) }}>
          {texto}</span>
      </div>
    </AbsoluteFill>
  );
};
