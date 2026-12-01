"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useApi, useLab } from "@/components/lab/context";
import { EvidenceBadge, OUTCOME_LABEL, pfmt, SciNav } from "@/components/lab/science";
import { Badge, btn, btnGhost, Card, ErrorBox, input, Loading, PageTitle, RequireUser } from "@/components/lab/ui";
import { api } from "@/lib/api";

type Tpl = Record<string, { label: string; params: Record<string, string>; h0: string }>;
type Hyp = { id: string; title: string; statement: string; template_label: string; params: Record<string, unknown>; kind: string; alternative: string;
  null_hypothesis: string; discovery: [number, number]; confirmation: [number | null, number | null]; prospective: boolean; status: string; created_at: string; spec_hash: string; is_public: boolean };
type Exp = { id: string; stage: string; outcome: string; evidence_class: string; evidence_score: number; created_at: string;
  result: { p_value: number; p_adjusted: number; effect: number; estimate: number; null_value: number; n: number; classification_reason: string; synthetic?: { false_positive_rate: number; empirical_p_value: number } };
  ci: { low: number; high: number; of: string }; correction: { family_size: number; p_bh: number; p_bonferroni: number } };

const FEATURES = ["sum", "odd_count", "prime_count", "mult3_count", "mult5_count", "max_consecutive", "consecutive_pairs", "amplitude", "median", "max_gap"];

function NewHypothesis({ onDone }: { onDone: () => void }) {
  const { lottery } = useLab();
  const t = useApi<Tpl>("/science/templates");
  const [form, setForm] = useState({ title: "", statement: "", template: "number_frequency", kind: "exploratoria", alternative: "two-sided",
    number: "7", a: "1", b: "2", numbers: "5,10,15,20,25", feature: "sum", lag: "1", discovery_from: "1", discovery_to: "", confirmation_from: "", confirmation_to: "", prospective: false, is_public: false });
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: string, v: unknown) => setForm((f) => ({ ...f, [k]: v }));
  const params = () => {
    const tpl = form.template;
    if (tpl === "number_frequency" || tpl === "persistence") return { number: Number(form.number) };
    if (tpl === "pair_cooccurrence") return { a: Number(form.a), b: Number(form.b) };
    if (tpl === "group_frequency") return { numbers: form.numbers.split(/[,\s]+/).filter(Boolean).map(Number) };
    if (tpl === "feature_mean") return { feature: form.feature };
    if (tpl === "autocorrelation") return { feature: form.feature, lag: Number(form.lag) };
    return {};
  };
  const submit = async () => {
    setBusy(true); setErr(null);
    try {
      const num = (s: string) => (s ? Number(s) : null);
      await api("/science/hypotheses", { method: "POST", json: { lottery, title: form.title, statement: form.statement, template: form.template, params: params(),
        kind: form.kind, alternative: form.alternative, discovery_from: Number(form.discovery_from || 1), discovery_to: num(form.discovery_to),
        confirmation_from: form.kind === "pre_registrada" && !form.prospective ? num(form.confirmation_from) : null,
        confirmation_to: form.kind === "pre_registrada" && !form.prospective ? num(form.confirmation_to) : null,
        prospective: form.kind === "pre_registrada" && form.prospective, is_public: form.is_public } });
      onDone();
      setForm((f) => ({ ...f, title: "", statement: "" }));
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return (
    <Card title="Registrar hipótese">
      <div className="grid gap-3 md:grid-cols-2">
        <label className="text-xs text-slate-400">Título<input className={`${input} mt-1`} maxLength={160} value={form.title} onChange={(e) => set("title", e.target.value)} /></label>
        <label className="text-xs text-slate-400">Modelo testável
          <select className={`${input} mt-1`} value={form.template} onChange={(e) => set("template", e.target.value)}>
            {t.data && Object.entries(t.data).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </select></label>
        <label className="text-xs text-slate-400 md:col-span-2">Enunciado da hipótese<textarea className={`${input} mt-1 h-16`} maxLength={2000} value={form.statement} onChange={(e) => set("statement", e.target.value)} /></label>
        {(form.template === "number_frequency" || form.template === "persistence") && <label className="text-xs text-slate-400">Dezena<input className={`${input} mt-1`} value={form.number} onChange={(e) => set("number", e.target.value)} /></label>}
        {form.template === "pair_cooccurrence" && <div className="flex gap-2"><label className="text-xs text-slate-400">Dezena A<input className={`${input} mt-1`} value={form.a} onChange={(e) => set("a", e.target.value)} /></label><label className="text-xs text-slate-400">Dezena B<input className={`${input} mt-1`} value={form.b} onChange={(e) => set("b", e.target.value)} /></label></div>}
        {form.template === "group_frequency" && <label className="text-xs text-slate-400">Grupo de dezenas<input className={`${input} mt-1`} value={form.numbers} onChange={(e) => set("numbers", e.target.value)} /></label>}
        {(form.template === "feature_mean" || form.template === "autocorrelation") && <label className="text-xs text-slate-400">Característica
          <select className={`${input} mt-1`} value={form.feature} onChange={(e) => set("feature", e.target.value)}>{FEATURES.map((f) => <option key={f}>{f}</option>)}</select></label>}
        {form.template === "autocorrelation" && <label className="text-xs text-slate-400">Defasagem<input className={`${input} mt-1`} value={form.lag} onChange={(e) => set("lag", e.target.value)} /></label>}
        <label className="text-xs text-slate-400">Alternativa
          <select className={`${input} mt-1`} value={form.alternative} onChange={(e) => set("alternative", e.target.value)}>
            <option value="two-sided">bilateral (diferente)</option><option value="greater">maior que H₀</option><option value="less">menor que H₀</option></select></label>
        <fieldset className="md:col-span-2">
          <legend className="text-xs text-slate-400">Tipo</legend>
          <label className="mr-4 text-sm text-slate-200"><input type="radio" checked={form.kind === "exploratoria"} onChange={() => set("kind", "exploratoria")} /> Exploratória</label>
          <label className="text-sm text-slate-200"><input type="radio" checked={form.kind === "pre_registrada"} onChange={() => set("kind", "pre_registrada")} /> Pré-registrada (descoberta e confirmação em dados disjuntos)</label>
        </fieldset>
        <label className="text-xs text-slate-400">Descoberta: do concurso<input className={`${input} mt-1`} value={form.discovery_from} onChange={(e) => set("discovery_from", e.target.value)} /></label>
        <label className="text-xs text-slate-400">Descoberta: até o concurso (vazio = último)<input className={`${input} mt-1`} value={form.discovery_to} onChange={(e) => set("discovery_to", e.target.value)} /></label>
        {form.kind === "pre_registrada" && (
          <>
            <label className="text-sm text-slate-200 md:col-span-2"><input type="checkbox" checked={form.prospective} onChange={(e) => set("prospective", e.target.checked)} /> Confirmação prospectiva (só concursos sorteados depois do registro)</label>
            {!form.prospective && <>
              <label className="text-xs text-slate-400">Confirmação: do concurso<input className={`${input} mt-1`} value={form.confirmation_from} onChange={(e) => set("confirmation_from", e.target.value)} /></label>
              <label className="text-xs text-slate-400">Confirmação: até o concurso<input className={`${input} mt-1`} value={form.confirmation_to} onChange={(e) => set("confirmation_to", e.target.value)} /></label></>}
          </>
        )}
        <label className="text-sm text-slate-200"><input type="checkbox" checked={form.is_public} onChange={(e) => set("is_public", e.target.checked)} /> Tornar pública</label>
      </div>
      <p className="mt-3 text-xs text-slate-500">Depois de registrada, a especificação não pode ser alterada. Todas as execuções ficam no registro — inclusive as negativas.</p>
      <button className={`${btn} mt-3`} disabled={busy || form.title.length < 4 || form.statement.length < 10} onClick={submit}>{busy ? "Registrando…" : "Registrar e executar"}</button>
      {err && <p role="alert" className="mt-2 text-sm text-rose-300">{err}</p>}
    </Card>
  );
}

function Detail({ id }: { id: string }) {
  const d = useApi<{ hypothesis: Hyp; experiments: Exp[]; pending_tasks: unknown[] }>(`/science/hypotheses/${id}`);
  useEffect(() => { if (!d.data?.pending_tasks.length) return; const t = setInterval(d.reload, 4000); return () => clearInterval(t); }, [d]);
  if (!d.data) return d.loading ? <Loading label="Carregando…" /> : d.error ? <ErrorBox error={d.error} /> : null;
  const h = d.data.hypothesis;
  return (
    <div className="mt-3 space-y-3 rounded-xl border border-white/10 p-4 text-sm">
      <p className="text-xs text-slate-400">H₀: {h.null_hypothesis} · descoberta {h.discovery.join("–")}{h.kind === "pre_registrada" ? ` · confirmação ${h.prospective ? `a partir do ${h.confirmation[0]} (prospectiva)` : h.confirmation.join("–")}` : ""} · hash {h.spec_hash.slice(0, 12)}</p>
      {d.data.pending_tasks.length > 0 && <p className="text-xs text-amber-200">Execução em fila no worker científico…</p>}
      {d.data.experiments.map((e) => (
        <div key={e.id} className="rounded-lg border border-white/5 p-3">
          <div className="flex flex-wrap items-center gap-2"><Badge tone="slate">{e.stage.toUpperCase()}</Badge><EvidenceBadge c={e.evidence_class} score={e.evidence_score} /><span className="text-xs text-slate-400">{OUTCOME_LABEL[e.outcome]}</span>
            <Link className="ml-auto text-xs text-emerald-400 hover:underline" href={`/lab/ciencia/experimentos?id=${e.id}`}>detalhes</Link></div>
          <p className="tnum mt-2 text-xs text-slate-300">n = {e.result.n} · estimativa {e.result.estimate?.toFixed(4)} (H₀: {e.result.null_value?.toFixed?.(4) ?? e.result.null_value}) · IC 95% {e.ci?.low?.toFixed(4)}–{e.ci?.high?.toFixed(4)} · p = {pfmt(e.result.p_value)} · p ajustado = {pfmt(e.result.p_adjusted)} (família {e.correction?.family_size})</p>
          {e.result.synthetic && <p className="text-xs text-slate-500">Dados sintéticos uniformes: taxa de falsos positivos {(e.result.synthetic.false_positive_rate * 100).toFixed(1)}%, p empírico {pfmt(e.result.synthetic.empirical_p_value)}</p>}
          <p className="mt-1 text-xs text-slate-400">{e.result.classification_reason}</p>
        </div>
      ))}
    </div>
  );
}

function Hypotheses() {
  const list = useApi<Hyp[]>("/science/hypotheses");
  const pub = useApi<Hyp[]>("/science/hypotheses?public=true");
  const [open, setOpen] = useState<string | null>(null);
  const row = (h: Hyp) => (
    <li key={h.id} className="rounded-xl border border-white/10 p-3">
      <div className="flex flex-wrap items-center gap-2"><strong className="text-white">{h.title}</strong><Badge tone={h.kind === "pre_registrada" ? "gold" : "slate"}>{h.kind === "pre_registrada" ? "PRÉ-REGISTRADA" : "EXPLORATÓRIA"}</Badge>
        <span className="text-xs text-slate-400">{h.template_label} · status: {h.status}</span>
        <button className={`${btnGhost} ml-auto px-3 py-1 text-xs`} onClick={() => setOpen(open === h.id ? null : h.id)}>{open === h.id ? "Fechar" : "Ver execuções"}</button></div>
      <p className="mt-1 text-xs text-slate-400">{h.statement}</p>
      {open === h.id && <Detail id={h.id} />}
    </li>
  );
  return (
    <div className="space-y-5">
      <NewHypothesis onDone={() => { list.reload(); }} />
      <Card title="Minhas hipóteses">{list.loading ? <Loading /> : <ul className="space-y-2">{list.data?.map(row)}{!list.data?.length && <li className="text-sm text-slate-500">Nenhuma hipótese registrada.</li>}</ul>}</Card>
      {!!pub.data?.length && <Card title="Hipóteses públicas"><ul className="space-y-2">{pub.data.map(row)}</ul></Card>}
    </div>
  );
}

export default function Page() {
  return (
    <>
      <PageTitle title="Laboratório de hipóteses" subtitle="Hipóteses exploratórias e pré-registradas. A descoberta e a confirmação usam concursos diferentes; nada é selecionado depois de ver o resultado." />
      <SciNav />
      <RequireUser><Hypotheses /></RequireUser>
    </>
  );
}
