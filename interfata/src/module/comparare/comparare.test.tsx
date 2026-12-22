import { fireEvent, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { Da } from '@/api/punte';
import * as confirmare from '@/comune/confirmare';
import { arata, punteSimulata } from '@/teste/punteSimulata';
import { EcranComparare } from './EcranComparare';
import modul from './modul';

const rand = { etaj: 'E1', deschideri: 2, sectiune: '300 × 600' };
const fisier: NonNullable<Da<'comparare.deschide'>> = {
  cale: 'C:/a.grinzi',
  nume: 'a.grinzi',
  amprenta: 'x1',
  grinzi: [
    { ...rand, indice: 0, titlu: 'B1', existenta: 'B1@E1', diferente: ['D1: h 600 → 650'] },
    { ...rand, indice: 1, titlu: 'B9', existenta: null, diferente: [] },
  ],
};
const plan = { adaugate: ['B9@E1'], inlocuite: ['B1@E1'], sarite: [], avertizari: [], confirmare: true };
const raspunsuri = {
  'comparare.deschide': fisier,
  'comparare.previzualizeaza': plan,
  'comparare.importa': { adaugate: ['B9@E1'], sarite: [], avertizari: [] },
};

async function alegeFisierul() {
  arata(<EcranComparare parametri={{}} />);
  fireEvent.click(screen.getByRole('button', { name: 'Alege proiectul…' }));
  await screen.findByText('Se adaugă (1):');
}

describe('Grinzi între proiecte', () => {
  afterEach(() => vi.restoreAllMocks());

  it('nu e în bară și are comenzi', () => {
    expect([modul.inBara, modul.ordine, modul.modul]).toEqual([false, 70, 'comparare']);
    expect(modul.comenzi?.({} as never).map((c) => c.tasta)).toEqual(['Ctrl+I', undefined]);
  });

  it('arată diferențele și importă numai după confirmare', async () => {
    const punte = punteSimulata(raspunsuri);
    const intreaba = vi.spyOn(confirmare, 'confirma').mockResolvedValueOnce(null).mockResolvedValue('da');
    await alegeFisierul();
    expect(screen.getByText('D1: h 600 → 650')).toBeTruthy();
    expect(screen.getByText(/există deja: B1@E1/)).toBeTruthy();
    const importa = () => punte.apeluri.filter((a) => a.nume === 'comparare.importa');
    fireEvent.click(screen.getByRole('button', { name: 'Importă în proiect' }));
    await waitFor(() => expect(intreaba).toHaveBeenCalledTimes(1));
    expect(importa()).toEqual([]);
    fireEvent.click(screen.getByRole('button', { name: 'Importă în proiect' }));
    await waitFor(() => expect(importa()).toHaveLength(1));
    expect(importa()[0].date).toEqual({
      cale: 'C:/a.grinzi',
      amprenta: 'x1',
      alese: [0, 1],
      dubluri: 'redenumeste',
    });
  });

  it('cere planul pentru alegerea făcută', async () => {
    const punte = punteSimulata(raspunsuri);
    await alegeFisierul();
    fireEvent.change(screen.getByLabelText('Grinzile care există deja'), { target: { value: 'sari' } });
    fireEvent.click(screen.getByRole('checkbox', { name: 'B9' }));
    await waitFor(() =>
      expect(punte.apeluri.at(-1)).toEqual({
        nume: 'comparare.previzualizeaza',
        date: { cale: 'C:/a.grinzi', amprenta: 'x1', alese: [0], dubluri: 'sari' },
      }),
    );
    fireEvent.click(screen.getByRole('button', { name: 'Niciuna' }));
    expect(screen.getByText('Alege cel puțin o grindă.')).toBeTruthy();
  });

  it('exportă grinzile bifate', async () => {
    const g = (id: string) => ({ id, titlu: id, etaj: 'E1', sectiune: '300 × 600', deschideri: [{}] });
    const punte = punteSimulata({
      'proiect.stare': { grinzi: [g('g1'), g('g2')] } as unknown as Da<'proiect.stare'>,
      'comparare.exporta': { cale: 'C:/b.grinzi', grinzi: 1 },
    });
    arata(<EcranComparare parametri={{ fila: 'export' }} />);
    fireEvent.click(await screen.findByRole('checkbox', { name: 'g2' }));
    fireEvent.click(screen.getByRole('button', { name: 'Exportă (1)…' }));
    await waitFor(() =>
      expect(punte.apeluri).toContainEqual({ nume: 'comparare.exporta', date: { ids: ['g1'] } }),
    );
  });
});
