/** O redistribuire între grinzi, spusă în cuvinte. */
import type { DesenLegaturi, GrindaLegata } from '@/api/tipuri';
import { cate, numar } from '@/comune/formatare';

export type DirectieLegaturi = 'plan' | 'verticala';
const CATE_NUMIM = 4;

/** Cum se recunoaște o grindă în desen: pe verticală după etaj, în plan după nume. */
export const numeLegata = (g: GrindaLegata, directie: DirectieLegaturi) => (directie === 'verticala' ? g.etaj : g.titlu);

export function rezumatLegaturi({ grinzi, mutat }: Pick<DesenLegaturi, 'grinzi' | 'mutat'>, directie: DirectieLegaturi): string {
  if (mutat <= 0) return 'Nu se mută niciun moment.';
  const parte = (cheie: 'cedat' | 'preluat', verb: [string, string]) => {
    const v = grinzi.filter((g) => g[cheie] > 0).sort((a, b) => b[cheie] - a[cheie]);
    const cu = (g: GrindaLegata) => `${numeLegata(g, directie)} ${numar(g[cheie])}`;
    if (v.length > CATE_NUMIM) return `${verb[1]} ${cate(v.length, 'grindă', 'grinzi')}, cel mult ${numar(v[0][cheie])} kNm una (${numeLegata(v[0], directie)}).`;
    return `${verb[v.length === 1 ? 0 : 1]} ${v.map(cu).join(', ')} kNm.`;
  };
  return `${parte('cedat', ['Cedează', 'Cedează'])} ${parte('preluat', ['Preia', 'Preiau'])}`;
}
