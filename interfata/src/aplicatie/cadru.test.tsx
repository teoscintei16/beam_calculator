import { act, fireEvent, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import type { Comanda } from '@/comune/modul';
import { locCurent, mergiInapoi, mergiLa, pazeste } from '@/comune/navigare';
import { confirma } from '@/comune/confirmare';
import { arata, punteSimulata } from '@/teste/punteSimulata';
import type { Operatii } from '@/api/tipuri';
import { Aplicatie } from './Aplicatie';
import { Paleta } from './Paleta';
import { Plasa } from './Plasa';
import { useTaste } from './taste';
import { Confirmare } from './Suprapuneri';

afterEach(() => mergiLa('start'));

test('navigarea ține minte drumul înapoi și respectă paznicii', () => {
  mergiLa('etaj', { etaj: 'E3' });
  mergiLa('grinda', { id: 'a' });
  mergiInapoi();
  expect(locCurent()).toEqual({ ecran: 'etaj', parametri: { etaj: 'E3' } });
  const renunta = pazeste(() => false);
  mergiLa('setari');
  expect(locCurent().ecran).toBe('etaj');
  renunta();
  mergiLa('setari');
  expect(locCurent().ecran).toBe('setari');
});

const comenzi = (f: () => void): Comanda[] => [
  { id: 'a', titlu: 'Setări', grup: 'Ecrane', f: () => {} },
  { id: 'b', titlu: 'B12 + B13', grup: 'Grinzi', detaliu: 'E3 · 30×60', f },
];

test('paleta caută fără diacritice și execută cu Enter', () => {
  const f = vi.fn(), inchide = vi.fn();
  arata(<Paleta comenzi={comenzi(f)} inchide={inchide} />);
  const camp = screen.getByRole('combobox');
  fireEvent.change(camp, { target: { value: 'setari' } });
  expect(screen.getAllByRole('option')).toHaveLength(1);
  fireEvent.change(camp, { target: { value: 'b13 e3' } });
  fireEvent.keyDown(camp, { key: 'Enter' });
  expect(f).toHaveBeenCalledOnce();
  expect(inchide).toHaveBeenCalledOnce();
});

test('întâi vine ce începe cu textul căutat', () => {
  const lista = [{ id: 'r', titlu: 'Raportul grinzii B12', grup: 'Raport', f: () => {} }, ...comenzi(() => {})];
  arata(<Paleta comenzi={lista} inchide={() => {}} />);
  fireEvent.change(screen.getByRole('combobox'), { target: { value: 'b12' } });
  expect(screen.getAllByRole('option').map((x) => x.querySelector('strong')?.textContent)).toEqual(['B12 + B13', 'Raportul grinzii B12']);
});

test('o eroare de afișare lasă un mesaj și o cale de ieșire', () => {
  const tacut = vi.spyOn(console, 'error').mockImplementation(() => {});
  let strica = true;
  const Ecran = () => {
    if (strica) throw new Error('date neașteptate');
    return <p>Planul etajului</p>;
  };
  arata(<Plasa><Ecran /></Plasa>);
  expect(screen.getByRole('alert').textContent).toContain('date neașteptate');
  strica = false;
  fireEvent.click(screen.getByRole('button', { name: 'Încearcă din nou' }));
  expect(screen.getByText('Planul etajului')).toBeTruthy();
  tacut.mockRestore();
});

test('săgețile trec circular prin rezultate', () => {
  arata(<Paleta comenzi={comenzi(() => {})} inchide={() => {}} />);
  const camp = screen.getByRole('combobox');
  fireEvent.keyDown(camp, { key: 'ArrowUp' });
  expect(screen.getAllByRole('option')[1].getAttribute('aria-selected')).toBe('true');
  fireEvent.keyDown(camp, { key: 'ArrowDown' });
  expect(screen.getAllByRole('option')[0].getAttribute('aria-selected')).toBe('true');
});

test('confirmarea întoarce alegerea; Escape înseamnă renunțare', async () => {
  arata(<Confirmare />);
  let raspuns: Promise<unknown>;
  act(() => { raspuns = confirma({ titlu: 'Sigur?', text: 'Se pierde ceva.', da: 'Da, șterge' }); });
  fireEvent.click(screen.getByRole('button', { name: 'Da, șterge' }));
  await expect(raspuns!).resolves.toBe('da');
  act(() => { raspuns = confirma({ titlu: 'Sigur?', text: 'Se pierde ceva.', da: 'Da' }); });
  fireEvent.keyDown(screen.getByRole('dialog'), { key: 'Escape' });
  await expect(raspuns!).resolves.toBeNull();
});

test('în afara dezvoltării, tastele browserului sunt blocate și cu un dialog deschis', () => {
  const f = vi.fn();
  const comenzi = [{ id: 'r', titlu: 'Raport', grup: 'x', tasta: 'Ctrl+P', f }];
  function Taste({ blocat }: { blocat: boolean }) {
    useTaste(comenzi, blocat);
    return null;
  }
  const apasa = (key: string, ctrlKey = false) => fireEvent.keyDown(window, { key, ctrlKey });
  const cadru = arata(<Taste blocat />);
  expect(apasa('F5')).toBe(true); // în dezvoltare rămâne
  vi.stubEnv('DEV', false);
  expect([apasa('F5'), apasa('r', true), apasa('p', true)]).toEqual([false, false, false]);
  expect(f).not.toHaveBeenCalled();
  cadru.unmount();
  arata(<Taste blocat={false} />);
  expect(apasa('p', true)).toBe(false);
  expect(f).toHaveBeenCalledOnce();
  vi.unstubAllEnvs();
});

test.each([['C:/P/E3.grinzi', 'etaj'], [null, 'start']])('pornit cu proiectul %s, programul se deschide pe %s', async (cale, ecran) => {
  punteSimulata({
    'aplicatie.stare': { versiune: '1', setari: {}, module: {}, etabs: {} } as unknown as Operatii['aplicatie.stare']['da'],
    'proiect.stare': { cale, nume: 'E3', grinzi: [], etaje: [], schimbate: [], istoric: {} } as unknown as Operatii['proiect.stare']['da'],
  });
  arata(<Aplicatie />);
  await screen.findByRole('main');
  expect(locCurent().ecran).toBe(ecran);
});
