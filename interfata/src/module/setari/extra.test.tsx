import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { Context } from '@/comune/modul';
import { mergiLa } from '@/comune/navigare';
import { arata, punteSimulata } from '@/teste/punteSimulata';
import modul from './modul';
import { SectiuneMcp } from './SectiuneMcp';

const comenzi = (chestionar: boolean) =>
  modul.comenzi?.({ aplicatie: { module: { chestionar } }, proiect: { grinzi: [] } } as unknown as Context) ??
  [];

describe('Module fără ecran propriu', () => {
  it('pune chestionarul în paletă numai cu modulul pornit', async () => {
    const punte = punteSimulata({ 'chestionar.porneste': null });
    expect(comenzi(false).some((c) => c.grup === 'Chestionar')).toBe(false);
    comenzi(true)
      .find((c) => c.id === 'chestionar-continua')
      ?.f();
    await waitFor(() =>
      expect(punte.apeluri).toEqual([{ nume: 'chestionar.porneste', date: { continua: true } }]),
    );
  });

  it('arată configurarea MCP și o copiază', async () => {
    const scrie = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: scrie }, configurable: true });
    punteSimulata({
      'mcp.configurare': { claude_code: 'claude mcp add grinzi', claude_desktop: '{}', sdk_instalat: false },
    });
    arata(<SectiuneMcp />);
    expect(await screen.findByText('claude mcp add grinzi')).toBeTruthy();
    expect(screen.getByRole('alert').textContent).toContain('pip install mcp');
    fireEvent.click(screen.getByRole('button', { name: 'Copiază: Claude Code' }));
    expect(scrie).toHaveBeenCalledWith('claude mcp add grinzi');
  });
});

describe('Comenzile setărilor', () => {
  it('comută tema și ia materialele grinzii deschise', async () => {
    const punte = punteSimulata({ 'setari.seteaza': {} as never, 'setari.materiale_implicite': 'C40/50' });
    const proiect = { grinzi: [{ id: 'g1', titlu: 'B1' }] };
    const lista = modul.comenzi?.({ aplicatie: { module: {} }, proiect } as unknown as Context) ?? [];
    document.documentElement.dataset.tema = 'inchisa';
    lista.find((c) => c.tasta === 'Ctrl+T')?.f();
    mergiLa('etaj');
    lista.find((c) => c.id === 'materiale-implicite')?.f(); // fără grindă deschisă: nu cheamă nimic
    mergiLa('grinda', { id: 'g1' });
    lista.find((c) => c.id === 'materiale-implicite')?.f();
    await waitFor(() =>
      expect(punte.apeluri).toEqual([
        { nume: 'setari.seteaza', date: { cheie: 'aspect.tema', valoare: 'deschisa' } },
        { nume: 'setari.materiale_implicite', date: { id: 'g1' } },
      ]),
    );
  });
});
