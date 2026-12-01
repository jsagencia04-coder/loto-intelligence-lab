import { notFound } from "next/navigation";
import { Markdown } from "@/components/Markdown";
import { ProsePage } from "@/components/Prose";

type Doc = { slug: string; title: string; version: number; status: string; approved_by: string | null; published_at: string; content_hash: string; body_md: string };

const BACKEND = process.env.BACKEND_INTERNAL_URL || "http://localhost:8000";

export async function fetchDoc(slug: string): Promise<Doc | null> {
  try {
    const r = await fetch(`${BACKEND}/api/legal/${slug}`, { next: { revalidate: 60 } });
    return r.ok ? ((await r.json()) as Doc) : null;
  } catch {
    return null;
  }
}

export async function LegalDoc({ slug }: { slug: string }) {
  const d = await fetchDoc(slug);
  if (!d) notFound();
  return (
    <ProsePage title={d.title} intro={`Versão ${d.version} · publicada em ${new Date(d.published_at).toLocaleDateString("pt-BR")} · ${d.status === "aprovado" ? `aprovada por ${d.approved_by}` : "RASCUNHO pendente de revisão jurídica"}`}>
      <Markdown text={d.body_md} />
      <p className="text-xs text-slate-500">Impressão digital do conteúdo (SHA-256): <code>{d.content_hash.slice(0, 16)}…</code></p>
    </ProsePage>
  );
}
