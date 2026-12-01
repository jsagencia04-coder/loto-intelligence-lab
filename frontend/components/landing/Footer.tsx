import Link from "next/link";
import { Logo } from "@/components/Logo";
import { CompanyLine } from "./CompanyLine";

export function Footer() {
  return (
    <footer className="border-t border-white/5 bg-ink-950 pb-24 pt-14 md:pb-10">
      <div className="mx-auto grid max-w-7xl gap-10 px-4 md:grid-cols-4 md:px-6">
        <div className="md:col-span-2">
          <Logo />
          <p className="mt-4 max-w-sm text-sm text-slate-400">
            Laboratório de inteligência estatística aplicada às loterias. Dados oficiais, cálculos verificáveis e transparência matemática.
          </p>
          <p className="mt-4 text-sm font-medium text-gold-soft">Menos palpites. Mais método.</p>
        </div>
        <nav aria-label="Institucional" className="text-sm">
          <p className="mb-3 font-semibold text-white">Plataforma</p>
          <ul className="space-y-2 text-slate-400">
            <li><Link href="/#solucao" className="hover:text-white">Sobre a plataforma</Link></li>
            <li><Link href="/metodologia" className="hover:text-white">Metodologia</Link></li>
            <li><Link href="/transparencia" className="hover:text-white">Transparência</Link></li>
            <li><Link href="/lab/auditoria" className="hover:text-white">Auditoria pública</Link></li>
            <li><Link href="/planos" className="hover:text-white">Planos</Link></li>
            <li><Link href="/ajuda" className="hover:text-white">Ajuda</Link></li>
          </ul>
        </nav>
        <nav aria-label="Legal" className="text-sm">
          <p className="mb-3 font-semibold text-white">Legal</p>
          <ul className="space-y-2 text-slate-400">
            <li><Link href="/termos" className="hover:text-white">Termos de uso</Link></li>
            <li><Link href="/privacidade" className="hover:text-white">Privacidade</Link></li>
            <li><Link href="/legal/cancelamento" className="hover:text-white">Cancelamento</Link></li>
            <li><Link href="/legal/reembolso" className="hover:text-white">Reembolso</Link></li>
            <li><Link href="/legal/cookies" className="hover:text-white">Cookies</Link></li>
            <li><a href={`mailto:${process.env.NEXT_PUBLIC_CONTACT_EMAIL || "contato@example.com"}`} className="hover:text-white">Contato</a></li>
          </ul>
        </nav>
      </div>
      <div className="mx-auto mt-10 max-w-7xl px-4 md:px-6">
        <div className="flex flex-col gap-4 rounded-2xl border border-white/10 p-5 text-xs text-slate-400 md:flex-row md:items-center">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg border-2 border-slate-300 text-sm font-bold text-white" aria-label="Classificação indicativa: 18 anos">18</span>
          <p>
            <strong className="text-slate-200">Jogo responsável.</strong> Proibido para menores de 18 anos. Loterias são jogos de azar: nenhuma análise garante resultados.
            Aposte apenas valores que não comprometam seu orçamento. Se o jogo deixou de ser lazer, procure ajuda, por exemplo os Jogadores Anônimos.
            Esta plataforma não comercializa apostas e não tem vínculo com a CAIXA.
          </p>
        </div>
        <CompanyLine />
      </div>
    </footer>
  );
}
