"use client";

import { useRef, useState } from "react";
import { Badge, btn, Card, input, PageTitle, RequireUser } from "@/components/lab/ui";
import { api } from "@/lib/api";

type Msg = { role: "user" | "assistant"; text: string; tools?: { name: string; ok: boolean; error?: string }[]; grounded?: boolean };
type Resp = { answer: string; tool_calls: { name: string; ok: boolean; error?: string }[]; grounded: boolean; model: string; disclaimer: string };

const EXAMPLES = [
  "Analise os últimos 500 concursos.",
  "Compare os últimos 100 concursos com o histórico completo.",
  "Teste a estratégia de dezenas mais frequentes contra combinações aleatórias.",
  "Monte uma carteira de 20 jogos com orçamento de R$ 70.",
  "Explique a cobertura matemática de uma carteira de 10 jogos aleatórios.",
  "Quais hipóteses sobre pares e ímpares apresentam evidência fora da amostra?",
];

export default function Analyst() {
  return (
    <>
      <PageTitle title="LOTO AI ANALYST" subtitle="Assistente conectado ao motor matemático. Cada número da resposta vem de uma função executada pelo backend." />
      <RequireUser><Chat /></RequireUser>
    </>
  );
}

function Chat() {
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<{ message: string; code?: string } | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  async function send(q: string) {
    if (!q.trim() || busy) return;
    const history = msgs.map((m) => ({ role: m.role, text: m.text })).slice(-10);
    setMsgs((m) => [...m, { role: "user", text: q }]);
    setText(""); setBusy(true); setErr(null);
    try {
      const r = await api<Resp>("/ai/chat", { method: "POST", json: { message: q, history } });
      setMsgs((m) => [...m, { role: "assistant", text: r.answer, tools: r.tool_calls, grounded: r.grounded }]);
    } catch (e) {
      const ex = e as { message: string; code?: string };
      setErr({ message: ex.message, code: ex.code });
    } finally {
      setBusy(false);
      setTimeout(() => endRef.current?.scrollIntoView({ behavior: "smooth" }), 50);
    }
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_300px]">
      <Card className="flex min-h-[60vh] flex-col">
        <div className="flex-1 space-y-4 overflow-y-auto" aria-live="polite">
          {msgs.length === 0 && <p className="text-sm text-slate-400">Faça uma pergunta ou escolha um exemplo ao lado.</p>}
          {msgs.map((m, i) => (
            <div key={i} className={m.role === "user" ? "ml-auto max-w-[85%] rounded-2xl rounded-br-md bg-emerald-500/15 px-4 py-3 text-sm text-emerald-50" : "max-w-[95%]"}>
              {m.role === "assistant" ? (
                <div className="rounded-2xl rounded-bl-md border border-white/10 bg-navy-950/50 px-4 py-3">
                  <div className="whitespace-pre-wrap text-sm leading-relaxed text-slate-100">{m.text}</div>
                  {m.tools && m.tools.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-1.5 border-t border-white/5 pt-2">
                      {m.tools.map((t, j) => <Badge key={j} tone={t.ok ? "emerald" : "rose"}>ƒ {t.name}</Badge>)}
                    </div>
                  )}
                  {m.grounded === false && <p className="mt-2 text-[11px] text-amber-300">Resposta sem consulta a ferramentas: não contém dados calculados.</p>}
                </div>
              ) : m.text}
            </div>
          ))}
          {busy && <p className="text-sm text-slate-400">Consultando o motor matemático…</p>}
          {err && (
            <div role="alert" className={`rounded-xl border p-4 text-sm ${err.code === "ai_unavailable" ? "border-amber-400/30 bg-amber-400/5 text-amber-100" : "border-rose-500/30 bg-rose-500/10 text-rose-200"}`}>
              {err.code === "ai_unavailable" ? <><strong>Assistente indisponível.</strong> {err.message} O administrador precisa definir ANTHROPIC_API_KEY no servidor.</> : err.message}
            </div>
          )}
          <div ref={endRef} />
        </div>
        <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); send(text); }}>
          <input className={input} value={text} onChange={(e) => setText(e.target.value)} placeholder="Pergunte sobre dados, probabilidades ou estratégias…" maxLength={4000} aria-label="Mensagem" />
          <button className={btn} disabled={busy || !text.trim()}>Enviar</button>
        </form>
      </Card>
      <Card title="Exemplos">
        <ul className="space-y-2">
          {EXAMPLES.map((q) => <li key={q}><button onClick={() => send(q)} className="w-full rounded-lg border border-white/10 p-2.5 text-left text-sm text-slate-300 hover:bg-white/5">{q}</button></li>)}
        </ul>
        <p className="mt-4 text-[11px] text-slate-500">A IA não prevê resultados, não estima probabilidades e não garante ganhos.</p>
      </Card>
    </div>
  );
}
