/** Nume, formulări și mici calcule de afișare ale ecranului. Fără React. */
import type { ArmareSectiuneGrinda, CheieDesen, DeschidereGrinda, DetaliiGrinda, FataGrinda, GrupaBare, RezultatSectiune } from '@/api/tipuri';
import { raport } from '@/comune/formatare';

export type Sectiune = FataGrinda['sectiune'];
export type Fata = 'st' | 'dr';
export const SECTIUNI: readonly Sectiune[] = ['st', 'jos', 'dr'];
export const DIAMETRE = [8, 10, 12, 14, 16, 18, 20, 22, 25, 28, 32] as const;
export const DIAMETRE_ETRIERI = [6, 8, 10, 12, 14, 16] as const;
export const RANDURI_MAXIM = 2;
export const GRUPE_MAXIM = 3;

const NUME = { st: 'Reazem stânga', jos: 'Câmp', dr: 'Reazem dreapta' };
export const numeSectiune = (k: Sectiune) => NUME[k];
export const numeFata = (f: FataGrinda) => `D${f.deschidere + 1} ${NUME[f.sectiune].toLowerCase()}`;
export const eReazem = (k: Sectiune | null): k is Fata => k === 'st' || k === 'dr';

/** Ce se aude la un element al schiței și ce se deschide la alegerea lui. */
export function descrieCheia(c: CheieDesen, text: string): string {
  const unde = c.sectiune ? numeFata({ deschidere: c.deschidere, sectiune: c.sectiune }) : `deschiderea ${c.deschidere + 1}`;
  const ce = { armare: 'Armătura', raport: 'MRd / MEd', etrieri: 'Etrierii', inclinate: 'Barele înclinate', delta: 'Redistribuire reazem → câmp', reazem: 'Redistribuire între reazeme', factor: 'Factorul momentelor din seism', grinda: 'Grinda' }[c.rol];
  return `${ce}, ${unde}: ${text}`;
}

export const textBare = (randuri: GrupaBare[][]) =>
  randuri.map((r) => r.map((g) => `${g.n}Ø${g.d}`).join(' + ')).join(' / ');
export const arieBare = (randuri: GrupaBare[][]) =>
  randuri.flat().reduce((s, g) => s + (g.n * Math.PI * g.d * g.d) / 4, 0);
export const bareCurate = (randuri: GrupaBare[][]) =>
  randuri.map((r) => r.filter((g) => g.n > 0 && g.d > 0)).filter((r) => r.length > 0);

export const rezultatul = (d: DeschidereGrinda, k: Sectiune): RezultatSectiune | null => d.rezultat?.[k] ?? null;

/** Trece secțiunea? Pe un reazem cu redistribuire reușită, da: deficitul e preluat de reazemul vecin. */
export const treceSectiunea = (r: RezultatSectiune) => r.ok || !!r.redistribuire?.ok;

export function textRaport(r: RezultatSectiune | null): string {
  if (!r || r.raport === null) return '–';
  const x = r.redistribuire;
  return x?.ok && x.raport_final !== null ? `${raport(r.raport)} → ${raport(x.raport_final)}` : raport(r.raport);
}

/** Forța tăietoare într-un singur număr: etrierii sau, dacă ele decid, barele înclinate. */
export function taierea({ taiere: t }: NonNullable<DeschidereGrinda['rezultat']>) {
  const zone = t.zone.flatMap((z) => z.raport ?? []);
  const etrieri = zone.length ? Math.min(...zone) : t.V_etr > 0 ? t.V_Rd_s / t.V_etr : null;
  const inclinate = t.inclinate_necesare && t.Asi_nec ? (t.Asi_eff ?? 0) / t.Asi_nec : null;
  const decidInclinate = inclinate !== null && (etrieri === null || inclinate < etrieri);
  return { trece: t.ok && t.ok_inclinate, valoare: decidInclinate ? inclinate : etrieri, decidInclinate };
}

export const armatura = (d: DeschidereGrinda, k: Sectiune): ArmareSectiuneGrinda => d.armare[k];

/** Avertizările deschiderii alese și ale întregii grinzi (null = toate), cele informative separat. */
export function avertizari({ avertizari: toate }: DetaliiGrinda, deschidere: number | null) {
  const vizibile = toate
    .filter((a) => deschidere === null || a.deschidere === null || a.deschidere === deschidere)
    .map((a) => ({ ...a, unde: a.deschidere === null ? 'Grinda' : `D${a.deschidere + 1}` }));
  return { importante: vizibile.filter((a) => a.gravitate !== 'info'), informative: vizibile.filter((a) => a.gravitate === 'info') };
}
