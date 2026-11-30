export function parseGames(text: string): { games: number[][]; errors: string[] } {
  const games: number[][] = [];
  const errors: string[] = [];
  text.split(/\n+/).map((l) => l.trim()).filter(Boolean).forEach((line, i) => {
    const nums = line.split(/[^0-9]+/).filter(Boolean).map(Number);
    const set = new Set(nums);
    if (nums.length !== 15) errors.push(`Linha ${i + 1}: ${nums.length} dezenas (esperado 15)`);
    else if (set.size !== 15) errors.push(`Linha ${i + 1}: dezenas repetidas`);
    else if (nums.some((n) => n < 1 || n > 25)) errors.push(`Linha ${i + 1}: dezena fora de 1–25`);
    else games.push([...nums].sort((a, b) => a - b));
  });
  return { games, errors };
}

export const gamesToText = (g: number[][]) => g.map((x) => x.map((n) => String(n).padStart(2, "0")).join(" ")).join("\n");
