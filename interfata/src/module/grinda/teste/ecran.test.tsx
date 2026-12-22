import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { EroarePunte } from '@/api/punte';
import { cere } from '../cereri';
import { detalii, monteaza } from './pregatire';

const peSchita = (nume: RegExp) => screen.findByRole('button', { name: nume });
const panoul = () => screen.getByRole('complementary');

test('arată deschiderile, schița, rezultatele și datele grinzii', async () => {
  monteaza();
  expect(await screen.findByRole('heading', { name: 'G1' })).toBeTruthy();
  expect(within(screen.getByRole('navigation', { name: 'Deschiderile grinzii' })).getAllByRole('button')).toHaveLength(3);
  expect(await peSchita(/^Armătura, D1 câmp/)).toBeTruthy();
  expect(screen.getByRole('button', { name: /^MRd \/ MEd, D1 reazem stânga: \d\.\d\d, trece$/ })).toBeTruthy();
  expect(within(panoul()).getByRole('heading', { name: 'Datele grinzii' })).toBeTruthy();
});

test('Enter pe un text deschide editorul, cu focusul pe numărul de bare', async () => {
  monteaza();
  fireEvent.keyDown(await peSchita(/^Armătura, D1 câmp/), { key: 'Enter' });
  const n = await screen.findByRole('textbox', { name: 'Rândul 1, grupa 1, numărul de bare' });
  await waitFor(() => expect(document.activeElement).toBe(n));
});

test('schimbarea barelor se trimite o singură dată, după pauză', async () => {
  const p = monteaza({ 'grinda.seteaza_armare': [] });
  fireEvent.click(await peSchita(/^Armătura, D1 câmp/));
  const creste = await screen.findByRole('button', { name: 'Rândul 1, grupa 1, numărul de bare: crește' });
  const { n, d } = detalii.deschideri[0].armare.jos.randuri[0][0];
  fireEvent.click(creste);
  fireEvent.click(creste);
  expect(p.date('grinda.seteaza_armare')).toHaveLength(0);
  await waitFor(() => expect(p.date('grinda.seteaza_armare')).toEqual([{ id: 'g1', deschidere: 0, sectiune: 'jos', randuri: [[{ n: n + 2, d }]] }]));
});

test('cel mult 2 rânduri și 3 grupe pe rând', async () => {
  monteaza({ 'grinda.seteaza_armare': [] });
  fireEvent.click(await peSchita(/^Armătura, D1 câmp/));
  const grupa = async () => fireEvent.click((await screen.findAllByRole('button', { name: 'Grupă' }))[0]);
  await grupa();
  await grupa();
  expect(screen.queryByRole('button', { name: 'Grupă' })).toBeNull();
  fireEvent.click(screen.getByRole('button', { name: 'Rândul 2' }));
  expect(screen.queryByRole('button', { name: 'Rândul 3' })).toBeNull();
});

test('o armare refuzată revine la cea din program', async () => {
  monteaza({ 'grinda.seteaza_armare': () => { throw new EroarePunte('armare', 'Barele nu încap.'); } });
  fireEvent.click(await peSchita(/^Armătura, D1 câmp/));
  const n = await screen.findByRole<HTMLInputElement>('textbox', { name: 'Rândul 1, grupa 1, numărul de bare' });
  const vechi = n.value;
  fireEvent.click(screen.getByRole('button', { name: 'Rândul 1, grupa 1, numărul de bare: crește' }));
  expect(n.value).toBe(String(Number(vechi) + 1));
  await waitFor(() => expect(n.value).toBe(vechi));
});

test('un câmp golit fără sens revine; Enter trimite valoarea cu virgulă', async () => {
  const p = monteaza({ 'grinda.seteaza_geometrie': () => null });
  fireEvent.click(await screen.findByRole('button', { name: /^D1/ }));
  const L = await screen.findByRole<HTMLInputElement>('textbox', { name: /^L \(ax la ax\)/ });
  fireEvent.change(L, { target: { value: '' } });
  fireEvent.blur(L);
  expect(L.value).toBe('5');
  fireEvent.change(L, { target: { value: '5,25' } });
  fireEvent.keyDown(L, { key: 'Enter' });
  await waitFor(() => expect(p.date('grinda.seteaza_geometrie')).toEqual([{ id: 'g1', deschidere: 0, valori: { L: 5.25 } }]));
});

test('redistribuirea reazem → câmp din tastatură, în procente', async () => {
  const p = monteaza({ 'redistribuiri.camp': [] });
  fireEvent.click(await screen.findByRole('button', { name: /^MRd \/ MEd, D1 reazem stânga/ }));
  fireEvent.change(await screen.findByRole('slider'), { target: { value: '5' } });
  await waitFor(() => expect(p.date('redistribuiri.camp')).toEqual([{ id: 'g1', deschidere: 0, fata: 'st', delta: 0.05 }]));
});

test('modulele oprite dispar de pe ecran', async () => {
  monteaza({}, { module: { propunere: false, redistribuire_camp: false, redistribuire_reazeme: false, redistribuire_plan: false, redistribuire_verticala: false } });
  await peSchita(/^Armătura, D1 câmp/);
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Propune armarea' })).toBeNull());
  expect(screen.queryByRole('button', { name: 'Redistribuiri' })).toBeNull();
  expect(document.querySelector('.maner')).toBeNull();
});

test('comanda de calcul ajunge la grinda deschisă', async () => {
  const p = monteaza({ 'grinda.calculeaza': [detalii.rezumat] as never });
  await peSchita(/^Armătura, D1 câmp/);
  cere('calculeaza');
  await waitFor(() => expect(p.date('grinda.calculeaza')).toEqual([{ ids: ['g1'] }]));
});

test('Exportă schița salvează vederea de pe ecran, iar Ctrl+E reia ultimul format', async () => {
  const p = monteaza({ 'grinda.exporta_desen': 'G1.pdf' });
  await peSchita(/^Armătura, D1 câmp/);
  const trimise = () => p.date('grinda.exporta_desen');
  const vedere = { id: 'g1', vedere: 'ansamblu', deschidere: null };
  cere('exporta');
  await waitFor(() => expect(trimise()).toEqual([{ ...vedere, format: 'pdf' }]));
  fireEvent.click(screen.getByRole('button', { name: 'PNG (imagine)', hidden: true }));
  await waitFor(() => expect(trimise()).toHaveLength(2));
  cere('exporta');
  await waitFor(() => expect(trimise().slice(1)).toEqual([{ ...vedere, format: 'png' }, { ...vedere, format: 'png' }]));
});

test('deschiderile spun verificarea care decide', async () => {
  const deschideri = detalii.deschideri.map((d, i) => ({ ...d, verificare: i ? 'moment' as const : 'taiere' as const }));
  monteaza({ 'grinda.detalii': { ...detalii, deschideri } });
  expect((await screen.findByRole('button', { name: /^D1/ })).textContent).toContain('tăiere');
});

test('proiect gol, grindă dispărută și eroare: mesaje clare', async () => {
  monteaza({}, { grinzi: [] });
  expect(await screen.findByText('Proiectul nu are grinzi')).toBeTruthy();
});
test('grinda ștearsă', async () => {
  monteaza({}, { id: 'alta' });
  expect(await screen.findByText('Grinda nu mai este în proiect')).toBeTruthy();
});
test('eroarea de la calcul se citește și se poate reîncerca', async () => {
  monteaza({ 'grinda.detalii': () => { throw new EroarePunte('x', 'Fișierul e deteriorat.'); } });
  expect(await screen.findByText('Fișierul e deteriorat.')).toBeTruthy();
  expect(screen.getByRole('button', { name: 'Încearcă din nou' })).toBeTruthy();
});
