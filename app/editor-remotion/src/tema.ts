import { loadFont } from "@remotion/fonts";
import { staticFile } from "remotion";

// Identidade CLIPØ — rosa vibrante, roxo, laranja, preto nos detalhes.
export const COR = {
  rosa: "#FF2E93",
  rosaClaro: "#FF7AC8",
  roxo: "#B44BFF",
  roxoDestaque: "#C65BFF",
  laranja: "#FF8A1F",
  preto: "#0B0710",
  ameixa: "#1A0B24",
  branco: "#FFFFFF",
};

export const DEGRADE = `linear-gradient(100deg, ${COR.laranja} 0%, ${COR.rosa} 48%, ${COR.roxo} 100%)`;

// Fontes livres (OFL): Anton (títulos/números) e Poppins (texto/legendas).
loadFont({ family: "Anton", url: staticFile("fontes/Anton-Regular.ttf"), weight: "400" });
loadFont({ family: "Poppins", url: staticFile("fontes/Poppins-SemiBold.ttf"), weight: "600" });
loadFont({ family: "Poppins", url: staticFile("fontes/Poppins-Bold.ttf"), weight: "700" });

export const CONTORNO = (px: number, cor = COR.preto) => ({
  WebkitTextStroke: `${px}px ${cor}`,
  paintOrder: "stroke fill" as const,
});

// Zonas seguras (TikTok/Reels/Shorts em 1080×1920): evitar texto essencial nos ~200 px de cima,
// nos ~420 px de baixo (legenda/descrição do app) e na coluna de botões à direita (x > 940, y 900–1600).
export const SEGURO = { topo: 200, base: 1500, direita: 940 };

export type Palavra = { w: string; s: number; e: number };
export type Bloco = { ini: number; fim: number; palavras: Palavra[] };
export type Zoom = { alvo: "cam" | "jogo"; t: number; dur: number; escala: number; cx: number; cy: number };
export type Clipe = {
  id: string; src: string; fundo: string; dur: number; cortes: number[]; legendas: Bloco[];
  cam: [number, number, number, number] | null; jogo_cx: number; modo: "dividido" | "inteiro";
  zooms: Zoom[]; criador: string; brilho?: number; handle?: string; largura_fonte: number; altura_fonte: number;
};
export type Estilo = "top" | "humor" | "curiosidades" | "melhores";
export type Selo = { grande: string; texto: string; cor?: string };
export type Cena =
  | { tipo: "gancho"; inicio: number; duracao: number; clipe: Clipe; texto: string }
  | { tipo: "abertura"; inicio: number; duracao: number; titulo: { topo: string; grande: string; baixo: string } }
  | { tipo: "numero"; inicio: number; duracao: number; pos: number; rotulo: string; criador: string; fala: string;
      voz: { inicio: number; dur: number } }
  | { tipo: "clipe"; inicio: number; duracao: number; clipe: Clipe; pos?: number; selo?: Selo; titulo?: string;
      inicioClipe?: number; semFlash?: boolean }
  | { tipo: "detalhe"; inicio: number; duracao: number; n: number; total: number; rotulo: string; criador: string;
      fala: string; voz: { inicio: number; dur: number } }
  | { tipo: "teaser"; inicio: number; duracao: number; flashes: { clipe: Clipe; inicioClipe: number; dur: number }[];
      texto: string }
  | { tipo: "fim"; inicio: number; duracao: number; linhas: string[] };
export type Dados = {
  id: string; fps: number; largura: number; altura: number; duracao: number; stinger: number;
  cenas: Cena[]; falas: { src: string; inicio: number; dur: number; texto: string }[]; trilha: string; logo: string;
  estilo?: Estilo; transicao?: "faixas" | "flash" | "deslize";
};
