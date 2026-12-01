import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { LegalDoc } from "@/components/LegalDoc";

const TITLES: Record<string, string> = { termos: "Termos de uso", privacidade: "Política de privacidade", cancelamento: "Política de cancelamento",
  reembolso: "Política de reembolso", cookies: "Política de cookies" };

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const { slug } = await params;
  return { title: TITLES[slug] ?? "Documento", alternates: { canonical: `/legal/${slug}` } };
}

export const dynamic = "force-dynamic";

export default async function Page({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  if (!TITLES[slug]) notFound();
  return <LegalDoc slug={slug} />;
}
