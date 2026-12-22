import { useRef } from 'react';
import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { seteazaNivelul } from '../miscare';
import { CursorDiagrame, type Desen, DesenArmare, type DiagramaDesen, type ElementDesen } from '.';
import { citeste, valoareaLa } from './CursorDiagrame';

beforeEach(() => seteazaNivelul('fara'));
afterEach(() => vi.unstubAllGlobals());

const M: DiagramaDesen = {
  deschidere: 0, unitate: 'kNm', x1: 1000, x2: 7000, y1: 0, y2: 500,
  serii: [
    { grup: 'sus', nume: 'M_Ed', puncte: [[1000, 90], [4000, 0], [7000, 60]] },
    { grup: 'sus', nume: 'M_Rd', puncte: [[1000, 100], [3000, 100]] },
    { grup: 'sus', nume: 'M_Rd', puncte: [[5000, 80], [7000, 80]] },
  ],
};

test('valoarea dintre puncte, la margini și în afara curbei', () => {
  expect([0, 1, 5, 10, 11].map((x) => valoareaLa([[1, 10], [5, 20], [5, 30], [10, 30]], x))).toEqual([null, 10, 20, 30, null]);
  expect(valoareaLa([], 1)).toBeNull();
});

test('citirea adună porțiunile aceleiași mărimi și spune unde lipsește', () => {
  const m = (x: number) => citeste([M], [x, 100])?.grupuri[0].valori.map((v) => v.valoare);
  expect(m(2500)).toEqual([45, 100]);
  expect(m(4000)).toEqual([0, null]);
  expect(m(5500)).toEqual([30, 80]);
  expect(citeste([M], [2500, 100])?.distanta).toBe(1.5);
  expect(citeste([M], [2500, 900])).toBeNull();
});

function Proba() {
  const svg = useRef<SVGSVGElement>(null), continut = useRef<SVGGElement>(null);
  return <div><svg ref={svg} data-testid="svg"><g ref={continut}><CursorDiagrame svg={svg} continut={continut} diagrame={[M]} /></g></svg></div>;
}

test('cursorul arată valorile și dispare la ieșire', () => {
  // jsdom nu are transformări SVG: coordonatele ecranului sunt chiar cele din desen
  vi.stubGlobal('DOMPoint', class { constructor(public x: number, public y: number) {} matrixTransform() { return this; } });
  render(<Proba />);
  const svg = screen.getByTestId('svg');
  (svg.firstElementChild as unknown as { getScreenCTM: () => unknown }).getScreenCTM = () => ({ inverse: () => null });
  act(() => void svg.dispatchEvent(new MouseEvent('pointermove', { clientX: 2500, clientY: 100 })));
  expect(screen.getByRole('status').textContent).toBe('D1 · 1.50 m de la fața stângăsusMEd45.0 kNmMRd100.0 kNm');
  act(() => void svg.dispatchEvent(new MouseEvent('pointerleave')));
  expect(screen.queryByRole('status')).toBeNull();
});

const curba = (y: number, altele = {}) => ({ tip: 'curba', id: 'moment-0-sus', strat: 'eforturi', rol: 'diagrama', stare: 'neutru', cheie: null, ordine: 1, puncte: [[0, 0], [5, y], [10, 0]], grosime: 9, plin: false, punctat: false, ...altele }) as unknown as ElementDesen;
const cu = (...elemente: ElementDesen[]) => <svg><DesenArmare desen={{ vedere: 'eforturi', titlu: 'G', zone: [], elemente } as unknown as Desen} /></svg>;

test('curba schimbată rămâne același nod; umplerea, punctele și depășirea au aspectul lor', () => {
  const { rerender } = render(cu(curba(3)));
  const nod = document.querySelector('.d-diagrama');
  rerender(cu(curba(8)));
  expect(document.querySelector('.d-diagrama')).toBe(nod);
  rerender(cu(curba(8, { punctat: true }), curba(8, { id: 'depasire-0-st', plin: true, stare: 'nu' })));
  expect(document.querySelector('[stroke-dasharray="36 27"]')).toBeTruthy();
  expect(document.querySelector('path.d-diagrama.plin.d-nu')).toBeTruthy();
});
