/** Listele scrise ca text: „14, 16, 20” și „250:3, 350:4”. */
const bucati = (t: string) =>
  t
    .split(/[,;]/)
    .map((x) => x.trim())
    .filter(Boolean);

export const scrieLista = (v: unknown) => (v as number[]).join(', ');
export const scrieTabel = (v: unknown) => (v as [number, number][]).map(([b, n]) => `${b}:${n}`).join(', ');

export function citesteLista(t: string): number[] | null {
  const numere = bucati(t).map((x) => Number(x.replace(/^[ØΦ]/, '')));
  return numere.length && numere.every(Number.isFinite) ? numere : null;
}
export function citesteTabel(t: string): [number, number][] | null {
  const perechi = bucati(t).map((x) => x.split(':').map((y) => (y.trim() ? Number(y) : NaN)));
  return perechi.length && perechi.every((p) => p.length === 2 && p.every(Number.isFinite))
    ? (perechi as [number, number][])
    : null;
}
