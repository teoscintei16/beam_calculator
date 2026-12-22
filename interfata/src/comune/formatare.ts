/** Numere și texte, la fel peste tot. Punct zecimal, ca în ETABS. */
export const numar = (v: number | null | undefined, zecimale = 1) =>
  v === null || v === undefined || !Number.isFinite(v) ? '–' : v.toFixed(zecimale);

/** MRd / MEd se rotunjește ÎN JOS: 0.998 e 0.99, nu „1.00”. */
export const raport = (v: number | null | undefined) =>
  v === null || v === undefined || !Number.isFinite(v) ? '–' : (Math.floor(v * 100 + 1e-9) / 100).toFixed(2);

/** „1 grindă”, „3 grinzi”, „28 de grinzi”. */
export function cate(n: number, unu: string, multe: string): string {
  if (n === 1) return `1 ${unu}`;
  const u = n % 100;
  return n === 0 || (u >= 1 && u <= 19) ? `${n} ${multe}` : `${n} de ${multe}`;
}
export const numeFisier = (cale: string) => cale.split(/[\\/]/).pop() ?? cale;
export const folder = (cale: string) => cale.replace(/[\\/][^\\/]*$/, '');
export const faraDiacritice = (t: string) => t.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

/** Verificarea din care vine raportul arătat (`RezumatGrinda.verificare`). */
export const VERIFICARI = { moment: 'moment', taiere: 'tăiere', inclinate: 'bare înclinate' } as const;
