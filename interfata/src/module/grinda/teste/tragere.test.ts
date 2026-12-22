import { expect, test } from 'vitest';
import type { ZonaDesen } from '@/api/tipuri';
import { avertizari, taierea, textRaport } from '../date';
import { citesteNumar } from '../panou/CampNumar';
import { acelasiReazem } from '../redistribuiri/useRedistribuiri';
import { zonaLa } from '../schita/useTragere';
import { detalii } from './pregatire';

const zone: ZonaDesen[] = [
  { deschidere: 0, sectiune: 'st', x: 0, y: 0, latime: 100, inaltime: 50 },
  { deschidere: 0, sectiune: 'jos', x: 100, y: 50, latime: 100, inaltime: 50 },
];

test('ținta se prinde și puțin deasupra sau sub grindă', () => {
  expect(zonaLa([50, 25], zone, 0)?.sectiune).toBe('st');
  expect(zonaLa([50, -400], zone)?.sectiune).toBe('st');
  expect(zonaLa([50, -400], zone, 0)).toBeNull();
  expect(zonaLa([150, 60], zone)?.sectiune).toBe('jos');
  expect(zonaLa([500, 25], zone)).toBeNull();
});

test('fețele aceluiași reazem interior nu sunt o țintă', () => {
  expect(acelasiReazem({ deschidere: 0, sectiune: 'dr' }, { deschidere: 1, sectiune: 'st' })).toBe(true);
  expect(acelasiReazem({ deschidere: 0, sectiune: 'st' }, { deschidere: 0, sectiune: 'dr' })).toBe(false);
});

test('numerele se citesc cu punct sau virgulă', () => {
  expect(citesteNumar(' 5,25 ')).toBe(5.25);
  expect(citesteNumar('-90.5')).toBe(-90.5);
  expect([citesteNumar(''), citesteNumar('3 m')]).toEqual([null, null]);
});

test('raportul se rotunjește în jos; cu redistribuire se văd ambele', () => {
  const r = detalii.deschideri[0].rezultat!.st!;
  expect(textRaport({ ...r, raport: 0.999, redistribuire: null })).toBe('0.99');
  expect(textRaport(null)).toBe('–');
});

test('la forța tăietoare se arată verificarea care decide', () => {
  const r = detalii.deschideri[0].rezultat!;
  const cu = (x: Partial<typeof r.taiere>) => taierea({ ...r, taiere: { ...r.taiere, ...x } });
  expect(cu({ inclinate_necesare: false }).decidInclinate).toBe(false);
  expect(cu({ ok: true, inclinate_necesare: true, Asi_nec: 400, Asi_eff: 300, ok_inclinate: false })).toMatchObject({ valoare: 0.75, decidInclinate: true, trece: false });
});

test('informativele stau separat de atenționări', () => {
  const d = { ...detalii, avertizari: [
    { deschidere: 0, gravitate: 'info' as const, text: 'a' }, { deschidere: 1, gravitate: 'blocant' as const, text: 'b' },
    { deschidere: null, gravitate: 'atentie' as const, text: 'c' },
  ] };
  expect(avertizari(d, null).importante.map((x) => x.unde)).toEqual(['D2', 'Grinda']);
  expect(avertizari(d, 0)).toMatchObject({ importante: [{ text: 'c' }], informative: [{ text: 'a', unde: 'D1' }] });
});
