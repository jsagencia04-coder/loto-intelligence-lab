import type { Metadata } from "next";
import Link from "next/link";
import { PublicShell } from "@/components/PublicShell";
import { FAQ } from "@/lib/site";

export const metadata: Metadata = { title: "Central de ajuda", alternates: { canonical: "/ajuda" } };

const TOPICS = [
  { t: "Conta e acesso", items: [["Esqueci minha senha", "/recuperar-senha"], ["Ativar autenticação em dois fatores", "/lab/seguranca"], ["Histórico de acessos", "/lab/seguranca"]] },
  { t: "Assinatura e pagamentos", items: [["Ver ou trocar meu plano", "/lab/assinatura"], ["Cancelar a assinatura", "/lab/assinatura"], ["Política de cancelamento", "/legal/cancelamento"], ["Política de reembolso", "/legal/reembolso"]] },
  { t: "Privacidade (LGPD)", items: [["Exportar meus dados", "/lab/assinatura"], ["Excluir minha conta", "/lab/assinatura"], ["Política de privacidade", "/privacidade"], ["Política de cookies", "/legal/cookies"]] },
  { t: "Método e dados", items: [["Metodologia", "/metodologia"], ["Metodologia do Science Lab", "/lab/ciencia/metodologia"], ["Transparência", "/transparencia"], ["Auditoria pública", "/lab/auditoria"]] },
];

export default function Page() {
  return (
    <PublicShell>
      <h1 className="font-display text-4xl font-extrabold text-white md:text-5xl">Central de ajuda</h1>
      <p className="mt-4 max-w-2xl text-lg text-slate-300">Atalhos para as tarefas mais comuns e respostas diretas.</p>
      <div className="mt-10 grid gap-5 md:grid-cols-2 lg:grid-cols-4">
        {TOPICS.map((g) => (
          <section key={g.t} className="card p-6">
            <h2 className="font-display text-lg font-bold text-white">{g.t}</h2>
            <ul className="mt-3 space-y-2 text-sm">{g.items.map(([l, h]) => <li key={l}><Link href={h} className="text-emerald-300 hover:underline">{l}</Link></li>)}</ul>
          </section>
        ))}
      </div>
      <h2 className="mt-16 font-display text-2xl font-bold text-white">Perguntas frequentes</h2>
      <div className="mt-6 divide-y divide-white/10 rounded-2xl border border-white/10">
        {FAQ.map((f) => (
          <details key={f.q} className="group p-5"><summary className="cursor-pointer list-none font-medium text-white">{f.q}</summary><p className="mt-3 text-slate-400">{f.a}</p></details>
        ))}
      </div>
      <p className="mt-10 text-sm text-slate-400">Não encontrou? Escreva para o suporte informado no rodapé. Jogo responsável: se o jogo deixou de ser lazer, procure ajuda.</p>
    </PublicShell>
  );
}
