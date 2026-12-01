"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

type C = { company: Record<string, string>; configured: boolean };

/** Dados da empresa vêm da configuração administrativa — nunca são inventados. */
export function CompanyLine() {
  const [c, setC] = useState<C | null>(null);
  useEffect(() => {
    api<C>("/public/company").then(setC).catch(() => {});
  }, []);
  const co = c?.company || {};
  return (
    <p className="mt-6 text-xs text-slate-600">
      © {new Date().getFullYear()} LOTO INTELLIGENCE LAB
      {c?.configured ? ` · ${co.legal_name} · CNPJ ${co.cnpj}${co.address ? ` · ${co.address}` : ""}` : " · dados da empresa em configuração"}
      {co.support_email ? <> · <a className="underline" href={`mailto:${co.support_email}`}>{co.support_email}</a></> : null}
    </p>
  );
}
