import React from "react";
import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { CONTORNO, COR, DEGRADE } from "./tema";

const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

// Fundo animado: listras diagonais da marca deslizando + vinheta. Discreto o bastante para o número reinar.
export const FundoListras: React.FC<{ intensidade?: number }> = ({ intensidade = 1 }) => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill style={{ backgroundColor: COR.preto, overflow: "hidden" }}>
      <div style={{ position: "absolute", left: -900, top: -900, width: 2900, height: 3700, rotate: "-18deg", opacity: 0.22 * intensidade,
        translate: `${(f * 6) % 280}px 0px`,
        background: `repeating-linear-gradient(90deg, ${COR.rosa} 0 70px, transparent 70px 140px, ${COR.roxo} 140px 210px, transparent 210px 280px)` }} />
      <AbsoluteFill style={{ background: `radial-gradient(circle at 50% 45%, rgba(180,75,255,0.35), rgba(11,7,16,0.92) 62%)` }} />
    </AbsoluteFill>
  );
};

// A marca d'água NÃO é desenhada aqui: ela é a camada global <MarcaDagua/> (posição fixa na costura, y≈753–836).
// Todo texto das cartelas evita a faixa y 740–850 para não colidir com ela.

const TextoDegrade: React.FC<{ children: React.ReactNode; size: number; style?: React.CSSProperties }> = ({ children, size, style }) => (
  <div style={{ position: "relative", fontFamily: "Anton", fontSize: size, lineHeight: 1, ...style }}>
    <span style={{ position: "absolute", inset: 0, color: COR.preto, ...CONTORNO(size / 14), filter: "drop-shadow(0 14px 0 rgba(0,0,0,0.6))" }}>{children}</span>
    <span style={{ position: "relative", background: DEGRADE, WebkitBackgroundClip: "text", backgroundClip: "text", color: "transparent" }}>{children}</span>
  </div>
);

// Narração exibida palavra a palavra (proporcional ao tempo da fala) — acessibilidade sem poluir.
const FalaTexto: React.FC<{ texto: string; ini: number; dur: number; top: number }> = ({ texto, ini, dur, top }) => {
  const f = useCurrentFrame();
  const ws = texto.split(" ");
  const tot = ws.reduce((a, w) => a + w.length + 1, 0);
  let acc = 0;
  return (
    <div style={{ position: "absolute", top, left: 100, width: 880, display: "flex", flexWrap: "wrap", justifyContent: "center", gap: "2px 14px" }}>
      {ws.map((w, i) => {
        const s = ini + (dur * acc) / tot;
        acc += w.length + 1;
        return <span key={i} style={{ fontFamily: "Poppins", fontWeight: 600, fontSize: 50, color: COR.branco,
          opacity: interpolate(f, [s - 3, s + 3], [0, 1], clamp), ...CONTORNO(8) }}>{w}</span>;
      })}
    </div>
  );
};

export const CenaNumero: React.FC<{ pos: number; rotulo: string; criador: string; fala: string; vozIni: number; vozDur: number }> =
  ({ pos, rotulo, criador, fala, vozIni, vozDur }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const bate = spring({ frame: f - 6, fps, config: { damping: 11, stiffness: 170, mass: 0.9 } });
  const tremor = f > 12 && f < 24 ? Math.sin(f * 2.3) * (24 - f) * 0.9 : 0;
  return (
    <AbsoluteFill>
      <FundoListras />
      <div style={{ position: "absolute", top: 250, width: 1080, display: "flex", justifyContent: "center",
        scale: String(interpolate(bate, [0, 1], [2.8, 1])), rotate: `${interpolate(bate, [0, 1], [-14, -4])}deg`,
        opacity: interpolate(f, [5, 8], [0, 1], clamp), translate: `${tremor}px ${tremor * 0.4}px` }}>
        <TextoDegrade size={430}>#{pos}</TextoDegrade>
      </div>
      <div style={{ position: "absolute", top: 885, width: 1080, display: "flex", justifyContent: "center",
        translate: `0px ${interpolate(f, [14, 26], [60, 0], { ...clamp, easing: Easing.bezier(0.2, 1, 0.3, 1) })}px`,
        opacity: interpolate(f, [14, 22], [0, 1], clamp) }}>
        <span style={{ fontFamily: "Anton", fontSize: 92, color: COR.branco, padding: "4px 28px", background: COR.roxo,
          boxShadow: `9px 9px 0 ${COR.preto}`, rotate: "-2deg" }}>{rotulo}</span>
      </div>
      <div style={{ position: "absolute", top: 1035, width: 1080, display: "flex", justifyContent: "center",
        opacity: interpolate(f, [22, 30], [0, 1], clamp) }}>
        <span style={{ fontFamily: "Poppins", fontWeight: 700, fontSize: 36, color: COR.preto, background: COR.laranja,
          padding: "6px 22px", borderRadius: 40, letterSpacing: 1 }}>{criador}</span>
      </div>
      <FalaTexto texto={fala} ini={vozIni} dur={vozDur} top={1150} />
    </AbsoluteFill>
  );
};

export const CenaAbertura: React.FC<{ titulo: { topo: string; grande: string; baixo: string } }> = ({ titulo }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const s1 = spring({ frame: f - 4, fps, config: { damping: 12, stiffness: 180 } });
  const s2 = spring({ frame: f - 14, fps, config: { damping: 10, stiffness: 160 } });
  const barra = interpolate(f, [26, 40], [0, 1], { ...clamp, easing: Easing.bezier(0.7, 0, 0.3, 1) });
  return (
    <AbsoluteFill>
      <FundoListras intensidade={1.4} />
      <div style={{ position: "absolute", top: 300, width: 1080, textAlign: "center", fontFamily: "Poppins", fontWeight: 700,
        fontSize: 56, letterSpacing: 8, color: COR.laranja, opacity: s1, translate: `0px ${(1 - s1) * -40}px` }}>{titulo.topo}</div>
      <div style={{ position: "absolute", top: 390, width: 1080, display: "flex", justifyContent: "center",
        scale: String(interpolate(s2, [0, 1], [3, 1])), opacity: interpolate(f, [13, 16], [0, 1], clamp), rotate: "-3deg" }}>
        <TextoDegrade size={titulo.grande.length > 6 ? 230 : 320}>{titulo.grande}</TextoDegrade>
      </div>
      <div style={{ position: "absolute", top: 890, left: 60, width: 960, display: "flex", justifyContent: "center" }}>
        <div style={{ position: "relative", padding: "6px 26px" }}>
          <div style={{ position: "absolute", inset: 0, background: COR.roxo, transformOrigin: "left", scale: `${barra} 1`,
            boxShadow: `9px 9px 0 ${COR.preto}` }} />
          <span style={{ position: "relative", fontFamily: "Anton", fontSize: 64, color: COR.branco, lineHeight: 1.15, whiteSpace: "nowrap",
            opacity: interpolate(f, [30, 38], [0, 1], clamp) }}>{titulo.baixo}</span>
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const CenaFim: React.FC<{ linhas: string[] }> = ({ linhas }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  return (
    <AbsoluteFill>
      <FundoListras />
      {linhas.map((l, i) => {
        const s = spring({ frame: f - 4 - i * 8, fps, config: { damping: 12 } });
        return <div key={i} style={{ position: "absolute", top: 330 + i * 170, width: 1080, display: "flex", justifyContent: "center",
          scale: String(interpolate(s, [0, 1], [2, 1])), opacity: s }}>
          <TextoDegrade size={150}>{l}</TextoDegrade></div>;
      })}
      <div style={{ position: "absolute", top: 900, width: 1080, display: "flex", justifyContent: "center",
        opacity: interpolate(f, [24, 32], [0, 1], clamp) }}>
        <span style={{ fontFamily: "Anton", fontSize: 76, color: COR.preto, background: COR.laranja, padding: "4px 30px",
          rotate: "-2deg", boxShadow: `8px 8px 0 ${COR.rosa}` }}>COMENTA AÍ 👇</span>
      </div>
    </AbsoluteFill>
  );
};

// Curiosidades (conceito B): cartela curta "DETALHE n/total" — visual diferente do ranking (sem número gigante),
// barra de progresso no topo e o nome do detalhe numa faixa rosa. Narração curta explica o detalhe.
export const CenaDetalhe: React.FC<{ n: number; total: number; rotulo: string; criador: string; fala: string;
  vozIni: number; vozDur: number }> = ({ n, total, rotulo, criador, fala, vozIni, vozDur }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const s = spring({ frame: f - 2, fps, config: { damping: 14, stiffness: 200 } });
  return (
    <AbsoluteFill>
      <FundoListras intensidade={0.7} />
      <div style={{ position: "absolute", top: 250, left: 140, width: 800, display: "flex", gap: 14 }}>
        {Array.from({ length: total }).map((_, i) => (
          <div key={i} style={{ flex: 1, height: 14, borderRadius: 8, background: i < n ? DEGRADE : "rgba(255,255,255,0.18)",
            opacity: i === n - 1 ? interpolate(f, [4, 12], [0.3, 1], clamp) : 1 }} />
        ))}
      </div>
      <div style={{ position: "absolute", top: 330, width: 1080, textAlign: "center", fontFamily: "Poppins", fontWeight: 700,
        fontSize: 58, letterSpacing: 10, color: COR.laranja, opacity: s }}>DETALHE {n}</div>
      <div style={{ position: "absolute", top: 420, left: 70, width: 940, display: "flex", justifyContent: "center",
        scale: String(interpolate(s, [0, 1], [0.6, 1])), opacity: s }}>
        <span style={{ fontFamily: "Anton", fontSize: 104, lineHeight: 1.08, color: COR.branco, textAlign: "center",
          padding: "6px 30px", background: COR.rosa, boxShadow: `10px 10px 0 ${COR.preto}`, rotate: "-2deg" }}>{rotulo}</span>
      </div>
      <div style={{ position: "absolute", top: 885, width: 1080, display: "flex", justifyContent: "center",
        opacity: interpolate(f, [10, 18], [0, 1], clamp) }}>
        <span style={{ fontFamily: "Poppins", fontWeight: 700, fontSize: 34, color: COR.preto, background: COR.laranja,
          padding: "6px 22px", borderRadius: 40 }}>{criador}</span>
      </div>
      <FalaTexto texto={fala} ini={vozIni} dur={vozDur} top={1010} />
    </AbsoluteFill>
  );
};
