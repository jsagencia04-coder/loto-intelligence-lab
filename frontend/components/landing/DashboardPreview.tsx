import { hypergeom } from "@/lib/math";

// Prévia visual da interface. Os números exibidos são probabilidades teóricas exatas (não estatísticas de uso).
export function DashboardPreview() {
  const dist = [9, 10, 11, 12, 13, 14].map((k) => ({ k, p: hypergeom(k, 15).value }));
  const max = Math.max(...dist.map((d) => d.p));
  const pAny = [11, 12, 13, 14, 15].reduce((s, k) => s + hypergeom(k, 15).value, 0);
  const anyLabel = `1 em ${(1 / pAny).toLocaleString("pt-BR", { maximumFractionDigits: 2 })}`;
  return (
    <figure className="card relative overflow-hidden p-4 shadow-[0_40px_120px_-40px_rgba(16,185,129,.35)]" aria-label="Prévia ilustrativa do laboratório">
      <div className="mb-4 flex items-center gap-2">
        <span className="h-2.5 w-2.5 rounded-full bg-rose-400/70" />
        <span className="h-2.5 w-2.5 rounded-full bg-amber-400/70" />
        <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/70" />
        <span className="ml-3 rounded-md bg-navy-950/70 px-2 py-0.5 font-mono text-[11px] text-slate-400">lab / probabilidade / lotofácil</span>
      </div>
      <div className="grid grid-cols-3 gap-3">
        {[
          ["Combinações", "3.268.760"],
          ["15 acertos", "1 em 3.268.760"],
          ["Prêmio (≥ 11)", anyLabel],
        ].map(([l, v]) => (
          <div key={l} className="rounded-xl border border-white/10 bg-navy-950/60 p-3">
            <div className="text-[11px] text-slate-400">{l}</div>
            <div className="tnum mt-1 text-sm font-semibold text-white md:text-base">{v}</div>
          </div>
        ))}
      </div>
      <div className="mt-4 rounded-xl border border-white/10 bg-navy-950/60 p-4">
        <div className="mb-3 flex items-center justify-between text-[11px] text-slate-400">
          <span>Distribuição exata de acertos (aposta de 15)</span>
          <span className="font-mono text-emerald-400">C(15,k)·C(10,15−k)/C(25,15)</span>
        </div>
        <div className="flex h-36 items-end gap-3">
          {dist.map((d) => (
            <div key={d.k} className="flex flex-1 flex-col items-center gap-1.5">
              <div className="w-full rounded-t-md bg-gradient-to-t from-emerald-600 to-emerald-400" style={{ height: `${Math.max(4, (d.p / max) * 120)}px` }} />
              <span className="tnum text-[11px] text-slate-400">{d.k}</span>
            </div>
          ))}
        </div>
      </div>
      <div className="mt-4 grid grid-cols-5 gap-1.5">
        {Array.from({ length: 25 }, (_, i) => (
          <div key={i} className={`tnum grid h-8 place-items-center rounded-md text-xs ${[0, 2, 4, 6, 7, 9, 12, 13, 15, 16, 18, 19, 21, 23, 24].includes(i) ? "bg-emerald-500/20 text-emerald-300" : "bg-white/[.03] text-slate-500"}`}>
            {String(i + 1).padStart(2, "0")}
          </div>
        ))}
      </div>
      <figcaption className="mt-3 text-[11px] text-slate-500">Prévia ilustrativa da interface. Valores mostrados: probabilidades teóricas exatas.</figcaption>
    </figure>
  );
}
