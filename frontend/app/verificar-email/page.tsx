"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { PublicShell } from "@/components/PublicShell";
import { api } from "@/lib/api";

function Verify() {
  const token = useSearchParams().get("token") || "";
  const [st, setSt] = useState<"busy" | "ok" | "err">("busy");
  const [msg, setMsg] = useState("");
  const once = useRef(false);
  useEffect(() => {
    if (once.current) return;
    once.current = true;
    api("/auth/verify-email", { method: "POST", json: { token } }).then(() => setSt("ok")).catch((e) => { setSt("err"); setMsg(e.message); });
  }, [token]);
  return (
    <div className="card p-8 text-center">
      {st === "busy" && <p className="text-slate-300">Confirmando seu e-mail…</p>}
      {st === "ok" && (<><h1 className="font-display text-3xl font-extrabold text-white">E-mail confirmado ✓</h1>
        <p className="mt-3 text-slate-300">Tudo certo. Agora você pode escolher seu plano.</p>
        <Link href="/assinar" className="btn-primary mt-6">Continuar para os planos</Link></>)}
      {st === "err" && (<><h1 className="font-display text-2xl font-bold text-white">Não foi possível confirmar</h1>
        <p className="mt-3 text-rose-300">{msg}</p><Link href="/assinar" className="btn-ghost mt-6">Pedir um novo link</Link></>)}
    </div>
  );
}

export default function Page() {
  return <PublicShell narrow><Suspense><Verify /></Suspense></PublicShell>;
}
