import type { Metadata } from "next";
import { Suspense } from "react";
import { PublicShell } from "@/components/PublicShell";
import { Subscribe } from "./Subscribe";

export const metadata: Metadata = { title: "Assinar", alternates: { canonical: "/assinar" }, robots: { index: false } };

export default function Page() {
  return (
    <PublicShell>
      <Suspense><Subscribe /></Suspense>
    </PublicShell>
  );
}
