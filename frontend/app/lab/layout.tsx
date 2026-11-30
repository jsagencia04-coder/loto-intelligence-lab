import type { Metadata } from "next";
import { LabShell } from "@/components/lab/LabShell";

export const metadata: Metadata = {
  title: "Laboratório",
  description: "Dashboard do LOTO INTELLIGENCE LAB: estatística, probabilidade exata, gerador, simulador, hipóteses, backtesting e auditoria.",
};

export default function LabLayout({ children }: { children: React.ReactNode }) {
  return <LabShell>{children}</LabShell>;
}
