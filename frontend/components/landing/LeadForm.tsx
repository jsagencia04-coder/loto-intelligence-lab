"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { track } from "@/lib/experiments";
import { LOTTERIES } from "@/lib/site";

type State = { kind: "idle" | "sending" | "ok" | "error"; message?: string };

export function LeadForm() {
  const [s, setS] = useState<State>({ kind: "idle" });
  const [errors, setErrors] = useState<Record<string, string>>({});

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const body = {
      name: String(f.get("name") || "").trim(),
      email: String(f.get("email") || "").trim(),
      lottery_interest: String(f.get("lottery_interest") || ""),
      consent: f.get("consent") === "on",
      website: String(f.get("website") || "") || undefined,
    };
    const errs: Record<string, string> = {};
    if (body.name.length < 2) errs.name = "Informe seu nome.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(body.email)) errs.email = "Informe um e-mail válido.";
    if (!body.lottery_interest) errs.lottery_interest = "Escolha uma modalidade.";
    if (!body.consent) errs.consent = "É necessário autorizar o tratamento dos dados.";
    setErrors(errs);
    if (Object.keys(errs).length) return;
    setS({ kind: "sending" });
    try {
      const r = await api<{ message: string }>("/leads", { method: "POST", json: body });
      setS({ kind: "ok", message: r.message });
      track("hero_cta", localStorage.getItem("lil_ab_hero_cta") || "A", "conversion");
      e.currentTarget?.reset();
    } catch (err) {
      setS({ kind: "error", message: err instanceof Error ? err.message : "Não foi possível enviar. Tente novamente." });
    }
  }

  if (s.kind === "ok") {
    return (
      <div role="status" className="card p-6 text-center">
        <div className="mx-auto mb-3 grid h-12 w-12 place-items-center rounded-full bg-emerald-500/15 text-2xl text-emerald-400">✓</div>
        <p className="font-semibold text-white">Cadastro recebido</p>
        <p className="mt-1 text-sm text-slate-400">{s.message}</p>
      </div>
    );
  }

  const field = "mt-1 w-full rounded-xl border bg-navy-950/70 px-3.5 py-2.5 text-white placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none";
  return (
    <form onSubmit={submit} noValidate className="card space-y-4 p-6" aria-describedby="lead-help">
      <div>
        <label htmlFor="name" className="text-sm text-slate-300">Nome</label>
        <input id="name" name="name" autoComplete="name" maxLength={120} className={`${field} ${errors.name ? "border-rose-500" : "border-white/10"}`} aria-invalid={!!errors.name} aria-describedby={errors.name ? "name-err" : undefined} />
        {errors.name && <p id="name-err" className="mt-1 text-xs text-rose-400">{errors.name}</p>}
      </div>
      <div>
        <label htmlFor="email" className="text-sm text-slate-300">E-mail</label>
        <input id="email" name="email" type="email" autoComplete="email" maxLength={254} className={`${field} ${errors.email ? "border-rose-500" : "border-white/10"}`} aria-invalid={!!errors.email} aria-describedby={errors.email ? "email-err" : undefined} />
        {errors.email && <p id="email-err" className="mt-1 text-xs text-rose-400">{errors.email}</p>}
      </div>
      <div>
        <label htmlFor="lottery_interest" className="text-sm text-slate-300">Modalidade de interesse</label>
        <select id="lottery_interest" name="lottery_interest" defaultValue="lotofacil" className={`${field} border-white/10`}>
          {LOTTERIES.map((l) => (
            <option key={l.slug} value={l.slug}>{l.name}{l.available ? "" : " (em breve)"}</option>
          ))}
        </select>
      </div>
      {/* honeypot anti-spam, invisível para pessoas */}
      <div aria-hidden="true" className="absolute -left-[9999px]">
        <label>Site<input name="website" tabIndex={-1} autoComplete="off" /></label>
      </div>
      <div>
        <label className="flex items-start gap-3 text-sm text-slate-300">
          <input type="checkbox" name="consent" className="mt-1 h-4 w-4 accent-emerald-500" aria-invalid={!!errors.consent} />
          <span>
            Autorizo o LOTO INTELLIGENCE LAB a tratar meu nome e e-mail para enviar novidades sobre a plataforma, conforme a{" "}
            <Link href="/privacidade" className="text-emerald-400 underline underline-offset-2">Política de Privacidade</Link> (LGPD). Posso pedir a exclusão a qualquer momento.
          </span>
        </label>
        {errors.consent && <p className="mt-1 text-xs text-rose-400">{errors.consent}</p>}
      </div>
      <button type="submit" disabled={s.kind === "sending"} className="w-full rounded-xl bg-emerald-500 py-3 font-semibold tracking-wide text-navy-950 transition hover:bg-emerald-400 disabled:opacity-60">
        {s.kind === "sending" ? "Enviando…" : "QUERO CONHECER O LOTO INTELLIGENCE LAB"}
      </button>
      {s.kind === "error" && <p role="alert" className="text-sm text-rose-400">{s.message}</p>}
      <p id="lead-help" className="text-xs text-slate-500">Somente maiores de 18 anos. Não enviamos palpites nem promessas de ganho.</p>
    </form>
  );
}
