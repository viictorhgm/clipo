import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";

// Marca d'água CLIPØ — camada GLOBAL e PERSISTENTE.
// Montada uma única vez na raiz da composição (fora das <Sequence>), acima de cenas e transições:
// não remonta na troca de cena, não tem animação, fade nem opacidade variável e fica sempre no mesmo lugar
// (na costura webcam/gameplay, onde não cobre rosto nem HUD). Usa uma cópia redimensionada do PNG oficial
// (05_Identidade/marca-dagua.png não é alterado); a transparência original é preservada, sem fundo.
// A posição é conferida em todo render por app/clipo/marca_check.py (ver MARCA abaixo).
export const MARCA = { x: 415, y: 753, largura: 250 } as const;

export const MarcaDagua: React.FC = () => (
  <AbsoluteFill style={{ pointerEvents: "none", zIndex: 100 }}>
    <Img src={staticFile("identidade/clipo-marca-500.png")}
      style={{ position: "absolute", left: MARCA.x, top: MARCA.y, width: MARCA.largura, opacity: 1 }} />
  </AbsoluteFill>
);
