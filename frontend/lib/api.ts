// Cliente da API. Todas as chamadas vão para /api (mesma origem; chaves nunca ficam no frontend).

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(status: number, message: string, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

function detailMessage(detail: unknown): { message: string; code?: string } {
  if (!detail) return { message: "Erro inesperado" };
  if (typeof detail === "string") return { message: detail };
  if (Array.isArray(detail)) {
    return { message: detail.map((d: { msg?: string }) => d.msg?.replace(/^Value error, /, "") || "Valor inválido").join("; ") };
  }
  const d = detail as { message?: string; code?: string };
  return { message: d.message || "Erro inesperado", code: d.code };
}

export async function api<T = unknown>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const { json, ...rest } = init || {};
  const res = await fetch(`/api${path}`, {
    credentials: "same-origin",
    ...rest,
    headers: { ...(json !== undefined ? { "Content-Type": "application/json" } : {}), ...(rest.headers || {}) },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (!res.ok) {
    let body: { detail?: unknown } = {};
    try {
      body = await res.json();
    } catch {}
    const { message, code } = detailMessage(body.detail ?? (res.status === 429 ? "Muitas requisições. Aguarde um instante." : res.statusText));
    throw new ApiError(res.status, message, code);
  }
  return res.json() as Promise<T>;
}

export type Prob = { numerator: number; denominator: number; value: number; one_in: number | null };

export type Envelope<R> = {
  method: string;
  formula: string;
  sample: Record<string, unknown>;
  period: { first_contest?: number; last_contest?: number; first_date?: string; last_date?: string };
  result: R;
  limitations: string;
  interpretation: string;
};

export const fmt = {
  int: (n: number) => n.toLocaleString("pt-BR"),
  pct: (n: number, d = 2) => `${(n * 100).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d })}%`,
  num: (n: number, d = 3) => n.toLocaleString("pt-BR", { maximumFractionDigits: d }),
  brl: (s: string | number) => Number(s).toLocaleString("pt-BR", { style: "currency", currency: "BRL" }),
  oneIn: (p: Prob) => (p.one_in ? `1 em ${p.one_in.toLocaleString("pt-BR", { maximumFractionDigits: 2 })}` : "—"),
  p: (p: number | null | undefined) => (p == null ? "—" : p < 0.0001 ? "< 0,0001" : p.toLocaleString("pt-BR", { maximumFractionDigits: 4 })),
  dz: (n: number) => (n === 100 ? "00" : String(n).padStart(2, "0")), // Lotomania: a dezena 100 é a "00" do volante
};
