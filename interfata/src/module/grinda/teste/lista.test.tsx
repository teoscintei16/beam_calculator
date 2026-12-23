import { act, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, expect, test } from 'vitest';
import type { RezumatGrinda } from '@/api/tipuri';
import { locCurent, mergiLa } from '@/comune/navigare';
import { cere } from '../cereri';
import { golesteDeschise, tineMinte } from '../deschise';
import { cauta, inOrdine, peAlteEtaje } from '../ordine';
import { detalii, monteaza } from './pregatire';

const g = (id: string, titlu: string, etaj: string, alte: Partial<RezumatGrinda> = {}): RezumatGrinda => ({ ...detalii.rezumat, id, titlu, etaj, etichete: '', ...alte });
const GRINZI = [
  g('g1', 'Grinda Ax 5', 'E1', { etichete: 'B12 + B13', stare: 'ok' }), g('g2', 'B40', 'E1', { stare: 'nu' }),
  g('g3', 'B12 + B13', 'E2', { stare: 'necalculata', raport: null }), g('g4', 'B7', 'E2', { stare: 'ok' }),
];
const cuGrinzi = (alte = {}) => monteaza({ 'grinda.detalii': { ...detalii, rezumat: GRINZI[0] }, ...alte }, { grinzi: GRINZI, etaje: ['E2', 'E1'] });
const randuri = () => within(screen.getByRole('listbox')).getAllByRole('option').map((r) => r.querySelector('strong')?.textContent);
const deschide = async () => {
  fireEvent.click(await screen.findByRole('button', { name: 'Grinda Ax 5' }));
  return screen.findByRole('combobox', { name: 'Caută o grindă' });
};

beforeEach(() => act(() => {
  golesteDeschise();
  mergiLa('start');
}));

test('căutarea merge după nume, etichete, etaj și stare; ordinea e pe etaje, de sus în jos', () => {
  const toate = inOrdine({ grinzi: GRINZI, etaje: ['E2', 'E1'] });
  expect(toate.map((x) => x.id)).toEqual(['g3', 'g4', 'g1', 'g2']);
  expect(cauta(toate, 'b12', 'toate').map((x) => x.id)).toEqual(['g3', 'g1']);
  expect(cauta(toate, 'ax e1', 'toate').map((x) => x.id)).toEqual(['g1']);
  expect(cauta(toate, '', 'nu').map((x) => x.id)).toEqual(['g2']);
  expect(peAlteEtaje(GRINZI[0], GRINZI).map((x) => x.id)).toEqual(['g3']);
});

test('lista arată toate grinzile, pe etaje, cu starea lor', async () => {
  cuGrinzi();
  await deschide();
  expect(randuri()).toEqual(['B12 + B13', 'B7', 'Grinda Ax 5', 'B40']);
  expect(screen.getByRole('option', { name: /Necalculată.*B12 \+ B13/ })).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Nu trec 1' }));
  expect(randuri()).toEqual(['B40']);
});

test('se caută și se deschide din tastatură', async () => {
  cuGrinzi();
  const camp = await deschide();
  fireEvent.keyDown(camp, { key: 'ArrowDown' }); // de la grinda de pe ecran la următoarea
  expect(within(screen.getByRole('listbox')).getByRole('option', { selected: true }).textContent).toContain('B40');
  fireEvent.change(camp, { target: { value: 'b7' } });
  fireEvent.keyDown(camp, { key: 'Enter' });
  expect(locCurent()).toEqual({ ecran: 'grinda', parametri: { id: 'g4' } });
  await waitFor(() => expect(screen.queryByRole('listbox')).toBeNull());
});

test('grinzile deschise se văd sus și se pot scoate', async () => {
  cuGrinzi();
  act(() => ['g2', 'sters', 'g4'].forEach(tineMinte));
  await deschide();
  const deschise = screen.getByRole('region', { name: 'Deschise' });
  expect(within(deschise).getAllByRole('button').filter((b) => !b.getAttribute('aria-label'))).toHaveLength(3);
  fireEvent.click(within(deschise).getByRole('button', { name: 'Scoate B40 E1 din cele deschise' }));
  expect(within(deschise).queryByText('B40')).toBeNull();
});

test('numele propriu se dă pe toate etajele sau numai aici', async () => {
  const p = cuGrinzi({ 'grinda.redenumeste': 2 });
  await screen.findByRole('button', { name: 'Grinda Ax 5' });
  act(() => cere('redenumeste'));
  const camp = await screen.findByRole<HTMLInputElement>('textbox', { name: 'Nume' });
  expect(camp.value).toBe('Grinda Ax 5');
  fireEvent.change(camp, { target: { value: 'Grinda Ax 7' } });
  fireEvent.click(screen.getByRole('checkbox', { name: /1 grindă cu aceleași etichete/ }));
  fireEvent.click(screen.getByRole('button', { name: 'Salvează numele' }));
  await waitFor(() => expect(p.date('grinda.redenumeste')).toEqual([{ id: 'g1', nume: 'Grinda Ax 7', toate_etajele: false }]));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
});

test('revenirea la etichete trimite numele gol', async () => {
  const p = cuGrinzi({ 'grinda.redenumeste': 1 });
  fireEvent.click(await screen.findByRole('button', { name: 'Redenumește grinda' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Revino la etichete' }));
  await waitFor(() => expect(p.date('grinda.redenumeste')).toEqual([{ id: 'g1', nume: '', toate_etajele: true }]));
});
