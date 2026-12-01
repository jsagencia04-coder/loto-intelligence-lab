import type { Metadata } from "next";
import { LegalDoc } from "@/components/LegalDoc";

export const metadata: Metadata = { title: "Termos de uso", alternates: { canonical: "/termos" } };
export const dynamic = "force-dynamic";

export default function Page() {
  return <LegalDoc slug="termos" />;
}
