import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { Da } from '@/api/punte';
import { arata, punteSimulata } from '@/teste/punteSimulata';
import { EcranRaport } from './EcranRaport';

const proiect = {
  grinzi: [{ id: 'g1', titlu: 'B1', etaj: 'E1', deschideri: [{ eticheta: 'B1' }, { eticheta: 'B2' }] }],
} as unknown as Da<'proiect.stare'>;
const raspunsuri = {
  'proiect.stare': proiect,
  'raport.html': { html: '<!DOCTYPE html><p>raport</p>', titlu: 'B1', cu_schite: true },
  'raport.antet': [{ cheie: 'lucrare', eticheta: 'Lucrarea', valoare: 'Bloc', implicit: '' }],
};

describe('Raport', () => {
  it('previzualizează într-un iframe fără scripturi', async () => {
    punteSimulata(raspunsuri);
    arata(<EcranRaport parametri={{}} />);
    const cadru = await screen.findByTitle('Raport: B1');
    expect(cadru.getAttribute('sandbox')).toBe('allow-same-origin');
    expect(cadru.getAttribute('srcdoc')).toContain('raport');
    expect(await screen.findByDisplayValue('Bloc')).toBeTruthy();
  });

  it('cere numai deschiderile bifate și tot proiectul', async () => {
    const punte = punteSimulata(raspunsuri);
    arata(<EcranRaport parametri={{}} />);
    fireEvent.click(await screen.findByRole('checkbox', { name: 'D2 · B2' }));
    await waitFor(() =>
      expect(punte.apeluri).toContainEqual({ nume: 'raport.html', date: { id: 'g1', deschideri: [0] } }),
    );
    fireEvent.change(screen.getByLabelText('Grinda'), { target: { value: '' } });
    await waitFor(() =>
      expect(punte.apeluri).toContainEqual({ nume: 'raport.html', date: { id: null, deschideri: null } }),
    );
  });

  it('editează datele lucrării pe loc', async () => {
    const punte = punteSimulata({ ...raspunsuri, 'raport.seteaza_antet': raspunsuri['raport.antet'] });
    arata(<EcranRaport parametri={{}} />);
    fireEvent.change(await screen.findByLabelText('Lucrarea'), { target: { value: 'Bloc P+4' } });
    fireEvent.click(screen.getByRole('button', { name: 'Salvează datele' }));
    await waitFor(() =>
      expect(punte.apeluri).toContainEqual({
        nume: 'raport.seteaza_antet',
        date: { valori: { lucrare: 'Bloc P+4' }, ca_implicite: false },
      }),
    );
  });

  it('exportă ca lucrare', async () => {
    const punte = punteSimulata({
      ...raspunsuri,
      'raport.exporta': {
        id: 'L1',
        nume: 'raport.exporta',
        stare: 'gata',
        k: 2,
        n: 2,
        text: '',
        eroare: null,
        rezultat: null,
      } as never,
    });
    arata(<EcranRaport parametri={{}} />);
    const cerut = (format: string) => ({
      nume: 'raport.exporta',
      date: { ids: ['g1'], deschideri: null, format },
    });
    fireEvent.click(await screen.findByRole('button', { name: 'Exportă PDF' }));
    await waitFor(() => expect(punte.apeluri).toContainEqual(cerut('pdf')));
    fireEvent.click(await screen.findByRole('button', { name: 'HTML' }));
    await waitFor(() => expect(punte.apeluri).toContainEqual(cerut('html')));
  });

  it('spune ce să faci când nu sunt grinzi', async () => {
    punteSimulata({ 'proiect.stare': { grinzi: [] } as unknown as Da<'proiect.stare'>, 'raport.antet': [] });
    arata(<EcranRaport parametri={{}} />);
    expect(await screen.findByText('Nu există grinzi pentru raport')).toBeTruthy();
  });
});
