import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { Da } from '@/api/punte';
import { locCurent, mergiLa } from '@/comune/navigare';
import { arata, punteSimulata } from '@/teste/punteSimulata';
import { EcranAvertizari } from './EcranAvertizari';

const lista: Da<'avertizari.lista'> = {
  etaje: ['E1'],
  totaluri: { blocant: 2, atentie: 1, info: 0 },
  grupuri: [
    {
      cheie: 'a',
      gravitate: 'blocant',
      sursa: 'calcul',
      cauza: 'M_Rd / M_Ed = … < 1',
      grinda_id: 'g1',
      grinda: 'B1',
      etaj: 'E1',
      numar: 2,
      aparitii: [
        { deschidere: 0, eticheta: 'D1', text: 'stânga 0.9' },
        { deschidere: 1, eticheta: 'D2', text: 'dreapta 0.8' },
      ],
    },
    {
      cheie: 'b',
      gravitate: 'atentie',
      sursa: 'etrieri',
      cauza: 'pas prea mare',
      grinda_id: 'g1',
      grinda: 'B1',
      etaj: 'E1',
      numar: 1,
      aparitii: [{ deschidere: null, eticheta: '', text: 'pas prea mare' }],
    },
  ],
};

describe('Avertizări', () => {
  it('arată cauza o dată, cu numărul de apariții, și duce la grindă și deschidere', async () => {
    punteSimulata({ 'avertizari.lista': lista });
    mergiLa('avertizari');
    arata(<EcranAvertizari />);
    expect(await screen.findByText('×2')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /Arată aparițiile/ }));
    fireEvent.click(screen.getByText('dreapta 0.8'));
    expect(locCurent()).toEqual({ ecran: 'grinda', parametri: { id: 'g1', deschidere: 1 } });
  });

  it('filtrează pe gravitate și cere etajul de la program', async () => {
    const punte = punteSimulata({ 'avertizari.lista': lista });
    arata(<EcranAvertizari />);
    fireEvent.click(await screen.findByRole('button', { name: 'Atenționări (1)' }));
    expect(screen.queryByText('×2')).toBeNull();
    expect(screen.getByText('pas prea mare')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Informative (0)' }));
    expect(screen.getByText('Nimic pentru filtrele alese')).toBeTruthy();
    fireEvent.change(screen.getByLabelText('Etaj'), { target: { value: 'E1' } });
    expect(punte.apeluri.at(-1)).toEqual({ nume: 'avertizari.lista', date: { etaj: 'E1' } });
  });

  it('ține informativele restrânse sub cele grave, cu titlul neîngroșat', async () => {
    const info = { ...lista.grupuri[1], cheie: 'c', gravitate: 'info' as const, cauza: 'notă de lanț' };
    punteSimulata({
      'avertizari.lista': {
        ...lista,
        totaluri: { blocant: 2, atentie: 1, info: 1 },
        grupuri: [...lista.grupuri, info],
      },
    });
    arata(<EcranAvertizari />);
    const buton = await screen.findByRole('button', { name: 'Informative (1)', expanded: false });
    expect(screen.queryByText('notă de lanț')).toBeNull();
    fireEvent.click(buton);
    expect(screen.getByText('notă de lanț').closest('li')?.className).toContain('info');
  });

  it('arată direct informativele când nu există altceva', async () => {
    const info = { ...lista.grupuri[1], gravitate: 'info' as const, cauza: 'notă de lanț' };
    punteSimulata({
      'avertizari.lista': { etaje: [], totaluri: { blocant: 0, atentie: 0, info: 1 }, grupuri: [info] },
    });
    arata(<EcranAvertizari />);
    expect(await screen.findByText('notă de lanț')).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Informative (1)', expanded: false })).toBeNull();
  });

  it('are stare goală', async () => {
    punteSimulata({
      'avertizari.lista': { etaje: [], grupuri: [], totaluri: { blocant: 0, atentie: 0, info: 0 } },
    });
    arata(<EcranAvertizari />);
    expect(await screen.findByText('Nicio avertizare')).toBeTruthy();
  });
});
