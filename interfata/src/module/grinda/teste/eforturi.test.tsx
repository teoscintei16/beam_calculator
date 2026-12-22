import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test } from 'vitest';
import { cere } from '../cereri';
import { monteaza } from './pregatire';

const comuta = async (nume: string) => fireEvent.click(await screen.findByRole('button', { name: nume }));
const diagramele = () => screen.findByRole('group', { name: /^Diagramele de eforturi/ });
// alegerea se ține minte între ecrane, deci și între teste
afterEach(async () => {
  const armare = screen.queryByRole('button', { name: 'Armare' });
  if (armare) fireEvent.click(armare);
});

test('Eforturi cere diagramele, iar alegerea rămâne la grinda următoare', async () => {
  const p = monteaza();
  await comuta('Eforturi');
  expect(await diagramele()).toBeTruthy();
  expect(p.date('grinda.desen').at(-1)).toMatchObject({ vedere: 'eforturi', deschidere: null });
  expect(document.querySelector('[data-maner]')).toBeNull();
  cleanup();
  monteaza();
  expect(await diagramele()).toBeTruthy();
});

test('o deschidere aleasă își arată numai diagramele ei', async () => {
  const p = monteaza();
  await comuta('Eforturi');
  fireEvent.click(await screen.findByRole('button', { name: /^D2/ }));
  await waitFor(() => expect(p.date('grinda.desen').at(-1)).toMatchObject({ vedere: 'eforturi', deschidere: 1 }));
});

test('un raport de pe diagramă deschide editorul armăturii', async () => {
  monteaza();
  await comuta('Eforturi');
  fireEvent.click(within(await diagramele()).getByRole('button', { name: /^MRd \/ MEd, D1 câmp/ }));
  expect(await screen.findByRole('textbox', { name: 'Rândul 1, grupa 1, numărul de bare' })).toBeTruthy();
});

test('exportul trimite vederea de pe ecran', async () => {
  const p = monteaza({ 'grinda.exporta_desen': 'G1.pdf' });
  await comuta('Eforturi');
  await diagramele();
  cere('exporta');
  await waitFor(() => expect(p.date('grinda.exporta_desen')).toMatchObject([{ vedere: 'eforturi', deschidere: null }]));
});

test('cu modulul oprit nu apare nici comutarea, nici diagrama aleasă înainte', async () => {
  monteaza();
  await comuta('Eforturi');
  await diagramele();
  cleanup();
  const p = monteaza({}, { module: { diagrame: false } });
  expect(await screen.findByRole('group', { name: /^Schița armării/ })).toBeTruthy();
  expect(screen.queryByRole('button', { name: 'Eforturi' })).toBeNull();
  expect(p.date('grinda.desen').every((c) => (c as { vedere: string }).vedere === 'ansamblu')).toBe(true);
  cleanup();
  monteaza(); // comutarea revine, ca testele următoare să pornească de la armare
  await diagramele();
});
