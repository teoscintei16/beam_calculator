import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, expect, test, vi } from 'vitest';
import { seteazaNivelul } from '../miscare';
import { type Desen, DesenArmare, type ElementDesen, straturiAscunse } from '.';
import { Indici } from './TextCuIndici';

beforeEach(() => seteazaNivelul('fara'));

const comun = { stare: 'neutru', ordine: 1 } as const;
const cheie = { rol: 'armare', deschidere: 0, sectiune: 'jos' } as const;
const desen = {
  vedere: 'ansamblu', titlu: 'G', scara_text: 1, zone: [], limite: { x: 0, y: 0, latime: 100, inaltime: 100 },
  elemente: [
    { ...comun, tip: 'text', id: 't', strat: 'armare', rol: 'eticheta', cheie, x: 0, y: 0, text: 'jos: 3Ø16', numar: null, marime: 10, ancora: 'centru', aldin: true },
    { ...comun, tip: 'text', id: 'r', strat: 'rapoarte', rol: 'raport', cheie: null, x: 0, y: 0, text: 'M_Rd / M_Ed = 0.99 ✘', numar: { prefix: 'M_Rd / M_Ed = ', valoare: 0.999, sufix: ' ✘' }, marime: 10, ancora: 'centru', aldin: true, stare: 'nu' },
    { ...comun, tip: 'traseu', id: 'e', strat: 'etrieri', rol: 'etrier', cheie: { rol: 'etrieri', deschidere: 0, sectiune: null }, grosime: 8, linii: Array.from({ length: 250 }, (_, i) => [[i, 0], [i, 10]]) },
  ] as unknown as ElementDesen[],
} as unknown as Desen;
const arata = (p: Partial<Parameters<typeof DesenArmare>[0]> = {}) => render(<svg><DesenArmare desen={desen} {...p} /></svg>);

test('250 de etrieri sunt un singur nod', () => {
  arata();
  expect(document.querySelectorAll('.d-etrier')).toHaveLength(1);
});

test('raportul se rotunjește în jos, iar M_Rd are indici', () => {
  arata();
  expect(document.querySelector('.d-raport')?.textContent).toBe('MRd / MEd = 0.99 ✘');
});

test('numai textele cu cheie se aleg, cu mouse-ul și din tastatură', () => {
  const alege = vi.fn();
  arata({ alege, descrie: (_, t) => `Armătura: ${t}`, aleasa: cheie });
  const b = screen.getByRole('button', { name: 'Armătura: jos: 3Ø16' });
  expect(b.getAttribute('aria-pressed')).toBe('true');
  fireEvent.keyDown(b, { key: 'Enter' });
  fireEvent.click(b);
  expect(alege.mock.calls).toEqual([[cheie, true], [cheie, false]]);
});

test('straturile oprite din setări nu se desenează', () => {
  arata({ ascunse: straturiAscunse({ 'desen.etrieri': false, 'desen.cote': true }) });
  expect(document.querySelector('.d-etrier')).toBeNull();
  expect(document.querySelector('.d-raport')).toBeTruthy();
});

test('indicii în text obișnuit', () => {
  render(<p><Indici text="V_Rd,s = 363 kN < M_Ed" /></p>);
  expect([...document.querySelectorAll('sub')].map((x) => x.textContent)).toEqual(['Rd,s', 'Ed']);
});
