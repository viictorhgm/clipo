import React from "react";
import { Video } from "@remotion/media";
import { AbsoluteFill, Easing, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { Legendas } from "./Legendas";
import { Clipe, CONTORNO, COR, DEGRADE, Selo, Zoom } from "./tema";

// Layout "dividido": webcam recortada em cima (painel com borda em degradê), gameplay recortado embaixo.
// Câmera digital: deriva lenta + "punch-in" em cada emenda interna + zooms de reação/ênfase do roteiro.
const CAM = { x: 40, y: 230, w: 1000, h: 560 };
const JOGO = { y: 830, h: 1090 };

const fatorZoom = (zs: Zoom[], alvo: string, t: number) => {
  let z = 1, cx = 0.5, cy = 0.5;
  for (const k of zs.filter((q) => q.alvo === alvo)) {
    const r = Math.min(
      interpolate(t, [k.t, k.t + 0.22], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.2, 0.9, 0.3, 1) }),
      interpolate(t, [k.t + k.dur - 0.3, k.t + k.dur], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }));
    if (r > 0) { z *= 1 + (k.escala - 1) * r; cx = k.cx; cy = k.cy; }
  }
  return { z, cx, cy };
};

const Recorte: React.FC<{ c: Clipe; caixa: { w: number; h: number }; regiao: [number, number, number, number];
  z: number; ox: number; oy: number; som: boolean; trim: number }> = ({ c, caixa, regiao, z, ox, oy, som, trim }) => {
  const [rx, ry, rw, rh] = regiao;
  const W = c.largura_fonte, H = c.altura_fonte;
  const s = Math.max(caixa.w / (rw * W), caixa.h / (rh * H));
  const vw = W * s, vh = H * s;
  const left = caixa.w / 2 - (rx + rw / 2) * vw, top = caixa.h / 2 - (ry + rh / 2) * vh;
  return (
    <div style={{ position: "absolute", inset: 0, overflow: "hidden" }}>
      <div style={{ position: "absolute", inset: 0, scale: String(z), transformOrigin: `${ox * 100}% ${oy * 100}%` }}>
        <Video src={staticFile(c.src)} muted={!som} volume={som ? 1 : 0} trimBefore={trim || undefined}
          style={{ position: "absolute", width: vw, height: vh, left, top, maxWidth: "none" }} />
      </div>
    </div>
  );
};

export const CenaClipe: React.FC<{ c: Clipe; pos?: number; textoGancho?: string; selo?: Selo; inicioClipe?: number;
  semFlash?: boolean; zoomExtra?: number }> = ({ c, pos, textoGancho, selo, inicioClipe = 0, semFlash, zoomExtra = 1 }) => {
  const f = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const t = (f + inicioClipe) / fps;            // tempo dentro do sub-clipe (legendas, zooms e emendas)
  // punch-in nas emendas internas (corte seco vira "jump cut" com energia)
  const ultimoCorte = Math.max(...c.cortes.filter((k) => k <= t + 1e-6));
  const punch = interpolate(t - ultimoCorte, [0, 0.2], [1.07, 1], {
    extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.2, 0.9, 0.3, 1) });
  const deriva = interpolate(f, [0, durationInFrames], [1.0, 1.045]);
  const zj = fatorZoom(c.zooms, "jogo", t);
  const zc = fatorZoom(c.zooms, "cam", t);
  const jogoW = 1080 / JOGO.h * c.altura_fonte / c.largura_fonte;   // fração da largura que cabe
  const regiaoJogo: [number, number, number, number] = [c.jogo_cx - jogoW / 2, 0, jogoW, 1];
  const entra = interpolate(f, [0, 10], [0, 1], { extrapolateRight: "clamp", easing: Easing.bezier(0.2, 0.9, 0.3, 1) });

  return (
    <AbsoluteFill style={{ backgroundColor: COR.preto }}>
      <Img src={staticFile(c.fundo)} style={{ position: "absolute", inset: 0, width: 1080, height: 1920, objectFit: "cover" }} />
      {/* gameplay (único com áudio) */}
      <div style={{ position: "absolute", left: 0, top: JOGO.y, width: 1080, height: JOGO.h, overflow: "hidden",
        filter: `brightness(${c.brilho ?? 1}) contrast(1.04) saturate(1.08)` }}>
        <Recorte c={c} caixa={{ w: 1080, h: JOGO.h }} regiao={regiaoJogo} z={punch * deriva * zj.z * zoomExtra} ox={zj.cx} oy={zj.cy} som trim={inicioClipe} />
        <div style={{ position: "absolute", left: 0, top: 0, width: 1080, height: 10, background: DEGRADE }} />
        <div style={{ position: "absolute", left: 0, bottom: 0, width: 1080, height: 360,
          background: "linear-gradient(transparent, rgba(11,7,16,0.55))" }} />
      </div>
      {/* webcam */}
      {c.cam && (
        <div style={{ position: "absolute", left: CAM.x - 7, top: CAM.y - 7, width: CAM.w + 14, height: CAM.h + 14,
          borderRadius: 42, background: DEGRADE, boxShadow: "0 18px 50px rgba(0,0,0,0.55)",
          scale: String(0.94 + 0.06 * entra) }}>
          <div style={{ position: "absolute", left: 7, top: 7, width: CAM.w, height: CAM.h, borderRadius: 36,
            overflow: "hidden", background: COR.preto }}>
            <Recorte c={c} caixa={{ w: CAM.w, h: CAM.h }} regiao={c.cam} z={zc.z * (0.5 + 0.5 * punch)} ox={zc.cx} oy={zc.cy} som={false} trim={inicioClipe} />
          </div>
        </div>
      )}
      {/* marca d'água: NÃO fica aqui — é a camada global <MarcaDagua/> em Top10.tsx */}
      {/* selo da posição / texto do gancho */}
      {(pos !== undefined || selo) && (
        <div style={{ position: "absolute", left: 40, top: JOGO.y + 34, display: "flex", alignItems: "center", gap: 14,
          padding: "6px 26px 6px 18px", borderRadius: 60, background: "rgba(11,7,16,0.82)", border: `4px solid ${selo?.cor ?? COR.laranja}`,
          translate: `${interpolate(f, textoGancho ? [160, 174] : [4, 18], [-1100, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp", easing: Easing.bezier(0.2, 1.2, 0.4, 1) })}px 0px` }}>
          <span style={{ fontFamily: "Anton", fontSize: 64, color: selo?.cor ?? COR.laranja, lineHeight: 1.1 }}>{selo ? selo.grande : `#${pos}`}</span>
          <span style={{ fontFamily: "Poppins", fontWeight: 700, fontSize: 30, color: COR.branco, maxWidth: 760 }}>{selo ? selo.texto : c.criador}</span>
        </div>
      )}
      {textoGancho && (
        <div style={{ position: "absolute", top: JOGO.y + 40, width: 1080, display: "flex", justifyContent: "center",
          opacity: interpolate(f, [150, 162], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) }}>
          <span style={{ fontFamily: "Anton", fontSize: textoGancho.length > 16 ? 70 : 92, lineHeight: 1.12, color: COR.branco,
            padding: "4px 30px", background: COR.rosa, maxWidth: 920, textAlign: "center",
            rotate: "-3deg", scale: String(interpolate(f, [0, 8], [1.6, 1], { extrapolateRight: "clamp", easing: Easing.bezier(0.2, 1.4, 0.4, 1) })),
            boxShadow: `10px 10px 0 ${COR.preto}` }}>{textoGancho}</span>
        </div>
      )}
      <Legendas blocos={c.legendas} desloc={inicioClipe} />
      {/* flash curto de entrada */}
      {!semFlash && <AbsoluteFill style={{ backgroundColor: COR.branco, opacity: interpolate(f, [0, 5], [0.5, 0], { extrapolateRight: "clamp" }), pointerEvents: "none" }} />}
      <span style={{ display: "none", ...CONTORNO(0) }} />
    </AbsoluteFill>
  );
};
