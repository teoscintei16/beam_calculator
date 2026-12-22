/** Gravitățile: fiecare cu simbol și formă proprie, nu doar ton. */
import { Info, OctagonX, TriangleAlert } from 'lucide-react';
import type { Da } from '@/api/punte';

export type Grup = Da<'avertizari.lista'>['grupuri'][number];
export type Gravitate = Grup['gravitate'];
export const GRAVITATI: readonly Gravitate[] = ['blocant', 'atentie', 'info'];
export const FORME = {
  blocant: { Semn: OctagonX, nume: 'Blocantă', multe: 'Blocante' },
  atentie: { Semn: TriangleAlert, nume: 'Atenționare', multe: 'Atenționări' },
  info: { Semn: Info, nume: 'Informativă', multe: 'Informative' },
};
export const SURSE: Record<string, string> = {
  lant: 'lanț ETABS',
  etabs: 'ETABS',
  etrieri: 'etrieri',
  armare: 'armare',
  calcul: 'calcul',
};

export interface GrindaAvertizata {
  id: string;
  nume: string;
  etaj: string;
  grupuri: Grup[];
}
/** Pe grinzi, în ordinea celei mai grave avertizări (ordinea în care vin de la program). */
export function peGrinzi(grupuri: readonly Grup[]): GrindaAvertizata[] {
  const out = new Map<string, GrindaAvertizata>();
  for (const g of grupuri) {
    const x = out.get(g.grinda_id) ?? { id: g.grinda_id, nume: g.grinda, etaj: g.etaj, grupuri: [] };
    x.grupuri.push(g);
    out.set(g.grinda_id, x);
  }
  return [...out.values()];
}
