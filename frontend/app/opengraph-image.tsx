import { ImageResponse } from "next/og";

export const alt = "LOTO INTELLIGENCE LAB — Inteligência estatística aplicada às loterias";
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OG() {
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", flexDirection: "column", justifyContent: "center", padding: 80, background: "linear-gradient(135deg,#050b17,#0a1628 60%,#0d2a2a)", color: "#e6edf7" }}>
        <div style={{ fontSize: 22, letterSpacing: 6, color: "#e2c766" }}>INTELIGÊNCIA ESTATÍSTICA APLICADA ÀS LOTERIAS</div>
        <div style={{ fontSize: 76, fontWeight: 700, marginTop: 24 }}>LOTO INTELLIGENCE LAB</div>
        <div style={{ fontSize: 40, marginTop: 16, color: "#10b981" }}>Menos palpites. Mais método.</div>
        <div style={{ fontSize: 24, marginTop: 40, color: "#94a3b8" }}>Probabilidade exata · Testes de hipóteses · Monte Carlo · Auditoria SHA-256</div>
      </div>
    ),
    size,
  );
}
