import { expect, test } from 'vitest';
import type { LantPlan, PlanEtaj, RezumatGrinda } from '@/api/tipuri';
import type { Da } from '@/api/punte';
import { cadrulPlanului, dupaUrgenta, grinziPePlan, rezumatEtaje, segmente } from './date';

const lant = (id: string, bare: string[] = []): LantPlan => ({
  id, titlu: `B${id}`, bare, a: [0, 0], b: [5, 2], lungime: 5, deschideri: 1, din_regula: false, fortat: false, avertizari: [],
});
const plan = (lanturi: LantPlan[]): PlanEtaj => ({
  etaj: 'E1', etaje: ['E1', 'E2'], sursa: 'etabs', limite: [0, 0, 10, 4], pereti: [], stalpi: [], lanturi,
  bare: [{ nume: '1', eticheta: 'B1', sectiune: 'G', a: [0, 0], b: [2, 1], ignorata: false }],
});
const grinda = (id: string, date: Partial<RezumatGrinda>) => ({ id: `g${id}`, lant_id: id, etaj: 'E1', stare: 'ok', raport: 1.2, ...date }) as RezumatGrinda;
const proiect = (grinzi: RezumatGrinda[]) => ({ grinzi, etaje: [] }) as unknown as Da<'proiect.stare'>;

test('leagă lanțurile de grinzile proiectului de pe același etaj', () => {
  const g = grinziPePlan(plan([lant('1'), lant('2')]), proiect([grinda('1', {}), grinda('2', { etaj: 'E2' })]));
  expect(g.map((x) => x.grinda?.id)).toEqual(['g1', undefined]);
});

test('lista începe cu ce cere atenție', () => {
  const g = grinziPePlan(plan(['1', '2', '3', '4'].map((x) => lant(x))), proiect([
    grinda('1', { raport: 1.4 }), grinda('2', { stare: 'nu', raport: 0.9 }), grinda('3', { raport: 1.05 })]));
  expect(g.sort(dupaUrgenta).map((x) => x.cheie)).toEqual(['2', '3', '1', '4']);
});

test('rezumatul etajelor numără verificatele și problemele', () => {
  const p = proiect([grinda('1', {}), grinda('2', { stare: 'nu' }), grinda('3', { stare: 'necalculata' })]);
  expect(rezumatEtaje(['E1', 'E2'], p)).toEqual([
    { etaj: 'E1', total: 3, verificate: 1, cuProbleme: 1 }, { etaj: 'E2', total: 0, verificate: 0, cuProbleme: 0 }]);
});

test('axa Y a planului e întoarsă pentru desen', () => {
  expect(cadrulPlanului([0, -1, 10, 4])).toEqual([0, -4, 10, 5]);
  const [g1, g2] = grinziPePlan(plan([lant('1', ['1']), lant('2')]), proiect([]));
  expect(segmente(g1, plan([]))).toEqual([{ x1: 0, y1: -0, x2: 2, y2: -1 }]); // barele reale
  expect(segmente(g2, plan([]))).toEqual([{ x1: 0, y1: -0, x2: 5, y2: -2 }]); // fără bare: între capete
});
