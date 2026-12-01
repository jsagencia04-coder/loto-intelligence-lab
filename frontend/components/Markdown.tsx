import Link from "next/link";
import { Fragment } from "react";

// Renderizador mínimo e seguro (sem HTML bruto): títulos, parágrafos, listas, **negrito** e [links](/caminho).
function inline(t: string, k: string) {
  const parts = t.split(/(\*\*[^*]+\*\*|\[[^\]]+\]\([^)\s]+\))/g);
  return parts.map((p, i) => {
    if (p.startsWith("**") && p.endsWith("**")) return <strong key={`${k}${i}`}>{p.slice(2, -2)}</strong>;
    const m = p.match(/^\[([^\]]+)\]\(([^)\s]+)\)$/);
    if (m) {
      const href = m[2];
      if (href.startsWith("/")) return <Link key={`${k}${i}`} href={href} className="text-emerald-300 underline">{m[1]}</Link>;
      if (/^(https:|mailto:)/.test(href)) return <a key={`${k}${i}`} href={href} rel="noopener noreferrer" className="text-emerald-300 underline">{m[1]}</a>;
      return m[1];
    }
    return <Fragment key={`${k}${i}`}>{p}</Fragment>;
  });
}

export function Markdown({ text }: { text: string }) {
  const blocks = text.replace(/\r/g, "").split(/\n{2,}/);
  return (
    <>
      {blocks.map((b, i) => {
        const lines = b.split("\n").filter(Boolean);
        if (!lines.length) return null;
        if (lines[0].startsWith("## ")) return <h2 key={i}>{inline(lines[0].slice(3), `h${i}`)}{lines.length > 1 && <span className="block text-base font-normal text-slate-300">{inline(lines.slice(1).join(" "), `hp${i}`)}</span>}</h2>;
        if (lines[0].startsWith("# ")) return <h2 key={i}>{inline(lines[0].slice(2), `h${i}`)}</h2>;
        if (lines.every((l) => /^[-*] /.test(l))) return <ul key={i}>{lines.map((l, j) => <li key={j}>{inline(l.slice(2), `l${i}-${j}`)}</li>)}</ul>;
        return <p key={i}>{inline(lines.join(" "), `p${i}`)}</p>;
      })}
    </>
  );
}
