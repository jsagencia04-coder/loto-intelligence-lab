import type { Metadata } from "next";

export const metadata: Metadata = { title: "Science Lab — LOTO SCIENCE ENGINE" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
