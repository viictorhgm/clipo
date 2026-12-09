import React from "react";
import { Composition } from "remotion";
import { TODOS } from "./dados";
import { Dados } from "./tema";
import { Top10 } from "./Top10";
import { STORIES } from "./dados/stories";
import { Story } from "./stories/Story";
import { DadosStory } from "./stories/tipos";

// Uma composição por roteiro preparado (src/dados/*.json, gerados por preparar.py).
export const RemotionRoot: React.FC = () => {
  return (
    <>
      {(TODOS as unknown as Dados[]).map((d) => (
        <Composition key={d.id} id={d.id} component={Top10} durationInFrames={d.duracao} fps={d.fps}
          width={d.largura} height={d.altura} defaultProps={{ dados: d }} />
      ))}
      {/* CLIPØ Stories (modo separado; não altera as composições acima) */}
      {(STORIES as unknown as DadosStory[]).map((d) => (
        <Composition key={d.id} id={d.id} component={Story} durationInFrames={d.duracao} fps={d.fps}
          width={d.largura} height={d.altura} defaultProps={{ dados: d }} />
      ))}
    </>
  );
};
