// Combinatória exata (BigInt) e utilitários para a DEMONSTRAÇÃO da landing page.
// O laboratório usa sempre o backend; aqui apenas reproduzimos fórmulas exatas para o exemplo.

export function comb(n: number, k: number): bigint {
  if (k < 0 || k > n) return 0n;
  k = Math.min(k, n - k);
  let r = 1n;
  for (let i = 1; i <= k; i++) r = (r * BigInt(n - k + i)) / BigInt(i);
  return r;
}

/** P(X = k) para uma aposta com n dezenas: C(15,k)·C(10,n−k)/C(25,n). */
export function hypergeom(k: number, n: number, N = 25, D = 15): { num: bigint; den: bigint; value: number } {
  const num = comb(D, k) * comb(N - D, n - k);
  const den = comb(N, n);
  return { num, den, value: Number(num) / Number(den) };
}

export const PRICE = 3.5; // R$ por combinação (tabela vigente; o backend mantém a versão oficial)

export function mulberry32(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function sampleDraw(rand: () => number, N = 25, D = 15): number[] {
  const a = Array.from({ length: N }, (_, i) => i + 1);
  for (let i = 0; i < D; i++) {
    const j = i + Math.floor(rand() * (N - i));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a.slice(0, D).sort((x, y) => x - y);
}

export function oddDistribution(): { k: number; p: number }[] {
  // nº de ímpares em 15 dezenas sorteadas de 25 (13 ímpares, 12 pares): hipergeométrica exata
  const out = [];
  for (let k = 3; k <= 13; k++) out.push({ k, p: Number(comb(13, k) * comb(12, 15 - k)) / Number(comb(25, 15)) });
  return out;
}
