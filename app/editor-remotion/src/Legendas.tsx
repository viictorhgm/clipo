import React from "react";
import { Easing, interpolate, useCurrentFrame } from "remotion";
import { Bloco, CONTORNO, COR } from "./tema";

// Legenda palavra a palavra: cada palavra entra com um "pop" curto quando é falada;
// a palavra ativa fica roxa e levemente maior. Blocos curtos (≤3 palavras) = leitura rápida.
export const Legendas: React.FC<{ blocos: Bloco[]; topo?: number; desloc?: number }> = ({ blocos, topo = 1290, desloc = 0 }) => {
  const f = useCurrentFrame() + desloc;
  const b = blocos.find((x) => f >= x.ini && f < x.fim);
  if (!b) return null;
  return (
    <div style={{ position: "absolute", top: topo, left: 90, width: 900, display: "flex", flexWrap: "wrap",
      justifyContent: "center", gap: "4px 22px" }}>
      {b.palavras.map((p, i) => {
        const visivel = f >= p.s - 2;
        const ativa = f >= p.s - 2 && f < Math.max(p.e, p.s + 8);
        const pop = interpolate(f, [p.s - 2, p.s + 5], [0.72, 1], {
          extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.2, 1.6, 0.4, 1) });
        return (
          <span key={i} style={{
            fontFamily: "Poppins", fontWeight: 700, fontSize: 78, lineHeight: 1.12, letterSpacing: 0.5,
            color: ativa ? COR.roxoDestaque : COR.branco, opacity: visivel ? 1 : 0,
            scale: String(visivel ? pop * (ativa ? 1.07 : 1) : 0.72),
            textShadow: "0 8px 22px rgba(0,0,0,0.55)", ...CONTORNO(13),
          }}>{p.w}</span>
        );
      })}
    </div>
  );
};
