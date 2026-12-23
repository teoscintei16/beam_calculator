import { expect, test } from 'vitest';
import type { PlanEtaj, RezumatGrinda } from '@/api/tipuri';
import type { GrindaPlan } from './date';
import { asazaEtichete } from './etichete';

const grinda = (cheie: string, a: number[], b: number[], stare = 'ok'): GrindaPlan => ({
  cheie, nume: cheie, lant: { titlu: cheie, bare: [], a, b } as unknown as GrindaPlan['lant'], grinda: { stare, raport: 1.1 } as RezumatGrinda,
});
const plan = { bare: [] } as unknown as PlanEtaj;

test('o grindă singură are eticheta la mijloc, cu nume și raport', () => {
  const [e] = asazaEtichete([grinda('B1', [0, 0], [6, 0])], plan, 20);
  expect(e).toMatchObject({ x: 3, y: 0, parte: 1, nume: 'B1', raport: '1.10', vertical: false });
});

test('eticheta se mută de lângă grinda care o traversează', () => {
  const [, jos] = asazaEtichete([grinda('B1', [0, 0], [10, 0]), grinda('B2', [5, -3], [5, 3])], plan, 20).sort((a, b) => Number(a.vertical) - Number(b.vertical)).reverse();
  expect(Math.abs(jos.x - 5) * 20).toBeGreaterThan(25);
});

test('fără loc pentru nume rămâne raportul, iar grinda care nu trece alege prima', () => {
  const grinzi = [grinda('B100 + B101', [0, 0], [3, 0]), grinda('B200 + B201', [0, 1], [3, 1], 'nu'), grinda('V', [0, -4], [0, 4]), grinda('W', [3, -4], [3, 4])];
  const e = asazaEtichete(grinzi, plan, 18);
  expect(e[0]).toMatchObject({ cheie: 'B200 + B201', raport: '✕ 1.10' });
  expect(e.every((x) => x.raport)).toBe(true);
  expect(e.find((x) => x.cheie === 'B100 + B101')!.nume).toBeNull();
});
