import Link from "next/link";
import { HeroCopy, SiteHeader, StickyCTA } from "@/components/landing/Chrome";
import { Demo } from "@/components/landing/Demo";
import { Footer } from "@/components/landing/Footer";
import { HeroVisual } from "@/components/landing/HeroVisual";
import { LeadForm } from "@/components/landing/LeadForm";
import { LiveMetrics } from "@/components/landing/LiveMetrics";
import { Pricing } from "@/components/landing/Pricing";
import { Screens } from "@/components/landing/Screens";
import { ViewTracker } from "@/components/landing/ViewTracker";
import { FAQ, SITE } from "@/lib/site";

const MODULES = [
  { tag: "LOTO DATA", color: "text-emerald-300", ring: "from-emerald-500/30", title: "7 loterias, sempre atualizadas",
    items: ["Lotofácil, Mega-Sena, Quina, Dupla Sena, Lotomania, Timemania e Dia de Sorte", "Atualização automática a cada 30 minutos", "Conferência automática dos seus jogos", "Notificações a cada novo resultado"] },
  { tag: "LOTO MATH", color: "text-sky-300", ring: "from-sky-400/30", title: "Probabilidade exata",
    items: ["Hipergeométrica com aritmética racional", "Probabilidades exatas em todas as modalidades", "Gerador combinatório com filtros", "Simulação Monte Carlo com IC"] },
  { tag: "LOTO SCIENCE", color: "text-violet-300", ring: "from-violet-500/30", title: "Hipóteses contra o acaso",
    items: ["DNA estatístico de cada concurso", "Monitor de aleatoriedade com FDR", "Arena de modelos fora da amostra", "Hipóteses pré-registradas e imutáveis"] },
  { tag: "LOTO AI", color: "text-amber-200", ring: "from-amber-400/30", title: "IA que consulta o motor",
    items: ["Respostas baseadas em funções reais", "Não inventa números nem prevê sorteios", "Explica método e limitações", "Custos e limites transparentes"] },
];

const STEPS = [
  ["01", "Importamos e validamos", "Concursos com fonte classificada, cadeia de revisões e verificação de integridade."],
  ["02", "Você explora", "Frequências, intervalos, distribuições e DNA de cada concurso por período."],
  ["03", "Formula uma hipótese", "Antes de ver o resultado: variável, janela, critério e o que contaria como evidência."],
  ["04", "O motor testa", "Testes exatos ou por permutação, correção para múltiplas comparações e comparação com o modelo uniforme."],
  ["05", "Compara estratégias", "Backtesting walk-forward contra carteiras aleatórias de mesmo custo."],
  ["06", "Registra e audita", "Tudo fica registrado em cadeia SHA-256 — inclusive quando a hipótese falha."],
];

const SCIENCE = [
  ["Índice de evidência 0–100", "Nove critérios explícitos: tamanho da amostra, correção de múltiplos testes, replicação fora da amostra, estabilidade, tamanho de efeito."],
  ["Calibração publicada", "Protocolo de 1.000 réplicas sintéticas: a taxa de falsos positivos de cada teste é medida, não presumida."],
  ["Sinais tratados com cautela", "Um desvio estatístico vira \"sinal que exige investigação adicional\" — nunca previsão, nunca acusação."],
  ["Fracassos também ficam", "Hipóteses rejeitadas permanecem no registro público. Não existe edição retroativa."],
];

const DIFFS = [
  ["Sem previsões", "Nenhuma tela promete acerto. A probabilidade de cada combinação é a mesma — e mostramos a conta."],
  ["Sem números estáticos", "As métricas desta página vêm do banco de dados no momento da sua visita."],
  ["Sem depoimentos inventados", "Preferimos mostrar telas reais, fórmulas e testes automatizados."],
  ["Sem dados de cartão", "O pagamento acontece no intermediador; a plataforma nunca vê o número do cartão."],
  ["Cancelamento em 2 cliques", "Online, sem ligação, com acesso até o fim do período pago."],
  ["Seus dados são seus", "Exportação completa e exclusão de conta pela própria área do assinante (LGPD)."],
];

function Section({ id, n, eyebrow, title, lead, children, className = "" }: {
  id?: string; n: string; eyebrow: string; title: string; lead?: string; children?: React.ReactNode; className?: string;
}) {
  return (
    <section id={id} className={`scroll-mt-20 py-20 md:py-28 ${className}`} aria-labelledby={`s${n}`}>
      <div className="mx-auto max-w-7xl px-4 md:px-6">
        <p className="mb-3 flex items-center gap-3 text-xs font-bold tracking-[0.25em] text-emerald-400">
          <span className="font-mono text-slate-500">{n}</span>{eyebrow}
        </p>
        <h2 id={`s${n}`} className="max-w-3xl font-display text-3xl font-extrabold text-white md:text-5xl">{title}</h2>
        {lead && <p className="mt-5 max-w-3xl text-lg text-slate-300">{lead}</p>}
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
    { "@type": "SoftwareApplication", name: SITE.name, applicationCategory: "EducationalApplication", operatingSystem: "Web", description: SITE.description,
      offers: { "@type": "AggregateOffer", priceCurrency: "BRL", url: `${SITE.url}/planos` } },
    { "@type": "FAQPage", mainEntity: FAQ.map((f) => ({ "@type": "Question", name: f.q, acceptedAnswer: { "@type": "Answer", text: f.a } })) },
  ],
};

export default function Home() {
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd).replace(/</g, "\\u003c") }} />
      <ViewTracker name="landing_view" />
      <SiteHeader />
      <main id="conteudo">
        {/* 01 — HERO */}
        <section className="grid-bg relative overflow-hidden" aria-label="Apresentação">
          <div className="pointer-events-none absolute -top-48 left-1/3 h-[560px] w-[1000px] -translate-x-1/2 rounded-full bg-[radial-gradient(circle,rgba(121,92,255,.16),transparent_60%)] blur-2xl" />
          <div className="relative mx-auto grid max-w-7xl items-center gap-10 px-4 pb-16 pt-14 md:px-6 lg:grid-cols-[1.1fr_1fr] lg:pb-24 lg:pt-20">
            <div>
              <span className="fade-up inline-flex items-center gap-2 rounded-full border border-gold/40 bg-gold/10 px-3 py-1 text-[11px] font-bold tracking-[0.2em] text-gold-soft">
                <span className="h-1.5 w-1.5 rounded-full bg-gold" /> CIÊNCIA DE DADOS APLICADA ÀS LOTERIAS
              </span>
              <HeroCopy />
              <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-400">
                <li>✓ Cálculos verificáveis</li><li>✓ Cancelamento online</li><li>✓ Sem promessas de ganho</li>
              </ul>
            </div>
            <div className="flex justify-center"><HeroVisual /></div>
          </div>
        </section>

        {/* 02 — MÉTRICAS REAIS */}
        <section className="border-y border-white/5 bg-ink-900/60 py-10" aria-label="Métricas da base de dados">
          <div className="mx-auto max-w-7xl px-4 md:px-6">
            <p className="mb-4 text-xs font-bold tracking-[0.25em] text-slate-500"><span className="font-mono">02</span> &nbsp;A BASE AGORA, AO VIVO</p>
            <LiveMetrics />
          </div>
        </section>

        {/* 03 — PROBLEMA */}
        <Section n="03" eyebrow="O PROBLEMA" title="Gerar números é fácil. Saber o que eles significam, não."
          lead="A maioria das ferramentas vende palpites com aparência de ciência: estatísticas sem teste, padrões sem correção para o acaso, estratégias que nunca foram confrontadas com uma escolha aleatória.">
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[["Palpites sem fundamento", "“Dezenas quentes” não têm memória."], ["Estatística sem validação", "Com centenas de testes, algo sempre parece significativo."],
              ["Estratégia sem controle", "Sem comparar com o acaso, qualquer método parece bom."], ["Resultado sem rastro", "Ninguém registra as previsões que falharam."]].map(([t, d]) => (
              <div key={t} className="card p-6">
                <span className="mb-4 grid h-9 w-9 place-items-center rounded-lg bg-rose-500/10 text-rose-300" aria-hidden="true">✕</span>
                <p className="font-semibold text-white">{t}</p>
                <p className="mt-1 text-sm text-slate-400">{d}</p>
              </div>
            ))}
          </div>
        </Section>

        {/* 04 — PLATAFORMA */}
        <Section id="plataforma" n="04" eyebrow="A PLATAFORMA" title="Quatro módulos. Um método." className="bg-ink-900/40">
          <div className="mt-12 grid gap-5 md:grid-cols-2 lg:grid-cols-4">
            {MODULES.map((m) => (
              <article key={m.tag} className={`card relative overflow-hidden bg-gradient-to-b ${m.ring} to-transparent p-6`}>
                <p className={`font-mono text-xs font-bold tracking-[0.2em] ${m.color}`}>{m.tag}</p>
                <h3 className="mt-3 font-display text-xl font-bold text-white">{m.title}</h3>
                <ul className="mt-4 space-y-2 text-sm text-slate-300">{m.items.map((i) => <li key={i} className="flex gap-2"><span className="text-emerald-400">•</span>{i}</li>)}</ul>
              </article>
            ))}
          </div>
        </Section>

        {/* 05 — COMO FUNCIONA */}
        <Section id="como-funciona" n="05" eyebrow="COMO FUNCIONA" title="Da informação à evidência, em seis passos.">
          <ol className="mt-12 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {STEPS.map(([n, t, d]) => (
              <li key={n} className="card p-6">
                <span className="font-mono text-3xl font-bold text-emerald-400/80">{n}</span>
                <h3 className="mt-3 font-display text-lg font-bold text-white">{t}</h3>
                <p className="mt-2 text-sm text-slate-400">{d}</p>
              </li>
            ))}
          </ol>
        </Section>

        {/* 06 — SCIENCE LAB */}
        <Section id="science" n="06" eyebrow="LOTO SCIENCE ENGINE" title="Um laboratório que sabe dizer “não há evidência”." className="bg-gradient-to-b from-violet-500/[.06] to-transparent"
          lead="O Science Lab trata cada padrão como hipótese. Ele mede, corrige para múltiplos testes, confirma fora da amostra e publica o resultado — favorável ou não.">
          <div className="mt-12 grid gap-5 md:grid-cols-2">
            {SCIENCE.map(([t, d]) => (
              <div key={t} className="glass rounded-2xl p-6">
                <h3 className="font-display text-lg font-bold text-white">{t}</h3>
                <p className="mt-2 text-sm text-slate-300">{d}</p>
              </div>
            ))}
          </div>
          <Link href="/lab/ciencia/metodologia" className="btn-ghost mt-8">Ler a metodologia completa</Link>
        </Section>

        {/* 07 — DEMONSTRAÇÃO */}
        <Section id="demonstracao" n="07" eyebrow="DEMONSTRAÇÃO" title="Experimente agora, sem cadastro."
          lead="Os gráficos abaixo usam sorteios simulados no seu navegador (identificados como tal). No laboratório, tudo roda sobre os resultados oficiais.">
          <div className="mt-8"><Demo /></div>
          <p className="mt-4 text-sm text-slate-400">Também sem cadastro: <Link href="/lab/resultados" className="text-emerald-300 underline">último resultado</Link>, <Link href="/lab/probabilidade" className="text-emerald-300 underline">probabilidade de uma aposta</Link> e <Link href="/transparencia" className="text-emerald-300 underline">transparência</Link>.</p>
        </Section>

        {/* 08 — TELAS REAIS */}
        <Section n="08" eyebrow="POR DENTRO" title="Telas reais, não maquetes." className="bg-ink-900/40">
          <Screens />
        </Section>

        {/* 09 — COMPROMISSOS */}
        <Section id="transparencia" n="09" eyebrow="COMPROMISSOS" title="Não queremos que você acredite. Queremos que verifique.">
          <div className="mt-10 grid gap-px overflow-hidden rounded-2xl border border-white/10 bg-white/10 sm:grid-cols-2 lg:grid-cols-3">
            {DIFFS.map(([t, d]) => (
              <div key={t} className="bg-ink-950 p-6">
                <p className="flex items-center gap-2 font-semibold text-white"><span className="text-emerald-400" aria-hidden="true">✓</span>{t}</p>
                <p className="mt-2 text-sm text-slate-400">{d}</p>
              </div>
            ))}
          </div>
        </Section>

        {/* 10/11 — PLANOS + COMPARATIVO */}
        <Section id="planos" n="10" eyebrow="PLANOS" title="Escolha o nível de profundidade." className="bg-gradient-to-b from-ink-900/60 to-transparent"
          lead="Todos os planos usam a mesma base oficial e o mesmo rigor. A diferença está nas ferramentas e nos limites de processamento.">
          <Pricing />
          <p className="mt-3 text-center text-xs font-mono text-slate-500">11 · COMPARATIVO COMPLETO ACIMA</p>
        </Section>

        {/* 12 — FAQ */}
        <Section id="faq" n="12" eyebrow="PERGUNTAS FREQUENTES" title="Respostas diretas.">
          <div className="mt-10 divide-y divide-white/10 rounded-2xl border border-white/10">
            {FAQ.map((f) => (
              <details key={f.q} className="group p-5 open:bg-white/[.02]">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium text-white">
                  {f.q}<span className="text-emerald-400 transition group-open:rotate-45" aria-hidden="true">+</span>
                </summary>
                <p className="mt-3 text-slate-400">{f.a}</p>
              </details>
            ))}
          </div>
          <Link href="/ajuda" className="mt-6 inline-block text-sm text-emerald-300 underline">Central de ajuda completa</Link>
        </Section>

        {/* 13 — CTA FINAL */}
        <section id="cadastro" className="scroll-mt-20 pb-24 pt-8 md:pb-32" aria-labelledby="s13">
          <div className="mx-auto max-w-7xl px-4 md:px-6">
            <div className="glass grid items-center gap-10 rounded-3xl p-8 md:p-12 lg:grid-cols-2">
              <div>
                <p className="mb-3 text-xs font-bold tracking-[0.25em] text-emerald-400"><span className="font-mono text-slate-500">13</span> &nbsp;COMECE</p>
                <h2 id="s13" className="font-display text-3xl font-extrabold text-white md:text-5xl">Menos palpites. Mais método.</h2>
                <p className="mt-5 max-w-lg text-lg text-slate-300">Crie sua conta, escolha um plano e tenha o laboratório completo. Cancele quando quiser.</p>
                <div className="mt-8 flex flex-col gap-3 sm:flex-row">
                  <Link href="/assinar" className="btn-primary">Criar minha conta</Link>
                  <Link href="/planos" className="btn-ghost">Comparar planos</Link>
                </div>
              </div>
              <div>
                <p className="mb-3 text-sm text-slate-400">Prefere acompanhar primeiro? Receba novidades da plataforma:</p>
                <LeadForm />
              </div>
            </div>
          </div>
        </section>
      </main>
      <Footer />
      <StickyCTA />
    </>
  );
}
