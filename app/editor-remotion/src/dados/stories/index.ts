import type { DadosStory } from "../../stories/tipos";

declare const require: {
  context: (dir: string, recursive: boolean, filter: RegExp) => {
    keys: () => string[];
    (key: string): DadosStory;
  };
};

const roteiros = require.context("./", false, /\.json$/);
export const STORIES = roteiros.keys().sort().map((key) => roteiros(key));
