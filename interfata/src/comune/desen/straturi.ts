/** Straturile pe care utilizatorul le poate ascunde, legate de setările `desen.*`. */
import type { Strat } from './tipuri';

export const STRATURI_COMUTABILE: readonly { setare: string; nume: string; straturi: readonly Strat[] }[] = [
  { setare: 'desen.etrieri', nume: 'Etrieri', straturi: ['etrieri'] },
  { setare: 'desen.rapoarte', nume: 'MRd / MEd', straturi: ['rapoarte'] },
  { setare: 'desen.cote', nume: 'Cote', straturi: ['cote'] },
];
export const straturiAscunse = (setari: Record<string, unknown> | undefined): ReadonlySet<Strat> =>
  new Set(STRATURI_COMUTABILE.filter((x) => setari?.[x.setare] === false).flatMap((x) => x.straturi));
