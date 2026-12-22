/** Grinda precedentă și următoarea, în ordinea din proiect. */
import { useOperatie } from '@/api/folosire';
import { mergiLa } from '@/comune/navigare';

export function useVecine(id: string) {
  const grinzi = useOperatie('proiect.stare', {}).data?.grinzi ?? [];
  const i = grinzi.findIndex((g) => g.id === id), n = grinzi.length;
  const la = (k: number) => () => {
    if (i >= 0 && n > 1) mergiLa('grinda', { id: grinzi[(i + k + n) % n].id });
  };
  return { loc: i + 1, total: n, precedenta: la(-1), urmatoarea: la(1) };
}
