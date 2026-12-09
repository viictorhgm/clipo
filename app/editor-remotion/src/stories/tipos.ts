// Tipos do modo CLIPØ Stories (dados gerados por app/clipo/stories/preparar.py).
export type Palavra = { w: string; s: number; e: number };
export type Bloco = { ini: number; fim: number; palavras: Palavra[] };
export type BlocoJogo = { ini: number; fim: number; texto: string };
export type Zoom = { alvo: "cam" | "jogo"; t: number; dur: number; escala: number; cx?: number; cy?: number };
export type Caixa = [number, number, number, number]; // x, y, w, h normalizados (0–1) no quadro da fonte

export type ClipeStory = {
  id: string; src: string; fonte: string; legendas: Bloco[]; legendasJogo: BlocoJogo[];
  cam: Caixa | null; jogo: Caixa | null; layout: "dividido" | "camGrande" | "jogoCheio"; zooms: Zoom[]; criador: string;
  largura_fonte: number; altura_fonte: number;
  camTrack?: number[][] | null; // [t_s, x, y, w, h] — webcam seguida pelo rosto (rastreio.py)
  velocidade?: number;            // replay em câmera lenta (<1)
  audioExterno?: string | null;   // áudio de OUTRO trecho (ex.: reação) tocando sobre o replay
  mudo?: [number, number][];      // trechos (s da cena) com o áudio original silenciado
  selo?: string | null;           // etiqueta curta no jogo (ex.: "REPLAY")
};

export type CenaStory = {
  id: string; tipo: "gancho" | "clipe" | "ponte" | "titulo" | "fim"; inicio: number; duracao: number;
  clipe?: ClipeStory; still?: string; cam?: Caixa | null; jogo?: Caixa | null;
  texto?: string[]; destaque?: string; placar?: string[]; rotulo?: string;
};

export type FalaStory = { id: string; src: string; inicio: number; dur: number; texto: string; legendas: Bloco[] };
export type Sfx = { src: string; inicio: number; volume: number };

export type DadosStory = {
  id: string; titulo: string; fps: number; largura: number; altura: number; duracao: number; voz: string;
  cenas: CenaStory[]; falas: FalaStory[]; sfx: Sfx[]; trilha: { src: string; janelas: [number, number][] };
};

// Geometria do layout clássico aprovado (app/clipo/render.py: TOP_H = 720, legenda centrada em y = 1400).
export const TOPO_H = 720;
export const JOGO_H = 1200;
export const LEGENDA_Y = 1400;
