import { HeroCopy, SiteHeader, StickyCTA } from "@/components/landing/Chrome";
import { DashboardPreview } from "@/components/landing/DashboardPreview";
import { Demo } from "@/components/landing/Demo";
import { Footer } from "@/components/landing/Footer";
import { LeadForm } from "@/components/landing/LeadForm";
import { FAQ, SITE } from "@/lib/site";

const SOLUTIONS = [
  ["Inteligência estatística", "Frequências, intervalos, repetições, pares e trincas, sempre com teste de hipótese e correção para múltiplas comparações.", "M3 3v18h18M7 15l4-4 3 3 5-6"],
  ["Probabilidade exata", "Distribuição hipergeométrica com aritmética racional. Carteiras avaliadas contra todos os 3.268.760 resultados possíveis.", "M4 4h16v16H4zM8 8h8M8 12h8M8 16h5"],
  ["Geração combinatória", "Modo aleatório uniforme, filtros configuráveis e otimização com Google OR-Tools para diversidade entre jogos.", "M5 5h4v4H5zM15 5h4v4h-4zM5 15h4v4H5zM15 15h4v4h-4z"],
  ["Simulação Monte Carlo", "Milhares de sorteios simulados, com intervalos de confiança e validação contra o cálculo exato.", "M12 3a9 9 0 100 18 9 9 0 000-18zM12 7v5l3 3"],
  ["Backtesting", "Validação walk-forward sem vazamento de informação, contra carteiras aleatórias de mesmo custo.", "M4 19h16M6 15l3-3 3 2 6-6"],
  ["Inteligência artificial", "O LOTO AI ANALYST consulta o motor matemático para responder. Ele não estima números nem faz previsões.", "M12 2a7 7 0 017 7c0 3-2 5-3 6v3H8v-3C7 14 5 12 5 9a7 7 0 017-7zM9 21h6"],
  ["Auditoria de estratégias", "Registro pré-sorteio imutável, encadeado por SHA-256, com resultado posterior verificável publicamente.", "M12 2l8 4v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10V6z"],
];

const STEPS = [
  ["01", "Consulte os resultados oficiais", "Concursos importados da CAIXA, com fonte, horário e histórico de alterações."],
  ["02", "Explore os dados históricos", "Frequências e distribuições por período: 10, 50, 100, 500 concursos ou histórico completo."],
  ["03", "Formule suas hipóteses", "Defina a variável, a amostra e o que seria um resultado diferente do acaso."],
  ["04", "Execute testes matemáticos", "Testes adequados, correções para múltiplos testes e comparação com modelos aleatórios."],
  ["05", "Compare estratégias", "Backtesting com orçamento equivalente e registro reprodutível por seed."],
  ["06", "Consulte os resultados e limitações", "Cada análise mostra método, fórmula, amostra, período, resultado e limitações."],
];

const DIFFS = [
  ["Fórmulas documentadas", "Cada número mostra a fórmula que o gerou."],
  ["Resultados reproduzíveis", "Seeds e parâmetros registrados permitem repetir qualquer experimento."],
  ["Estratégias pré-registradas", "Carteiras registradas antes do sorteio, sem edição retroativa."],
  ["Comparação com modelos aleatórios", "Toda estratégia é confrontada com o acaso de mesmo custo."],
  ["Histórico auditável", "Cadeia de hashes SHA-256 verificável por qualquer pessoa."],
  ["IA conectada ao motor matemático", "Respostas fundamentadas em funções reais do servidor."],
];

function Section({ id, eyebrow, title, children, className = "" }: { id?: string; eyebrow?: string; title: string; children: React.ReactNode; className?: string }) {
  return (
    <section id={id} className={`scroll-mt-20 py-20 md:py-28 ${className}`} aria-labelledby={id ? `${id}-t` : undefined}>
      <div className="mx-auto max-w-7xl px-4 md:px-6">
        {eyebrow && <p className="mb-3 text-xs font-semibold tracking-[0.25em] text-emerald-400">{eyebrow}</p>}
        <h2 id={id ? `${id}-t` : undefined} className="max-w-3xl text-3xl font-semibold tracking-tight text-white md:text-4xl">{title}</h2>
        {children}
      </div>
    </section>
  );
}

const jsonLd = {
  "@context": "https://schema.org",
  "@graph": [
    { "@type": "Organization", name: SITE.name, url: SITE.url, slogan: SITE.tagline },
    { "@type": "WebSite", name: SITE.name, url: SITE.url, inLanguage: "pt-BR" },
    { "@type": "SoftwareApplication", name: SITE.name, applicationCategory: "EducationalApplication", operatingSystem: "Web", description: SITE.description },
    {
      "@type": "FAQPage",
      mainEntity: FAQ.map((f) => ({ "@type": "Question", name: f.q, acceptedAnswer: { "@type": "Answer", text: f.a } })),
    },
  ],
};

export default function Home() {
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd).replace(/</g, "\\u003c") }} />
      <SiteHeader />
      <main id="conteudo">
        {/* 1 — HERO */}
        <section className="grid-bg relative overflow-hidden">
          <div className="pointer-events-none absolute -top-40 left-1/2 h-[520px] w-[900px] -translate-x-1/2 rounded-full bg-emerald-500/10 blur-3xl" />
          <div className="relative mx-auto grid max-w-7xl items-center gap-12 px-4 pb-20 pt-16 md:px-6 lg:grid-cols-[1.05fr_1fr] lg:pb-28 lg:pt-24">
            <div>
              <span className="fade-up inline-flex items-center gap-2 rounded-full border border-gold/40 bg-gold/10 px-3 py-1 text-[11px] font-semibold tracking-[0.2em] text-gold-soft">
                <span className="h-1.5 w-1.5 rounded-full bg-gold" /> INTELIGÊNCIA ESTATÍSTICA APLICADA ÀS LOTERIAS
              </span>
              <HeroCopy />
              <p className="mt-6 text-sm text-slate-400">Estatística real. Cálculos verificáveis. Transparência matemática.</p>
            </div>
            <DashboardPreview />
          </div>
        </section>

        {/* 2 — PROBLEMA */}
        <Section title="Gerar números é fácil. Entender os dados é outra história.">
          <p className="mt-5 max-w-3xl text-lg text-slate-300">
            Existem muitos geradores de combinações. Mas poucos oferecem ferramentas para investigar hipóteses, testar estratégias, comparar resultados e compreender matematicamente as probabilidades.
          </p>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {["Palpites sem fundamentação.", "Estatísticas sem validação.", "Estratégias sem testes.", "Resultados sem rastreabilidade."].map((t) => (
              <div key={t} className="card p-5">
                <span className="mb-4 grid h-9 w-9 place-items-center rounded-lg bg-rose-500/10 text-rose-300" aria-hidden="true">✕</span>
                <p className="font-medium text-white">{t}</p>
              </div>
            ))}
          </div>
        </Section>

        {/* 3 — SOLUÇÃO */}
        <Section id="solucao" eyebrow="SOLUÇÃO" title="Conheça um novo laboratório de inteligência estatística." className="bg-navy-950/40">
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {SOLUTIONS.map(([t, d, icon], i) => (
              <article key={t} className={`card p-6 ${i === 6 ? "lg:col-span-2" : ""}`}>
                <svg viewBox="0 0 24 24" className="mb-4 h-7 w-7 text-emerald-400" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d={icon} /></svg>
                <h3 className="font-semibold text-white"><span className="mr-2 text-gold">{i + 1}.</span>{t}</h3>
                <p className="mt-2 text-sm text-slate-400">{d}</p>
              </article>
            ))}
          </div>
        </Section>

        {/* 4 — COMO FUNCIONA */}
        <Section id="como-funciona" eyebrow="COMO FUNCIONA" title="Da informação à análise. Da hipótese à evidência.">
          <ol className="mt-12 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {STEPS.map(([n, t, d]) => (
              <li key={n} className="card relative p-6">
                <span className="font-mono text-3xl font-semibold text-emerald-400/80">{n}</span>
                <h3 className="mt-3 font-semibold text-white">{t}</h3>
                <p className="mt-2 text-sm text-slate-400">{d}</p>
              </li>
            ))}
          </ol>
        </Section>

        {/* 5 — DIFERENCIAIS */}
        <Section eyebrow="DIFERENCIAIS" title="Não queremos que você acredite. Queremos que consiga verificar." className="bg-navy-950/40">
          <div className="mt-10 grid gap-px overflow-hidden rounded-2xl border border-white/10 bg-white/10 sm:grid-cols-2 lg:grid-cols-3">
            {DIFFS.map(([t, d]) => (
              <div key={t} className="bg-navy-900 p-6">
                <p className="flex items-center gap-2 font-semibold text-white"><span className="text-emerald-400" aria-hidden="true">✓</span>{t}</p>
                <p className="mt-2 text-sm text-slate-400">{d}</p>
              </div>
            ))}
          </div>
        </Section>

        {/* 6 — DEMONSTRAÇÃO */}
        <Section id="demonstracao" eyebrow="DEMONSTRAÇÃO" title="Experimente o método com dados de exemplo.">
          <p className="mt-4 max-w-3xl text-slate-400">
            Esta demonstração usa sorteios uniformes gerados no seu navegador para mostrar como o laboratório funciona. No laboratório, todas as análises usam resultados oficiais importados da CAIXA.
          </p>
          <div className="mt-8"><Demo /></div>
        </Section>

        {/* 7 — TRANSPARÊNCIA */}
        <section id="transparencia" className="scroll-mt-20 border-y border-gold/20 bg-gradient-to-b from-navy-950 to-navy-900 py-20 md:py-28">
          <div className="mx-auto max-w-4xl px-4 text-center md:px-6">
            <p className="mb-3 text-xs font-semibold tracking-[0.25em] text-gold">TRANSPARÊNCIA</p>
            <h2 className="text-3xl font-semibold tracking-tight text-white md:text-4xl">A tecnologia não elimina o acaso. Ela ajuda você a compreendê-lo.</h2>
            <p className="mx-auto mt-6 max-w-2xl text-lg text-slate-300">
              Os sorteios são eventos aleatórios. Nenhum algoritmo pode garantir resultados futuros. Nosso compromisso é oferecer análises matemáticas transparentes, ferramentas de experimentação e informações verificáveis.
            </p>
          </div>
        </section>

        {/* 8 — FAQ */}
        <Section id="faq" eyebrow="PERGUNTAS FREQUENTES" title="Respostas diretas.">
          <div className="mt-10 divide-y divide-white/10 rounded-2xl border border-white/10">
            {FAQ.map((f) => (
              <details key={f.q} className="group p-5 open:bg-white/[.02]">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium text-white">
                  {f.q}
                  <span className="text-emerald-400 transition group-open:rotate-45" aria-hidden="true">+</span>
                </summary>
                <p className="mt-3 text-slate-400">{f.a}</p>
              </details>
            ))}
          </div>
        </Section>

        {/* 9 — CONVERSÃO */}
        <section id="cadastro" className="scroll-mt-20 pb-24 pt-8 md:pb-32">
          <div className="mx-auto grid max-w-7xl items-center gap-10 px-4 md:px-6 lg:grid-cols-2">
            <div>
              <h2 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">Sua próxima análise começa com dados.</h2>
              <p className="mt-5 max-w-lg text-lg text-slate-300">Conheça uma nova maneira de estudar as loterias: com estatística, tecnologia e transparência.</p>
            </div>
            <LeadForm />
          </div>
        </section>
      </main>
      {/* 10 — RODAPÉ */}
      <Footer />
      <StickyCTA />
    </>
  );
}
