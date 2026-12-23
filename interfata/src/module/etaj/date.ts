/** Leagă planul etajului de grinzile proiectului. Fără React, ușor de testat. */
import type { Da } from '@/api/punte';
import type { LantPlan, PlanEtaj, RezumatGrinda } from '@/api/tipuri';
import type { Cadru } from '@/comune/vedere';
import type { Stare } from '@/comune/ui';

export interface GrindaPlan {
  /** Cheia pe plan: id-ul lanțului. */
  cheie: string;
  lant: LantPlan;
  /** Numele din proiect; etichetele, dacă grinda nu e importată. */
  nume: string;
  /** Grinda din proiect, dacă lanțul e importat. */
  grinda: RezumatGrinda | null;
}
export interface RezumatEtaj {
  etaj: string;
  total: number;
  verificate: number;
  cuProbleme: number;
}

export function grinziPePlan(plan: PlanEtaj, proiect: Da<'proiect.stare'>): GrindaPlan[] {
  const dupaLant = new Map(proiect.grinzi.filter((g) => g.etaj === plan.etaj).map((g) => [g.lant_id || g.id, g]));
  return plan.lanturi.map((lant) => {
    const grinda = dupaLant.get(lant.id) ?? null;
    return { cheie: lant.id, lant, grinda, nume: grinda?.titlu ?? lant.titlu };
  });
}

export const stareGrinda = (g: GrindaPlan): Stare | 'neimportata' => g.grinda?.stare ?? 'neimportata';

/** Întâi ce cere atenție: nu trec, cu atenționări, necalculate, apoi raportul crescător; la sfârșit cele neimportate. */
export function dupaUrgenta(a: GrindaPlan, b: GrindaPlan) {
  const rang = { nu: 0, atentie: 1, necalculata: 2, ok: 3, neimportata: 4 };
  return rang[stareGrinda(a)] - rang[stareGrinda(b)] || (a.grinda?.raport ?? 99) - (b.grinda?.raport ?? 99)
    || a.nume.localeCompare(b.nume, 'ro', { numeric: true });
}

export function rezumatEtaje(etaje: readonly string[], proiect: Da<'proiect.stare'>): RezumatEtaj[] {
  return etaje.map((etaj) => {
    const g = proiect.grinzi.filter((x) => x.etaj === etaj);
    return {
      etaj, total: g.length,
      verificate: g.filter((x) => x.stare === 'ok' || x.stare === 'atentie').length,
      cuProbleme: g.filter((x) => x.stare === 'nu').length,
    };
  });
}

/** Axa Y din ETABS crește în sus, cea din SVG în jos. */
export const inDesen = ([x, y]: number[]): [number, number] => [x, -y];
export const cadrulPlanului = ([x0, y0, x1, y1]: number[]): Cadru => [x0, -y1, Math.max(x1 - x0, 1), Math.max(y1 - y0, 1)];
export const contur = (puncte: number[][]) => puncte.map((p) => inDesen(p).join(',')).join(' ');

/** Segmentele unei grinzi: barele ei, sau linia dintre capete când planul vine din proiect. */
export function segmente(g: GrindaPlan, plan: PlanEtaj): { x1: number; y1: number; x2: number; y2: number }[] {
  const bare = g.lant.bare.map((n) => plan.bare.find((b) => b.nume === n)).filter((b) => b !== undefined);
  const capete = bare.length ? bare.map((b) => [b.a, b.b]) : [[g.lant.a, g.lant.b]];
  return capete.map(([a, b]) => {
    const [x1, y1] = inDesen(a), [x2, y2] = inDesen(b);
    return { x1, y1, x2, y2 };
  });
}

export interface GrindaSchimbata {
  id: string;
  titlu: string;
  inainte: RezumatGrinda;
  dupa: RezumatGrinda;
  geometrie: boolean;
}
export interface RezumatRecitire {
  citite: number;
  manuale: number;
  erori: string[];
  schimbate: GrindaSchimbata[];
}

/** Grinzile al căror raport, stare sau geometrie diferă între cele două stări ale proiectului. */
export function grinziSchimbate(
  inainte: readonly RezumatGrinda[],
  dupa: readonly RezumatGrinda[],
): GrindaSchimbata[] {
  const vechi = new Map(inainte.map((g) => [g.id, g]));
  return dupa.flatMap((g) => {
    const v = vechi.get(g.id);
    if (!v) return [];
    const geometrie = v.lungime !== g.lungime || v.sectiune !== g.sectiune;
    if (!geometrie && v.raport === g.raport && v.stare === g.stare) return [];
    return [{ id: g.id, titlu: g.titlu, inainte: v, dupa: g, geometrie }];
  });
}

/** Potrivire de tip fișier („dummy*”, „B9?”), fără majuscule, ca în program. */
export function dupaSablon(nume: string, sabloane: readonly string[]) {
  return sabloane.some((s) => {
    const tipar = s
      .replace(/[.+^${}()|\\]/g, '\\$&')
      .replace(/\*/g, '.*')
      .replace(/\?/g, '.');
    try {
      return new RegExp(`^${tipar}$`, 'i').test(nume);
    } catch {
      return false;
    }
  });
}
