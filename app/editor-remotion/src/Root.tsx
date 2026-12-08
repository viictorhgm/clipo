import React from "react";
import { Composition } from "remotion";
import { TODOS } from "./dados";
import { Dados } from "./tema";
import { Top10 } from "./Top10";

// Uma composição por roteiro preparado (src/dados/*.json, gerados por preparar.py).
export const RemotionRoot: React.FC = () => {
  return (
    <>
      {(TODOS as unknown as Dados[]).map((d) => (
        <Composition key={d.id} id={d.id} component={Top10} durationInFrames={d.duracao} fps={d.fps}
          width={d.largura} height={d.altura} defaultProps={{ dados: d }} />
      ))}
    </>
  );
};
