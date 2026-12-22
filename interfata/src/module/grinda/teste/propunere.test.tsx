import { act, fireEvent, screen, waitFor } from '@testing-library/react';
import { expect, test } from 'vitest';
import { primesteLucrare, type StareLucrare } from '@/api/lucrari';
import { EroarePunte } from '@/api/punte';
import type { RezultatPropunere, VariantaPropunere } from '@/api/tipuri';
import { ansamblu, detalii, monteaza } from './pregatire';

const varianta = (index: number, ok: boolean, propus: string): VariantaPropunere => ({
  index, profil: `P${index + 1}`, ok, rezumat: { ...detalii.rezumat, stare: ok ? 'ok' : 'nu' } as VariantaPropunere['rezumat'],
  zone: [{ eticheta: 'Câmp D1', fete: [{ deschidere: 0, sectiune: 'jos' }], acum: '3Ø16', propus, As_acum: 603, As: 804, M_Ed: 80, M_Rd: 100, raport: 1.25, schimbata: true }],
  etrieri: [], verificari: [], metrici: { bare: 12, familii: 1, randuri: 1, diametru_maxim: 16, arie: 2400 }, diferente: [],
}) as unknown as VariantaPropunere;
const gasita: RezultatPropunere = { id: 'g1', stare: 'ok', variante: [varianta(0, true, '4Ø16'), varianta(1, false, '5Ø14')], mesaje: [], diagnostic: [], timp: 0.2 } as unknown as RezultatPropunere;

let numar = 0;
/** Căutarea merge în fundal: se termină când testul cheamă `gata`. */
function cuPropunere(rezultat: RezultatPropunere, alte: Parameters<typeof monteaza>[0] = {}) {
  const lucrare: StareLucrare = { id: `l${++numar}`, nume: 'propunere.grinda', stare: 'ruleaza', k: 0, n: 1, text: '', eroare: null };
  const p = monteaza({ 'propunere.grinda': lucrare as never, 'propunere.desen': ansamblu, ...alte });
  const gata = () => act(async () => primesteLucrare({ ...lucrare, stare: 'gata', rezultat }));
  return { ...p, gata };
}
const porneste = async (p: ReturnType<typeof cuPropunere>) => {
  fireEvent.click(await screen.findByRole('button', { name: 'Propune armarea' }));
  await waitFor(() => expect(p.date('propunere.grinda')).toHaveLength(1));
  await p.gata();
};

test('varianta se previzualizează pe schiță și se aplică', async () => {
  const p = cuPropunere(gasita, { 'propunere.aplica': detalii.rezumat });
  await porneste(p);
  expect(await screen.findByText('4Ø16')).toBeTruthy();
  expect(screen.getByText('Previzualizare: varianta 1, neaplicată')).toBeTruthy();
  expect(p.date('propunere.desen')[0]).toMatchObject({ id: 'g1', varianta: 0, vedere: 'ansamblu' });
  expect(document.querySelectorAll('.zona.schimbata')).toHaveLength(1);
  fireEvent.click(screen.getByText('Acum'));
  expect(await screen.findByText('Armătura de acum')).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Aplică' }));
  await waitFor(() => expect(p.date('propunere.aplica')).toEqual([{ id: 'g1', varianta: 0 }]));
  await waitFor(() => expect(screen.queryByText('4Ø16')).toBeNull());
});

test('o variantă care nu trece nu se poate aplica', async () => {
  const p = cuPropunere(gasita);
  await porneste(p);
  fireEvent.click(await screen.findByRole('radio', { name: /Varianta 2/ }));
  expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Aplică' }).disabled).toBe(true);
});

test('proiect schimbat între timp: propunerea veche dispare', async () => {
  const p = cuPropunere(gasita, { 'propunere.aplica': () => { throw new EroarePunte('proiect_schimbat', 'Proiectul s-a schimbat.'); } });
  await porneste(p);
  fireEvent.click(await screen.findByRole('button', { name: 'Aplică' }));
  expect(await screen.findByRole('button', { name: 'Caută armătura' })).toBeTruthy();
});

test('fără soluție: oferă redistribuirea, niciodată o secțiune mai mare', async () => {
  const p = cuPropunere({ ...gasita, stare: 'insuficient', variante: [], mesaje: ['Lipsesc 40 mm² la D1.'] } as RezultatPropunere);
  await porneste(p);
  expect(await screen.findByText('Lipsesc 40 mm² la D1.')).toBeTruthy();
  expect(document.body.textContent).not.toMatch(/(mări|mare).{0,20}secțiun|secțiun.{0,20}mai mare/i);
  fireEvent.click(screen.getByRole('button', { name: 'Caută cu redistribuire în câmp' }));
  await waitFor(() => expect(p.date('propunere.grinda').at(-1)).toEqual({ id: 'g1', cu_redistribuire_camp: true }));
});
