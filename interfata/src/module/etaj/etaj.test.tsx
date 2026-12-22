import { act, fireEvent, renderHook, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, test, vi } from 'vitest';
import type { LantPlan, PlanEtaj, RezumatGrinda } from '@/api/tipuri';
import { EroarePunte, type Da } from '@/api/punte';
import type { Context } from '@/comune/modul';
import { locCurent, mergiLa } from '@/comune/navigare';
import { useNotificari } from '@/comune/notificari';
import { arata, punteSimulata } from '@/teste/punteSimulata';
import { cereEtaj } from './cereri';
import { EcranEtaj } from './EcranEtaj';
import modul from './modul';

beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class { observe() {} disconnect() {} });
  document.documentElement.dataset.animatii = 'fara';
  mergiLa('etaj');
});

const lant = (id: string, titlu: string, y: number): LantPlan => ({
  id, titlu, bare: [id], a: [0, y], b: [5, y], lungime: 5, deschideri: 1, din_regula: false, fortat: false, avertizari: [],
});
const plan: PlanEtaj = {
  etaj: 'E1', etaje: ['E2', 'E1'], sursa: 'etabs', limite: [0, 0, 5, 4], pereti: [], stalpi: [],
  bare: [
    { nume: '1', eticheta: 'B1', sectiune: 'G', a: [0, 0], b: [5, 0], ignorata: false },
    { nume: '2', eticheta: 'B2', sectiune: 'G', a: [0, 4], b: [5, 4], ignorata: false },
  ],
  lanturi: [lant('1', 'B1', 0), lant('2', 'B2', 4)],
};
const grinda = { id: 'g1', titlu: 'B1', etaj: 'E1', lant_id: '1', sectiune: '300 × 600', stare: 'nu', raport: 0.934, verificare: 'taiere', deschideri: [] } as unknown as RezumatGrinda;
const etabs = {
  conectat: true, fisier: 'model.EDB', pid: 1, etaje: ['E2', 'E1'], combinatii: ['ENVE', 'GS', 'SX100'], analizat: true,
  combinatie_seismica: 'ENVE', combinatie_gravitationala: 'GS',
};

function monteaza(alte: Parameters<typeof punteSimulata>[0] = {}) {
  const punte = punteSimulata({
    'etaj.plan': plan,
    'proiect.stare': { grinzi: [grinda], etaje: ['E2', 'E1'], schimbate: [], istoric: {} } as unknown as Da<'proiect.stare'>,
    'aplicatie.stare': { module: { propunere_tot: true }, setari: { 'etabs.ductilitate_secundare': 'DCM' } } as unknown as Da<'aplicatie.stare'>,
    'etabs.stare': etabs as Da<'etabs.stare'>,
    'etabs.verifica_combinatii': { lipsa: ['SX100'], avertizari: [] },
    ...alte,
  });
  arata(<EcranEtaj parametri={{}} />);
  return punte;
}
const pePlan = (nume: RegExp) => screen.findByRole('button', { name: nume });

test('planul spune starea fiecărei grinzi, cu raportul rotunjit în jos', async () => {
  monteaza();
  expect(await pePlan(/^B1, nu trece, raport 0\.93$/)).toBeTruthy();
  expect(await pePlan(/^B2, neimportată$/)).toBeTruthy();
  expect(screen.getByText('2 grinzi, 1 în proiect')).toBeTruthy();
});

test('alegerea arată detaliile, iar Enter deschide grinda', async () => {
  monteaza();
  const g = await pePlan(/^B1, nu trece/);
  fireEvent.click(g);
  expect(await screen.findByRole('button', { name: 'Deschide grinda' })).toBeTruthy();
  fireEvent.keyDown(g, { key: 'Enter' });
  await waitFor(() => expect(locCurent()).toEqual({ ecran: 'grinda', parametri: { id: 'g1' } }), { timeout: 3000 });
});

test('dublu clic în listă deschide grinda, fără ca rândul să se mute la primul clic', async () => {
  monteaza();
  const rand = await screen.findByRole('button', { name: /^B1\s*5\.00 m/ });
  fireEvent.click(rand, { detail: 1 });
  expect(rand.getAttribute('aria-expanded')).toBe('true');
  fireEvent.click(rand, { detail: 2 });
  expect(rand.getAttribute('aria-expanded')).toBe('true'); // al doilea clic nu o închide înainte de deschidere
  fireEvent.doubleClick(rand);
  await waitFor(() => expect(locCurent()).toEqual({ ecran: 'grinda', parametri: { id: 'g1' } }), { timeout: 3000 });
});

test('spune când rezultatele salvate erau mai bune decât cele de acum', async () => {
  monteaza({ 'proiect.stare': { grinzi: [grinda], etaje: ['E1'], schimbate: ['B1'], istoric: {} } as unknown as Da<'proiect.stare'> });
  expect(await screen.findByText(/1 grindă are acum un rezultat mai slab decât la salvare/)).toBeTruthy();
});

test('importul arată combinațiile lipsă și le poate lua în calcul', async () => {
  const punte = monteaza({ 'etabs.combinatii': { lipsa: [], avertizari: [] } });
  fireEvent.click(await screen.findByRole('button', { name: 'Importă restul' }));
  expect(await screen.findByText(/ENVE nu cuprinde/)).toBeTruthy();
  expect(screen.getByRole('button', { name: 'DCM' }).getAttribute('aria-pressed')).toBe('true'); // din setări
  fireEvent.click(screen.getByRole('checkbox'));
  fireEvent.click(screen.getByRole('button', { name: 'Importă' }));
  await waitFor(() => expect(punte.apeluri.find((a) => a.nume === 'etabs.combinatii')?.date).toEqual({ seismica: 'ENVE; SX100', gravitationala: 'GS' }));
  await waitFor(() => expect(punte.apeluri.find((a) => a.nume === 'etabs.importa')?.date).toEqual({ lanturi: [{ id: '2', etaj: 'E1' }], ductilitate: 'DCM', inlocuieste: false }));
});

test('importul etajului se poate extinde la toate etajele', async () => {
  const punte = monteaza({ 'etabs.combinatii': { lipsa: [], avertizari: [] } });
  fireEvent.click(await screen.findByRole('button', { name: 'Importă restul' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Toate etajele (2)' }));
  expect(screen.getByRole('dialog', { name: 'Importă toate etajele' })).toBeTruthy();
  fireEvent.click(screen.getByRole('button', { name: 'Importă' }));
  await waitFor(() => expect(punte.apeluri.find((a) => a.nume === 'etabs.importa')?.date).toMatchObject({ lanturi: null }));
});

test('grinda deschisă se recitește fără să plece de pe ecranul ei', async () => {
  let citita = false;
  const punte = monteaza({
    'proiect.stare': () => ({ grinzi: [{ ...grinda, raport: citita ? 1.2 : 0.934 }], etaje: ['E1'], schimbate: [], istoric: {} }) as unknown as Da<'proiect.stare'>,
    'etabs.reciteste': () => {
      citita = true;
      return { id: 'L10', nume: 'etabs.reciteste', stare: 'gata', k: 1, n: 1, text: '', eroare: null, rezultat: { adaugate: 0, sarite: 0, inlocuite: 1, erori: [], ids: ['g1'] } } as never;
    },
  });
  const comanda = modul.comenzi?.({ proiect: { etaje: [], grinzi: [{ id: 'g1', titlu: 'B1', sursa: 'etabs' }] }, aplicatie: { module: {}, etabs: { conectat: true } } } as unknown as Context).find((c) => c.id === 'reciteste-grinda');
  act(() => mergiLa('grinda', { id: 'g1' }));
  const { result: notificari } = renderHook(() => useNotificari());
  act(() => comanda?.f());
  await waitFor(() => expect(notificari.current.map((n) => n.text)).toContain('B1: recitită din ETABS, raport 0.93 → 1.20'));
  expect(locCurent().ecran).toBe('grinda');
  expect(punte.apeluri).toContainEqual({ nume: 'etabs.reciteste', date: { ids: ['g1'] } });
});

test('legarea barelor cere două bare și trimite numele lor', async () => {
  const punte = monteaza({ 'etaj.compune': lant('1+2', 'B1 + B2', 0), 'etaj.leaga': [['B1', 'B2']] });
  fireEvent.click(await screen.findByRole('button', { name: 'Leagă bare' }));
  const buton = screen.getByRole('button', { name: 'Leagă' }) as HTMLButtonElement;
  expect(buton.disabled).toBe(true);
  for (const b of ['Bara B1', 'Bara B2']) fireEvent.click(screen.getByRole('checkbox', { name: b }));
  fireEvent.click(buton);
  await waitFor(() => expect(punte.apeluri.find((a) => a.nume === 'etaj.leaga')?.date).toEqual({ bare: ['1', '2'] }));
});

test('PgUp trece la etajul vecin', async () => {
  monteaza();
  await pePlan(/^B1, nu trece/);
  fireEvent.keyDown(window, { key: 'PageUp' });
  expect(locCurent().parametri.etaj).toBe('E2');
});

test('grinda aleasă se șterge fără întrebări', async () => {
  const punte = monteaza({ 'grinda.sterge': 1 });
  fireEvent.click(await pePlan(/^B1, nu trece/));
  fireEvent.click(await screen.findByRole('button', { name: 'Șterge din proiect' }));
  await waitFor(() => expect(punte.apeluri).toContainEqual({ nume: 'grinda.sterge', date: { ids: ['g1'] } }));
});

test('recitirea arată ce s-a schimbat', async () => {
  let citiri = 0;
  const stare = () =>
    ({ grinzi: [{ ...grinda, raport: citiri ? 1.2 : 0.934, stare: citiri ? 'ok' : 'nu' }], etaje: ['E1'], schimbate: [], istoric: {} }) as unknown as Da<'proiect.stare'>;
  const punte = monteaza({
    'proiect.stare': stare,
    'etabs.reciteste': () => {
      citiri += 1;
      const rezultat = { adaugate: 0, sarite: 0, inlocuite: 1, erori: ['B7: bara lipsește'], ids: ['g1'] };
      return { id: 'L9', nume: 'etabs.reciteste', stare: 'gata', k: 1, n: 1, text: '', eroare: null, rezultat } as never;
    },
  });
  fireEvent.click(await screen.findByRole('button', { name: 'Recitește' }));
  const dialog = await screen.findByRole('dialog', { name: 'Recitite din ETABS, cu schimbări' });
  expect(dialog.textContent).toContain('1.20');
  expect(screen.getByRole('alert').textContent).toContain('B7');
  expect(punte.apeluri).toContainEqual({ nume: 'etabs.reciteste', date: { ids: ['g1'] } });
});

test('o propunere depășită se poate cere din nou, din același dialog', async () => {
  let cautari = 0;
  const punte = monteaza({
    'propunere.tot': () => {
      cautari += 1;
      const rezultat = { revizie: 1, total: 1, verificate: 1, schimbate: 1, redistribuiri_eliminate: false,
        grinzi: [{ id: 'g1', titlu: 'B1', etaj: 'E1', ok: true, text: '', inainte: grinda, dupa: { ...grinda, raport: 1.05, stare: 'ok' }, schimbari: ['jos: 3Φ18'] }] };
      return { id: `T${cautari}`, nume: 'propunere.tot', stare: 'gata', k: 1, n: 1, text: '', eroare: null, rezultat } as never;
    },
    'propunere.aplica_tot': () => {
      if (cautari === 1) throw new EroarePunte('proiect_schimbat', 'Proiectul s-a schimbat după propunere.');
      return [];
    },
  });
  fireEvent.click(await screen.findByRole('button', { name: 'Propune armarea' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Aplică' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Propune din nou' }));
  fireEvent.click(await screen.findByRole('button', { name: 'Aplică' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(punte.apeluri.filter((a) => a.nume === 'propunere.tot').map((a) => a.date)).toEqual([{ ids: ['g1'] }, { ids: ['g1'] }]);
});

test('comanda din paletă deschide formularul grinzii noi și apoi grinda', async () => {
  const punte = monteaza({ 'grinda.adauga_manuala': { ...grinda, id: 'nou' } });
  await pePlan(/^B1, nu trece/);
  act(() => cereEtaj('grinda-noua'));
  fireEvent.change(await screen.findByLabelText('Numele grinzii'), { target: { value: 'G7' } });
  fireEvent.change(screen.getByLabelText('Lungimea unei deschideri, m'), { target: { value: '4,5' } });
  fireEvent.click(screen.getByRole('button', { name: 'Adaugă grinda' }));
  await waitFor(() => expect(locCurent()).toEqual({ ecran: 'grinda', parametri: { id: 'nou' } }));
  expect(punte.apeluri).toContainEqual({ nume: 'grinda.adauga_manuala', date: { titlu: 'G7', etaj: 'E1', numar: 1, lungime: 4.5 } });
});

test('cererea făcută din alt ecran ajunge la deschiderea etajului', async () => {
  mergiLa('start');
  cereEtaj('ignorate');
  const punte = monteaza({
    'etaj.ignorate': { sabloane: ['dummy*'], sectiuni: [{ nume: 'G30', bare: 2, ignorata: false }, { nume: 'dummy1', bare: 1, ignorata: true }] },
    'etaj.seteaza_ignorate': { sabloane: [], sectiuni: [] },
  });
  fireEvent.click(await screen.findByRole('checkbox', { name: 'G30 (2 bare)' }));
  expect((screen.getByRole('checkbox', { name: /dummy1/ }) as HTMLInputElement).disabled).toBe(true);
  fireEvent.click(screen.getByRole('button', { name: 'Aplică' }));
  await waitFor(() => expect(punte.apeluri).toContainEqual({ nume: 'etaj.seteaza_ignorate', date: { sabloane: ['dummy*', 'G30'] } }));
});

test('în fereastră îngustă acțiunile secundare trec în meniu', async () => {
  vi.stubGlobal('matchMedia', () => ({ matches: false, addEventListener() {}, removeEventListener() {} }));
  monteaza();
  const buton = await screen.findByRole('button', { name: 'Grindă nouă' });
  expect(buton.closest('.ui-menu-content')).toBeTruthy();
  vi.unstubAllGlobals();
});

test('paleta oferă comenzile proiectului numai când au rost', () => {
  const comenzi = (conectat: boolean, grinzi: unknown[]) =>
    modul.comenzi?.({ proiect: { etaje: [], grinzi }, aplicatie: { module: { propunere_tot: true }, etabs: { conectat } } } as unknown as Context) ?? [];
  expect(comenzi(false, []).map((c) => c.id)).toEqual(['grinda-noua', 'bare-ignorate']);
  const toate = comenzi(true, [{ id: 'g', sursa: 'etabs' }]);
  expect(toate.map((c) => c.id)).toEqual(['grinda-noua', 'bare-ignorate', 'schite-etaj', 'schite-tot', 'calculeaza-tot', 'sterge-grinda', 'propune-tot', 'reciteste', 'reciteste-grinda']);
  expect(toate.flatMap((c) => c.tasta ?? [])).toEqual(['Ctrl+M', 'Shift+F5']);
});

test('schițele etajului se exportă din meniu și din paletă', async () => {
  const lucrare = () => ({ id: 'x', nume: 'grinda.exporta_desene', stare: 'gata', k: 1, n: 1, text: '', eroare: null, rezultat: { cale: 'C:/d/s.pdf', grinzi: 1, nedesenate: [] } });
  mergiLa('start');
  cereEtaj('exporta-etaj');
  const punte = monteaza({ 'grinda.exporta_desene': lucrare as never });
  const trimise = () => punte.apeluri.filter((a) => a.nume === 'grinda.exporta_desene').map((a) => a.date);
  await waitFor(() => expect(trimise()).toEqual([{ format: 'pdf', etaj: 'E1' }]));
  fireEvent.click(screen.getByRole('button', { name: 'Schițele etajului, PNG (imagine)…', hidden: true }));
  await waitFor(() => expect(trimise()[1]).toEqual({ format: 'png', etaj: 'E1' }));
});
