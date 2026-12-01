export type PlanPrice = { id: number; amount_cents: number; monthly_equivalent_cents?: number } | null;
export type Plan = {
  code: string; name: string; tagline: string; highlighted: boolean; version: number; purchasable: boolean;
  prices: { month: PlanPrice; year: PlanPrice };
  features: { key: string; label: string; module: string; available: boolean }[];
  limits: Record<string, number>;
  unavailable_features: string[];
};
export type Catalog = {
  plans: Plan[];
  features: { key: string; label: string; module: string; description: string; available: boolean }[];
  environment: { enabled: boolean; provider: string; live: boolean; sandbox: boolean; label: string; entitlements_enforced: boolean };
  terms: Record<string, string>;
  public_demo: string[];
};

export const brl = (cents: number) => (cents / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

export const LIMIT_LABELS: Record<string, string> = {
  exports_day: "Exportações CSV por dia",
  simulations_day: "Simulações por dia",
  simulator_max_sims: "Sorteios simulados por execução",
  backtests_day: "Backtests por dia",
  reports_day: "Relatórios por dia",
  hypotheses_month: "Hipóteses por mês",
  science_ondemand_day: "Análises científicas sob demanda por dia",
  ai_requests_day: "Perguntas à IA por dia",
  ai_requests_month: "Perguntas à IA por mês",
  ai_tokens_month: "Tokens de IA por mês",
  ai_cost_month_usd: "Teto de custo de IA por mês (US$)",
};
