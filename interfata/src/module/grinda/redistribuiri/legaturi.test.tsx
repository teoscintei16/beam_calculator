import { useState } from 'react';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { expect, test } from 'vitest';
import { primesteLucrare, type StareLucrare } from '@/api/lucrari';
import type { AnalizaRedistribuire, DesenLegaturi, GrindaLegata } from '@/api/tipuri';
import { locCurent, mergiLa } from '@/comune/navigare';
import { arata, punteSimulata } from '@/teste/punteSimulata';
import { detalii } from '../teste/pregatire';
import { rezumatLegaturi } from './cuvinte';
import { PanouRedistribuiri } from './PanouRedistribuiri';
import proba from './proba.json';

const legaturi = proba as unknown as DesenLegaturi;
const FARA = { ...legaturi, mutat: 0 };
const analiza: AnalizaRedistribuire = { necesara: true, aplicabila: true, text: 'textul complet', avertizari: ['De verificat stâlpii.'] };

function panou(raspunsuri: Parameters<typeof punteSimulata>[0] = {}) {
  mergiLa('grinda', { id: 'g1' });
  const p = punteSimulata({
    'aplicatie.stare': { module: {}, setari: {} } as never,
    'redistribuiri.stare': { reazeme: [], camp: [], plan: false, verticala: false, manuala: false, factori: [] },
    'redistribuiri.analiza_verticala': analiza,
    'redistribuiri.desen': (c) => (c.sursa === 'analiza' ? legaturi : FARA),
    ...raspunsuri,
  });
  arata(<PanouRedistribuiri detalii={detalii} />);
  return (nume: string) => p.apeluri.filter((a) => a.nume === nume).map((a) => a.date);
}
const analizeaza = async () => fireEvent.click((await screen.findAllByRole('button', { name: 'Analizează' }))[1]);

test('analiza arată desenul și rezumatul, iar textul rămâne sub Detalii', async () => {
  const date = panou();
  await analizeaza();
  expect(await screen.findByText('Cedează E2 16.0 kNm. Preiau E3 8.0, E1 8.0 kNm.')).toBeTruthy();
  expect(screen.getByText('De verificat stâlpii.')).toBeTruthy();
  expect(screen.getByText('textul complet').closest('details')?.open).toBe(false);
  expect(date('redistribuiri.desen').at(-1)).toMatchObject({ directie: 'verticala', sursa: 'analiza' });
});

test('clic pe altă grindă o deschide; pe cea aleasă nu face nimic', async () => {
  panou();
  await analizeaza();
  fireEvent.click(await screen.findByRole('button', { name: 'E2: cedează 16.0 kNm' }));
  expect(locCurent().parametri.id).toBe('g1');
  fireEvent.click(screen.getByRole('button', { name: 'E3: preia 8.0 kNm. Deschide grinda' }));
  expect(locCurent().parametri.id).toBe('g2');
});

test('desenul se mărește într-un dialog', async () => {
  panou();
  await analizeaza();
  fireEvent.click(await screen.findByRole('button', { name: 'Mărește desenul' }));
  const dialog = await screen.findByRole('dialog', { name: 'Redistribuire pe verticală' });
  fireEvent.keyDown(await within(dialog).findByRole('button', { name: /^E1: preia/ }), { key: 'Enter' });
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(locCurent().parametri.id).toBe('g3');
});

test('ce e deja aplicat se vede și pe grinda care preia', async () => {
  panou({ 'redistribuiri.desen': (c) => (c.directie === 'verticala' ? legaturi : FARA) });
  expect(await screen.findByText('Pe verticală, aplicat')).toBeTruthy();
  expect(screen.queryByText('În plan, aplicat')).toBeNull();
});

test('căutarea automată spune ce face și se poate opri', async () => {
  const l: StareLucrare = { id: 'l-automat', nume: 'redistribuiri.automat', stare: 'ruleaza', k: 1, n: 4, text: 'Se rearmează B21 / E3', eroare: null };
  const date = panou({ 'redistribuiri.automat': l as never, 'lucrari.opreste': true as never });
  fireEvent.click(await screen.findByRole('button', { name: 'Caută automat' }));
  expect((await screen.findByRole('status')).textContent).toBe('Se rearmează B21 / E3');
  fireEvent.click(screen.getByRole('button', { name: 'Oprește' }));
  await waitFor(() => expect(date('lucrari.opreste')).toEqual([{ id: 'l-automat' }]));
  primesteLucrare({ ...l, stare: 'anulata' });
  expect(await screen.findByRole('button', { name: 'Caută automat' })).toBeTruthy();
});

test('rezumatul scurtează listele lungi', () => {
  const g = (titlu: string, cedat: number, preluat: number): GrindaLegata => ({ id: titlu, titlu, etaj: 'E3', cedat, preluat, factor_minim: 1, factor_maxim: 1 });
  const grinzi = [g('B1', 30, 0), ...[2, 9, 6, 5, 8].map((v, i) => g(`B${i + 2}`, 0, v))];
  expect(rezumatLegaturi({ grinzi, mutat: 30 }, 'plan')).toBe('Cedează B1 30.0 kNm. Preiau 5 grinzi, cel mult 9.0 kNm una (B3).');
  expect(rezumatLegaturi({ grinzi: [], mutat: 0 }, 'plan')).toBe('Nu se mută niciun moment.');
});

test('după o modificare a grinzii, analiza veche dispare', async () => {
  punteSimulata({
    'aplicatie.stare': { module: {}, setari: {} } as never,
    'redistribuiri.stare': { reazeme: [], camp: [], plan: false, verticala: false, manuala: false, factori: [] },
    'redistribuiri.analiza_verticala': analiza,
    'redistribuiri.desen': (c) => (c.sursa === 'analiza' ? legaturi : FARA),
  });
  const CuRevizie = () => {
    const [revizie, setRevizie] = useState(detalii.revizie);
    return <><button onClick={() => setRevizie(revizie + 1)}>modifică</button><PanouRedistribuiri detalii={{ ...detalii, revizie }} /></>;
  };
  arata(<CuRevizie />);
  await analizeaza();
  expect(await screen.findByRole('button', { name: 'Aplică și rearmează' })).toBeTruthy();
  fireEvent.click(screen.getByText('modifică'));
  expect(screen.queryByRole('button', { name: 'Aplică și rearmează' })).toBeNull();
});
