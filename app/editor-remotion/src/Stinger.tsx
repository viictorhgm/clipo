import React from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { COR } from "./tema";

// Transição própria do CLIPØ: três faixas diagonais (laranja, rosa, roxo) varrem a tela e cobrem a emenda
// no quadro do meio — sincronizada com o "whoosh" que o preparador coloca 0,25 s antes do corte.
export const Stinger: React.FC = () => {
  const f = useCurrentFrame();
  const { durationInFrames: d } = useVideoConfig();
  const x = (atraso: number) =>
    interpolate(f, [atraso, d - 4 + atraso], [-2600, 2600], {
      extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.65, 0, 0.35, 1) });
  const faixa = (cor: string, atraso: number, largura: number) => (
    <div style={{ position: "absolute", top: -600, left: 0, width: largura, height: 3200, background: cor,
      rotate: "16deg", translate: `${x(atraso) + 540 - largura / 2}px 0px`,
      boxShadow: `0 0 60px ${cor}` }} />
  );
  return (
    <AbsoluteFill style={{ overflow: "hidden", pointerEvents: "none" }}>
      {faixa(COR.laranja, 0, 700)}
      {faixa(COR.rosa, 1, 1900)}
      {faixa(COR.roxo, 3, 700)}
      {faixa(COR.preto, 4, 140)}
    </AbsoluteFill>
  );
};

// Humor (conceito A): corte rápido com flash branco curto e leve borrão — não "esfria" a piada.
export const Flash: React.FC = () => {
  const f = useCurrentFrame();
  const { durationInFrames: d } = useVideoConfig();
  const op = interpolate(f, [0, d / 2, d], [0, 0.85, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return <AbsoluteFill style={{ backgroundColor: COR.branco, opacity: op, pointerEvents: "none" }} />;
};

// Curiosidades (conceito B): painel roxo sobe e sai pelo topo cobrindo a emenda.
export const Deslize: React.FC = () => {
  const f = useCurrentFrame();
  const { durationInFrames: d } = useVideoConfig();
  const y = interpolate(f, [0, d], [1920, -1920], { extrapolateLeft: "clamp", extrapolateRight: "clamp",
    easing: Easing.bezier(0.7, 0, 0.3, 1) });
  return (
    <AbsoluteFill style={{ overflow: "hidden", pointerEvents: "none" }}>
      <div style={{ position: "absolute", left: 0, top: 0, width: 1080, height: 1920, translate: `0px ${y}px`,
        background: `linear-gradient(180deg, ${COR.rosa} 0px, ${COR.roxo} 60px, ${COR.roxo} 1860px, ${COR.laranja} 1920px)` }} />
    </AbsoluteFill>
  );
};
