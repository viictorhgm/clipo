import React from "react";
import { Audio, Video } from "@remotion/media";
import {
  AbsoluteFill, Easing, getRemotionEnvironment, Img, interpolate, Sequence, staticFile, useCurrentFrame,
  useVideoConfig,
} from "remotion";
import { COR, CONTORNO } from "../tema";
import { MarcaDagua } from "../MarcaDagua";
import {
  Bloco, BlocoJogo, Caixa, CenaStory, ClipeStory, DadosStory, JOGO_H, LEGENDA_Y, TOPO_H, Zoom,
} from "./tipos";

// ───────────────────────── utilidades ─────────────────────────
const SUAVE = Easing.bezier(0.16, 1, 0.3, 1);
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

/** Fator de zoom (≥1) de um alvo no instante t (s): entra em 0,22 s, segura, sai em 0,3 s. */
const fatorZoom = (zs: Zoom[], alvo: "cam" | "jogo", t: number) => {
  let z = 1, cx = 0.5, cy = 0.5;
  for (const k of zs.filter((q) => q.alvo === alvo)) {
    const r = Math.min(
      interpolate(t, [k.t, k.t + 0.22], [0, 1], { ...clamp, easing: SUAVE }),
      interpolate(t, [k.t + k.dur - 0.3, k.t + k.dur], [1, 0], { ...clamp, easing: Easing.in(Easing.quad) }));
    if (r > 0) { z *= 1 + (k.escala - 1) * r; cx = k.cx ?? 0.5; cy = k.cy ?? 0.45; }
  }
  return { z, cx, cy };
};

/** Caixa da webcam no instante t (s): interpola os quadros-chave do rastreio por rosto. */
const camEm = (track: number[][] | null | undefined, fixa: Caixa, t: number): Caixa => {
  if (!track || track.length === 0) return fixa;
  if (t <= track[0][0]) return track[0].slice(1) as Caixa;
  for (let i = 1; i < track.length; i++) {
    if (t <= track[i][0]) {
      const a = track[i - 1], b = track[i];
      const k = (t - a[0]) / Math.max(1e-6, b[0] - a[0]);
      return [1, 2, 3, 4].map((j) => a[j] + (b[j] - a[j]) * k) as Caixa;
    }
  }
  return track[track.length - 1].slice(1) as Caixa;
};

/** Mostra a REGIÃO `regiao` (normalizada) do quadro da fonte preenchendo a caixa w×h (cover, centrado). */
const Regiao: React.FC<{
  src: string; regiao: Caixa; w: number; h: number; z?: number; ox?: number; oy?: number;
  imagem?: boolean; som?: boolean; volume?: number | ((f: number) => number); filtro?: string; W: number; H: number;
  vel?: number;
}> = ({ src, regiao, w, h, z = 1, ox = 0.5, oy = 0.5, imagem, som, volume = 1, filtro, W, H, vel = 1 }) => {
  const [rx, ry, rw, rh] = regiao;
  const s = Math.max(w / (rw * W), h / (rh * H));
  const vw = W * s, vh = H * s;
  const left = w / 2 - (rx + rw / 2) * vw, top = h / 2 - (ry + rh / 2) * vh;
  const estilo: React.CSSProperties = { position: "absolute", width: vw, height: vh, left, top, maxWidth: "none" };
  return (
    <div style={{ position: "absolute", inset: 0, overflow: "hidden", filter: filtro }}>
      <div style={{ position: "absolute", inset: 0, scale: String(z), transformOrigin: `${ox * 100}% ${oy * 100}%` }}>
        {imagem ? <Img src={staticFile(src)} style={estilo} />
          : <Video src={staticFile(src)} muted={!som} volume={som ? volume : 0} style={estilo} playbackRate={vel} />}
      </div>
    </div>
  );
};

// ───────────────────────── legendas ─────────────────────────
// Estilo CLIPØ aprovado: branco com contorno preto, palavra falada em roxo-rosa #C65BFF, blocos de até 3 palavras.
export const Legenda: React.FC<{ blocos: Bloco[]; y?: number }> = ({ blocos, y = LEGENDA_Y }) => {
  const f = useCurrentFrame();
  const b = blocos.find((x) => f >= x.ini && f < x.fim);
  if (!b) return null;
  return (
    <div style={{ position: "absolute", top: y - 60, left: 70, width: 940, display: "flex", flexWrap: "wrap",
      justifyContent: "center", alignItems: "center", gap: "2px 20px" }}>
      {b.palavras.map((p, i) => {
        const visivel = f >= p.s - 2;
        const ativa = f >= p.s - 2 && f < Math.max(p.e, p.s + 8);
        const pop = interpolate(f, [p.s - 2, p.s + 5], [0.78, 1], { ...clamp, easing: Easing.bezier(0.2, 1.5, 0.4, 1) });
        return (
          <span key={i} style={{
            fontFamily: "Poppins", fontWeight: 700, fontSize: 76, lineHeight: 1.1,
            color: ativa ? COR.roxoDestaque : COR.branco, opacity: visivel ? 1 : 0,
            scale: String(visivel ? pop * (ativa ? 1.05 : 1) : 0.78),
            textShadow: "0 6px 18px rgba(0,0,0,0.6)", ...CONTORNO(12),
          }}>{p.w}</span>
        );
      })}
    </div>
  );
};

/** Fala de personagem do JOGO (não do streamer): menor, itálico, com selo "JOGO" — não confunde com a fala dele. */
const LegendaJogo: React.FC<{ blocos: BlocoJogo[] }> = ({ blocos }) => {
  const f = useCurrentFrame();
  const b = blocos.find((x) => f >= x.ini && f < x.fim);
  if (!b) return null;
  const e = interpolate(f, [b.ini, b.ini + 8], [0, 1], { ...clamp, easing: SUAVE });
  return (
    <div style={{ position: "absolute", top: LEGENDA_Y - 205, left: 60, width: 960, display: "flex",
      justifyContent: "center", opacity: e, translate: `0px ${(1 - e) * 14}px` }}>
      <div style={{ display: "flex", alignItems: "center", gap: 16, maxWidth: 960 }}>
        <span style={{ fontFamily: "Poppins", fontWeight: 700, fontSize: 26, letterSpacing: 2, color: COR.branco,
          background: COR.roxoDestaque, padding: "4px 12px", borderRadius: 8 }}>JOGO</span>
        <span style={{ fontFamily: "Poppins", fontWeight: 600, fontStyle: "italic", fontSize: 50, color: "#F1ECF7",
          textShadow: "0 4px 14px rgba(0,0,0,0.7)", ...CONTORNO(8) }}>{b.texto}</span>
      </div>
    </div>
  );
};

// ───────────────────────── camadas gráficas ─────────────────────────
const Rotulo: React.FC<{ texto: string; criador: string }> = ({ texto, criador }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const ent = interpolate(f, [0, 0.35 * fps], [0, 1], { ...clamp, easing: SUAVE });
  const sai = interpolate(f, [2.6 * fps, 2.8 * fps], [1, 0], { ...clamp, easing: Easing.in(Easing.quad) });
  const [num, ...resto] = texto.split(" · ");
  return (
    <div style={{ position: "absolute", left: 36, top: TOPO_H - 150, opacity: Math.min(ent, sai),
      translate: `${(1 - ent) * -50}px 0px`, scale: String(0.94 + 0.06 * ent) }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: 14, padding: "10px 24px 12px 20px", borderRadius: 18,
        background: "rgba(11,7,16,0.80)" }}>
        <span style={{ fontFamily: "Anton", fontSize: 54, color: COR.roxoDestaque, lineHeight: 1 }}>{num}</span>
        <span style={{ fontFamily: "Poppins", fontWeight: 700, fontSize: 38, color: COR.branco, lineHeight: 1.05 }}>{resto.join(" · ")}</span>
      </div>
      {criador && <div style={{ marginTop: 8, marginLeft: 6, fontFamily: "Poppins", fontWeight: 600, fontSize: 26, color: "#E9E2F2",
        textShadow: "0 2px 8px rgba(0,0,0,0.8)" }}>live do {criador}</div>}
    </div>
  );
};

/** Etiqueta curta no topo da área do jogo (ex.: "REPLAY"), piscando devagar. */
const Selo: React.FC<{ texto: string }> = ({ texto }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const ent = interpolate(f, [0, 8], [0, 1], { ...clamp, easing: SUAVE });
  const pisca = 0.75 + 0.25 * Math.cos((f / fps) * Math.PI * 2);
  return (
    <div style={{ position: "absolute", left: 40, top: TOPO_H + 110, opacity: ent, translate: `${(1 - ent) * -30}px 0px`,
      display: "flex", alignItems: "center", gap: 12, padding: "8px 18px", borderRadius: 12, background: "rgba(11,7,16,0.78)" }}>
      <div style={{ width: 18, height: 18, borderRadius: 9, background: COR.roxoDestaque, opacity: pisca }} />
      <span style={{ fontFamily: "Poppins", fontWeight: 700, fontSize: 34, letterSpacing: 3, color: COR.branco }}>{texto}</span>
    </div>
  );
};

const Titulo: React.FC<{ linhas: string[]; destaque?: string }> = ({ linhas, destaque }) => {
  const f = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const sai = interpolate(f, [durationInFrames - 10, durationInFrames], [1, 0], clamp);
  return (
    <div style={{ position: "absolute", top: 930, width: 1080, display: "flex", flexDirection: "column", alignItems: "center",
      gap: 6, opacity: sai }}>
      {linhas.map((l, i) => {
        const p = interpolate(f, [i * 5, i * 5 + 0.4 * fps], [0, 1], { ...clamp, easing: Easing.bezier(0.2, 1.3, 0.4, 1) });
        return (
          <div key={i} style={{ fontFamily: "Anton", fontSize: 104, lineHeight: 1.04, letterSpacing: 1, color: COR.branco,
            opacity: Math.min(1, p * 1.6), scale: String(0.82 + 0.18 * p), translate: `0px ${(1 - p) * 40}px`,
            textShadow: "0 10px 30px rgba(0,0,0,0.65)", ...CONTORNO(10) }}>
            {l.split(" ").map((w, k) => (
              <span key={k} style={{ color: w === destaque ? COR.roxoDestaque : COR.branco }}>{k ? " " : ""}{w}</span>
            ))}
          </div>
        );
      })}
    </div>
  );
};

const Placar: React.FC<{ itens: string[] }> = ({ itens }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = interpolate(f, [0.4 * fps, 0.75 * fps], [0, 1], { ...clamp, easing: Easing.bezier(0.2, 1.5, 0.4, 1) });
  const [a, placar, b] = itens;
  return (
    <div style={{ position: "absolute", top: 1010, width: 1080, display: "flex", justifyContent: "center", alignItems: "center",
      gap: 34, opacity: Math.min(1, p * 1.5), scale: String(0.7 + 0.3 * p) }}>
      <span style={{ fontFamily: "Anton", fontSize: 76, color: COR.branco, ...CONTORNO(8) }}>{a}</span>
      <span style={{ fontFamily: "Anton", fontSize: 150, color: COR.roxoDestaque, lineHeight: 1,
        textShadow: `0 0 50px ${COR.roxoDestaque}66`, ...CONTORNO(10) }}>{placar}</span>
      <span style={{ fontFamily: "Anton", fontSize: 76, color: COR.branco, ...CONTORNO(8) }}>{b}</span>
    </div>
  );
};

// ───────────────────────── cenas ─────────────────────────
/** Webcam em cima (1080×720) + gameplay embaixo (1080×1200): o layout clássico aprovado, sem borda/linha/degradê. */
const Dividido: React.FC<{ src: string; cam: Caixa; jogo: Caixa; zooms: Zoom[]; W: number; H: number; imagem?: boolean;
  volume?: number | ((f: number) => number); som?: boolean; filtro?: string; camTrack?: number[][] | null; vel?: number }> = (p) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = f / fps;
  const cam = camEm(p.camTrack, p.cam, t);
  const zc = fatorZoom(p.zooms, "cam", t);
  const zj = fatorZoom(p.zooms, "jogo", t);
  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      <div style={{ position: "absolute", left: 0, top: TOPO_H, width: 1080, height: JOGO_H, overflow: "hidden" }}>
        <Regiao src={p.src} regiao={p.jogo} w={1080} h={JOGO_H} z={zj.z} ox={zj.cx} oy={zj.cy} imagem={p.imagem}
          som={p.som} volume={p.volume} filtro={p.filtro} W={p.W} H={p.H} vel={p.vel} />
      </div>
      <div style={{ position: "absolute", left: 0, top: 0, width: 1080, height: TOPO_H, overflow: "hidden" }}>
        <Regiao src={p.src} regiao={cam} w={1080} h={TOPO_H} z={zc.z} ox={zc.cx} oy={zc.cy} imagem={p.imagem}
          filtro={p.filtro} W={p.W} H={p.H} vel={p.vel} />
      </div>
    </AbsoluteFill>
  );
};

/** Jogo sem imagem (tela preta): a webcam fica na FAIXA DE CIMA (mesma geometria do layout aprovado) e o resto
 *  da tela é ela mesma desfocada. Assim a marca d'água (fixa na divisão, y≈753) nunca cai no rosto — no 1º teste,
 *  com o painel no meio da tela, a marca ficava na testa do streamer. */
const CamGrande: React.FC<{ c: ClipeStory; volume?: number | ((f: number) => number) }> = ({ c, volume = 1 }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const zc = fatorZoom(c.zooms, "cam", f / fps);
  const cam = camEm(c.camTrack, c.cam!, f / fps);
  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      <Regiao src={c.src} regiao={cam} w={1080} h={1920} filtro="blur(38px) brightness(0.42) saturate(1.2)"
        W={c.largura_fonte} H={c.altura_fonte} />
      <div style={{ position: "absolute", left: 0, top: 0, width: 1080, height: TOPO_H, overflow: "hidden" }}>
        <Regiao src={c.src} regiao={cam} w={1080} h={720} z={zc.z} ox={zc.cx} oy={zc.cy} som volume={volume}
          W={c.largura_fonte} H={c.altura_fonte} />
      </div>
    </AbsoluteFill>
  );
};

/** Ação pura (ex.: o ataque): o jogo ocupa a tela inteira por um instante — quebra de padrão com propósito. */
const JogoCheio: React.FC<{ c: ClipeStory; volume?: number | ((f: number) => number) }> = ({ c, volume = 1 }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const zj = fatorZoom(c.zooms, "jogo", f / fps);
  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      <Regiao src={c.src} regiao={c.jogo!} w={1080} h={1920} z={zj.z} ox={zj.cx} oy={zj.cy} som volume={volume}
        W={c.largura_fonte} H={c.altura_fonte} vel={c.velocidade ?? 1} />
    </AbsoluteFill>
  );
};

const Cena: React.FC<{ c: CenaStory; dados: DadosStory }> = ({ c, dados }) => {
  const { fps } = useVideoConfig();
  const W = 2560, H = 1440;
  if (c.tipo === "titulo" || c.tipo === "fim") {
    return (
      <AbsoluteFill>
        <Congelado c={c} W={W} H={H} />
        {c.tipo === "titulo" && c.texto && <Titulo linhas={c.texto} destaque={c.destaque} />}
        {c.tipo === "fim" && c.placar && <Placar itens={c.placar} />}
      </AbsoluteFill>
    );
  }
  const cl = c.clipe!;
  // ponte: o áudio do jogo baixa enquanto a narração fala (a fala do streamer nunca fica embaixo da narração)
  const narr = dados.falas.find((x) => x.inicio >= c.inicio && x.inicio < c.inicio + c.duracao);
  const volume = c.tipo === "ponte" && narr
    ? (f: number) => {
      const g = f + c.inicio;
      const dentro = interpolate(g, [narr.inicio - 6, narr.inicio + 4, narr.inicio + narr.dur, narr.inicio + narr.dur + 10],
        [0, 1, 1, 0], clamp);
      return 0.85 - 0.6 * dentro;
    }
    : (cl.mudo && cl.mudo.length
      ? (f: number) => {
        // silencia trechos do áudio original (ex.: voz sobreposta pelo editor de terceiros), com rampa de 2 quadros
        let v = 1;
        for (const [a, b] of cl.mudo!) v = Math.min(v, 1 - interpolate(f, [a * fps - 2, a * fps, b * fps, b * fps + 2], [0, 1, 1, 0], clamp));
        return v;
      }
      : 1);
  const vel = cl.velocidade ?? 1;
  // rampa de 3 quadros nas pontas de cada clipe: emenda sem estalo (o áudio é cortado no meio da onda)
  const borda = (f: number) => Math.min(1, (f + 1) / 3, (c.duracao - f) / 3);
  const volFinal = (f: number) => (typeof volume === "function" ? volume(f) : volume) * Math.max(0, borda(f));
  return (
    <AbsoluteFill>
      {cl.layout === "camGrande" ? <CamGrande c={cl} volume={volFinal} />
        : cl.layout === "jogoCheio" ? <JogoCheio c={cl} volume={volFinal} />
        : <Dividido src={cl.src} cam={cl.cam!} jogo={cl.jogo!} zooms={cl.zooms} W={cl.largura_fonte} H={cl.altura_fonte}
          som={!cl.audioExterno} volume={volFinal} camTrack={cl.camTrack} vel={vel} />}
      {cl.audioExterno && <Audio src={staticFile(cl.audioExterno)} volume={1} />}
      {cl.selo && <Selo texto={cl.selo} />}
      {c.texto && <Titulo linhas={c.texto} destaque={c.destaque} />}
      <LegendaJogo blocos={cl.legendasJogo} />
      <Legenda blocos={cl.legendas} />
    </AbsoluteFill>
  );
};

const Congelado: React.FC<{ c: CenaStory; W: number; H: number }> = ({ c, W, H }) => {
  const f = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const kb = interpolate(f, [0, durationInFrames], [1, 1.05]);
  const escurece = interpolate(f, [0, 8], [0, 1], clamp);
  return (
    <AbsoluteFill style={{ scale: String(kb) }}>
      <Dividido src={c.still!} cam={c.cam!} jogo={c.jogo!} zooms={[]} W={W} H={H} imagem
        filtro={`saturate(${1 - 0.55 * escurece}) brightness(${1 - 0.38 * escurece})`} />
    </AbsoluteFill>
  );
};

const Trilha: React.FC<{ d: DadosStory }> = ({ d }) => {
  const { fps } = useVideoConfig();
  const vol = (f: number) => {
    let v = 0;
    for (const [a, b] of d.trilha.janelas) v = Math.max(v, interpolate(f, [a - 0.2 * fps, a + 0.3 * fps, b - 0.2 * fps, b + 0.5 * fps], [0, 1, 1, 0], clamp));
    const naNarr = d.falas.some((x) => f >= x.inicio - 6 && f < x.inicio + x.dur + 6);
    return v * (naNarr ? 0.10 : 0.17);
  };
  return <Audio src={staticFile(d.trilha.src)} volume={vol} />;
};

// ───────────────────────── composição ─────────────────────────
export const Story: React.FC<{ dados: DadosStory }> = ({ dados }) => {
  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      {dados.cenas.map((c) => (
        <Sequence key={c.id} from={c.inicio} durationInFrames={c.duracao} name={c.id}>
          <Cena c={c} dados={dados} />
        </Sequence>
      ))}
      {/* rótulos n/N: camada própria de 3 s (dentro da cena eles sumiam quando a cena era curta — 1/3 do javali) */}
      {dados.cenas.filter((c) => c.rotulo).map((c) => (
        <Sequence key={`rot-${c.id}`} from={c.inicio} durationInFrames={180} name={`rótulo ${c.id}`}>
          <Rotulo texto={c.rotulo!} criador={c.clipe?.criador ?? ""} />
        </Sequence>
      ))}
      {dados.falas.map((x) => (
        <Sequence key={x.id} from={x.inicio} durationInFrames={x.dur + 30} name={`narração ${x.id}`}>
          <Audio src={staticFile(x.src)} volume={1} />
          <Legenda blocos={x.legendas} />
        </Sequence>
      ))}
      {dados.sfx.map((s, i) => (
        <Sequence key={`sfx${i}`} from={s.inicio} name={`sfx ${i}`}>
          <Audio src={staticFile(s.src)} volume={s.volume} />
        </Sequence>
      ))}
      <Trilha d={dados} />
      {/* marca d'água: só no Studio (conferência). No render final ela entra UMA vez, pelo FFmpeg (clipo.entrega). */}
      {getRemotionEnvironment().isStudio && <MarcaDagua />}
    </AbsoluteFill>
  );
};
