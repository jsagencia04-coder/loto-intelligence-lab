export function LogoMark({ className = "h-8 w-8" }: { className?: string }) {
  // 5×5 grade de dezenas com uma distribuição destacada — referência ao volante de 25 dezenas.
  const on = new Set([1, 3, 6, 7, 9, 12, 13, 15, 17, 18, 20, 21, 23, 24, 25]);
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden="true">
      <rect x="0.5" y="0.5" width="39" height="39" rx="10" fill="#0d1525" stroke="rgba(0,229,160,.45)" />
      {Array.from({ length: 25 }, (_, i) => {
        const x = 8 + (i % 5) * 6;
        const y = 8 + Math.floor(i / 5) * 6;
        const active = on.has(i + 1);
        return <circle key={i} cx={x} cy={y} r={active ? 2 : 1.2} fill={active ? (i === 12 ? "#d4af37" : "#00e5a0") : "rgba(148,163,184,.35)"} />;
      })}
    </svg>
  );
}

export function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <LogoMark />
      <span className="leading-none">
        <span className="block text-[13px] font-display font-bold tracking-[0.18em] text-white">LOTO INTELLIGENCE</span>
        <span className="block text-[10px] font-medium tracking-[0.42em] text-emerald-400">LAB</span>
      </span>
    </span>
  );
}
