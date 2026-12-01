export function parseGames(text: string, size = 15, universe = 25, zeroAs: number | null = null): { games: number[][]; errors: string[] } {
  const games: number[][] = [];
  const errors: string[] = [];
  text.split(/\n+/).map((l) => l.trim()).filter(Boolean).forEach((line, i) => {
    const nums = line.split(/[^0-9]+/).filter(Boolean).map(Number).map((n) => (n === 0 && zeroAs ? zeroAs : n));
    const set = new Set(nums);
    if (nums.length !== size) errors.push(`Linha ${i + 1}: ${nums.length} dezenas (esperado ${size})`);
    else if (set.size !== size) errors.push(`Linha ${i + 1}: dezenas repetidas`);
    else if (nums.some((n) => n < 1 || n > universe)) errors.push(`Linha ${i + 1}: dezena fora de 1–${universe}`);
    else games.push([...nums].sort((a, b) => a - b));
  });
  return { games, errors };
}

export const gamesToText = (g: number[][]) => g.map((x) => x.map((n) => (n === 100 ? "00" : String(n).padStart(2, "0"))).join(" ")).join("\n");
