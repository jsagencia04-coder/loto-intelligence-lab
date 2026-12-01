"use client";

import dynamic from "next/dynamic";
import { useEffect, useState } from "react";

const Hero3D = dynamic(() => import("./Hero3D"), { ssr: false, loading: () => <StaticConstellation /> });

/** Fallback estático (SVG) — usado sem WebGL, durante o carregamento e como base para leitores de tela. */
export function StaticConstellation() {
  const pts = Array.from({ length: 25 }, (_, i) => {
    const a = i * 2.399963;
    const r = 38 * Math.sqrt((i + 0.5) / 25);
    return [50 + r * Math.cos(a), 50 + r * Math.sin(a)];
  });
  const cols = ["#00e5a0", "#38bdf8", "#795cff"];
  return (
    <svg viewBox="0 0 100 100" className="h-full w-full" aria-hidden="true">
      {pts.map(([x, y], i) => pts.slice(i + 1).map(([x2, y2], j) =>
        Math.hypot(x - x2, y - y2) < 17 ? <line key={`${i}-${j}`} x1={x} y1={y} x2={x2} y2={y2} stroke="#38bdf8" strokeOpacity=".2" strokeWidth=".3" /> : null))}
      {pts.map(([x, y], i) => <circle key={i} cx={x} cy={y} r="1.6" fill={cols[i % 3]} />)}
    </svg>
  );
}

function webgl() {
  try {
    const c = document.createElement("canvas");
    return !!(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}

export function HeroVisual() {
  const [mode, setMode] = useState<"static" | "3d" | "still">("static");
  useEffect(() => {
    if (!webgl()) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const save = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection?.saveData;
    if (save) return;
    const go = () => setMode(reduced ? "still" : "3d");
    const w = window as Window & { requestIdleCallback?: (cb: () => void) => number };
    if (w.requestIdleCallback) w.requestIdleCallback(go);
    else setTimeout(go, 600);
  }, []);
  return (
    <div className="relative aspect-square w-full max-w-[560px]">
      <div className="pointer-events-none absolute inset-[12%] rounded-full bg-[radial-gradient(circle,rgba(0,229,160,.18),rgba(56,189,248,.08)_45%,transparent_70%)] blur-2xl" />
      <div className="absolute inset-0">{mode === "static" ? <StaticConstellation /> : <Hero3D still={mode === "still"} />}</div>
      <p className="sr-only">Ilustração: as 25 dezenas distribuídas de forma equivalente numa esfera, representando a equiprobabilidade.</p>
    </div>
  );
}
