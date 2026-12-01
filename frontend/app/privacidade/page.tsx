import type { Metadata } from "next";
import { LegalDoc } from "@/components/LegalDoc";

export const metadata: Metadata = { title: "Política de privacidade", alternates: { canonical: "/privacidade" } };
export const dynamic = "force-dynamic";

export default function Page() {
  return <LegalDoc slug="privacidade" />;
}
