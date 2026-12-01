export const SITE = {
  name: "LOTO INTELLIGENCE LAB",
  tagline: "Menos palpites. Mais método.",
  description:
    "Laboratório de inteligência estatística aplicada às loterias: dados oficiais, probabilidades exatas, testes de hipóteses, simulação e auditoria. Sem previsões, sem promessas de ganho.",
  url: process.env.NEXT_PUBLIC_SITE_URL || "http://localhost:3000",
};

export const LOTTERIES = [
  { slug: "lotofacil", name: "Lotofácil", available: true },
  { slug: "megasena", name: "Mega-Sena", available: true },
  { slug: "quina", name: "Quina", available: true },
  { slug: "lotomania", name: "Lotomania", available: true },
  { slug: "duplasena", name: "Dupla Sena", available: true },
  { slug: "timemania", name: "Timemania", available: true },
  { slug: "diadesorte", name: "Dia de Sorte", available: true },
  { slug: "supersete", name: "Super Sete", available: false },
] as const;

export const FAQ = [
  {
    q: "O sistema prevê os próximos números?",
    a: "Não. Os sorteios são eventos aleatórios e independentes. A plataforma descreve o histórico, testa hipóteses e calcula probabilidades exatas, mas nenhum método consegue prever o resultado de um concurso.",
  },
  {
    q: "A inteligência artificial consegue descobrir os números vencedores?",
    a: "Não. A IA do laboratório interpreta resultados de funções matemáticas executadas pelo servidor. Ela não calcula probabilidades por conta própria, não inventa dados e não faz previsões.",
  },
  {
    q: "Como são calculadas as probabilidades?",
    a: "Por combinatória exata. Na Lotofácil, existem C(25,15) = 3.268.760 combinações possíveis, e a chance de acertos segue a distribuição hipergeométrica. Para carteiras, o sistema enumera todos os resultados possíveis.",
  },
  {
    q: "Os resultados são oficiais?",
    a: "Não. Os concursos são importados automaticamente, a cada 30 minutos, de uma fonte independente que reproduz os resultados divulgados pela CAIXA, com registro de fonte e horário de importação. Confira sempre o resultado oficial no portal da CAIXA. Qualquer conteúdo simulado ou de exemplo é identificado como tal.",
  },
  {
    q: "O que é backtesting?",
    a: "É testar uma estratégia no passado sem deixar que ela veja o futuro: a cada concurso, ela usa apenas os dados anteriores e é comparada com carteiras aleatórias de mesmo custo.",
  },
  {
    q: "Como funciona o simulador?",
    a: "O simulador Monte Carlo sorteia milhares de concursos fictícios uniformes e mede como uma carteira se comporta. Sempre que existe cálculo exato, ele é mostrado ao lado para validar a simulação.",
  },
  {
    q: "É possível comparar diferentes estratégias?",
    a: "Sim. O backtesting compara estratégias com orçamento equivalente e informa se a diferença é estatisticamente distinguível do acaso. Até hoje, a teoria indica que nenhuma estratégia de escolha de dezenas muda o valor esperado de uma aposta.",
  },
  {
    q: "Quanto custa e como funciona a assinatura?",
    a: "Há três planos (Essential, Pro e Elite AI), com cobrança mensal ou anual e renovação automática. Os valores atuais aparecem na seção Planos e são confirmados antes do pagamento.",
  },
  {
    q: "Posso cancelar quando quiser?",
    a: "Sim, online, em Minha assinatura. As cobranças futuras são interrompidas na hora e o acesso continua até o fim do período já pago. Nos primeiros 7 dias da contratação você pode exercer o direito de arrependimento com reembolso integral.",
  },
  {
    q: "Meus dados de cartão ficam com vocês?",
    a: "Não. O pagamento é processado pelo intermediador de pagamentos em ambiente próprio; a plataforma nunca recebe nem armazena dados de cartão.",
  },
  {
    q: "A plataforma garante ganhos?",
    a: "Não. Nenhuma ferramenta garante ganhos em loterias. O objetivo é entender o acaso com transparência matemática. Jogue com responsabilidade e apenas se for maior de 18 anos.",
  },
];

/** Faixas range_1..range_5: o universo dividido em 5 blocos iguais (igual ao backend). */
export function withBands(base: Record<string, string>, universe: number): Record<string, string> {
  const w = Math.ceil(universe / 5);
  const out = { ...base };
  const dz = (n: number) => (n === 100 ? "00" : String(n).padStart(2, "0"));
  for (let b = 1; b <= 5; b++) out[`range_${b}`] = `Faixa ${dz(w * (b - 1) + 1)}–${dz(Math.min(universe, w * b))}`;
  return out;
}
