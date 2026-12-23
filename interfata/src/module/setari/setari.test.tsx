import { fireEvent, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { Da } from '@/api/punte';
import { useIntrebare } from '@/comune/confirmare';
import { useNotificari } from '@/comune/notificari';
import { arata, punteSimulata } from '@/teste/punteSimulata';
import { citesteLista, citesteTabel } from './liste';
import { EcranSetari } from './EcranSetari';
import type { Setarile } from './useSetari';

/** Întrebările de confirmare le afișează cadrul; în test e de ajuns butonul „da”. */
function Intrebare() {
  const i = useIntrebare();
  return i && <button onClick={() => i.raspunde('da')}>{i.da}</button>;
}
const Notificari = () => useNotificari().map((n) => <p key={n.id}>{n.text}</p>);
const camp = (cheie: string, tip: string, implicit: unknown, eticheta: string, sectiune: string) => ({
  cheie,
  tip,
  implicit,
  eticheta,
  sectiune,
  ajutor: '',
  variante: [],
  minim: null,
  maxim: null,
  pas: null,
  modul: null,
});
const modul = (cheie: string, nume: string, activ: boolean, date = false) => ({
  cheie,
  nume,
  descriere: `Descrierea ${nume}`,
  grup: 'Lucru',
  activ,
  in_simplu: false,
  depinde: [],
  date_in_proiect: date,
});
const setari: Setarile = {
  schema: [
    camp('desen.color', 'comutator', true, 'Culoare în desene', 'Desene'),
    camp('etabs.perete_max', 'numar', 3, 'Peretele traversat', 'ETABS'),
    camp('nou.text', 'text', 'x', 'O setare apărută doar în Python', 'Secțiune nouă'),
  ],
  valori: { 'desen.color': true, 'etabs.perete_max': 3, 'nou.text': 'x' },
  module: [
    modul('raport', 'Raportul', true),
    modul('redistribuire_camp', 'Redistribuire în câmp', false, true),
  ],
  profil: 'personalizat',
  mesaj: '',
};
const reguli = {
  'reguli.schema': {
    grupuri: [
      {
        nume: 'Diametre',
        campuri: [
          {
            cheie: 'diametre',
            eticheta: 'Diametre disponibile',
            ajutor: '',
            tip: 'lista_numere' as const,
            minim: null,
            maxim: null,
            pas: null,
            variante: [],
            implicit: [14, 16],
          },
        ],
      },
    ],
    criterii: [],
  },
  'reguli.valori': {
    valori: { diametre: [14, 16], profile: [], criterii_simpla: [], criterii_continua: [] },
    implicite: {},
    sursa: 'documente' as const,
  },
  'raport.antet': [{ cheie: 'lucrare', eticheta: 'Lucrarea', valoare: '', implicit: '' }],
};

describe('Setări', () => {
  it('avertizează la un modul oprit cu date în proiect și spune că normativul nu se oprește', async () => {
    punteSimulata({ 'setari.toate': setari, ...reguli });
    arata(<EcranSetari parametri={{}} />);
    expect(await screen.findByText(/Proiectul are date ale acestui modul/)).toBeTruthy();
    expect(screen.getByText(/nu se pot opri/)).toBeTruthy();
    expect(screen.getByRole('switch', { name: 'Redistribuire în câmp' }).getAttribute('aria-checked')).toBe(
      'false',
    );
  });

  it('comută un modul cu efect imediat', async () => {
    const punte = punteSimulata({
      'setari.toate': setari,
      'setari.modul': { ...setari, module: [modul('raport', 'Raportul', false)] },
      ...reguli,
    });
    arata(<EcranSetari parametri={{}} />);
    fireEvent.click(await screen.findByRole('switch', { name: 'Raportul' }));
    await waitFor(() =>
      expect(screen.getByRole('switch', { name: 'Raportul' }).getAttribute('aria-checked')).toBe('false'),
    );
    expect(punte.apeluri).toContainEqual({ nume: 'setari.modul', date: { cheie: 'raport', activ: false } });
  });

  it('construiește secțiunile și câmpurile din schemă', async () => {
    const punte = punteSimulata({ 'setari.toate': setari, 'setari.seteaza': setari, ...reguli });
    arata(<EcranSetari parametri={{ sectiune: 'Secțiune nouă' }} />);
    const text = await screen.findByLabelText('O setare apărută doar în Python');
    fireEvent.change(text, { target: { value: 'y' } });
    fireEvent.blur(text);
    await waitFor(() =>
      expect(punte.apeluri).toContainEqual({
        nume: 'setari.seteaza',
        date: { cheie: 'nou.text', valoare: 'y' },
      }),
    );
  });

  it('spune ce a schimbat o setare în proiectul deschis', async () => {
    punteSimulata({
      'setari.toate': setari,
      'setari.seteaza': { ...setari, mesaj: 'Eforturile s-au schimbat la 3 grinzi.' },
      ...reguli,
    });
    arata(<><EcranSetari parametri={{ sectiune: 'ETABS' }} /><Notificari /></>);
    const perete = await screen.findByLabelText('Peretele traversat');
    fireEvent.change(perete, { target: { value: '2' } });
    fireEvent.blur(perete);
    expect(await screen.findByText('Eforturile s-au schimbat la 3 grinzi.')).toBeTruthy();
  });

  it('caută peste setări, module și reguli', async () => {
    punteSimulata({ 'setari.toate': setari, ...reguli });
    arata(<EcranSetari parametri={{}} />);
    fireEvent.change(await screen.findByRole('searchbox'), { target: { value: 'diametre disponibile' } });
    expect(await screen.findByLabelText('Diametre disponibile')).toBeTruthy();
    expect(screen.queryByRole('switch', { name: 'Raportul' })).toBeNull();
  });

  it('trimite lista de diametre ca numere și refuză textul greșit', async () => {
    const punte = punteSimulata({
      'setari.toate': setari,
      'reguli.seteaza': reguli['reguli.valori'],
      ...reguli,
    });
    arata(<EcranSetari parametri={{ sectiune: 'reguli' }} />);
    const camp = await screen.findByLabelText('Diametre disponibile');
    fireEvent.change(camp, { target: { value: 'abc' } });
    fireEvent.blur(camp);
    expect((await screen.findByRole('alert')).textContent).toContain('virgulă');
    fireEvent.change(camp, { target: { value: '16, 20' } });
    fireEvent.blur(camp);
    await waitFor(() =>
      expect(punte.apeluri).toContainEqual({
        nume: 'reguli.seteaza',
        date: { valori: { diametre: [16, 20] }, ca_implicite: false },
      }),
    );
  });

  it('salvează datele pentru raport', async () => {
    const punte = punteSimulata({
      'setari.toate': setari,
      'raport.seteaza_antet': reguli['raport.antet'],
      ...reguli,
    });
    arata(<EcranSetari parametri={{ sectiune: 'antet' }} />);
    fireEvent.change(await screen.findByLabelText('Lucrarea'), { target: { value: 'Bloc' } });
    fireEvent.click(screen.getByRole('button', { name: 'Salvează datele' }));
    await waitFor(() =>
      expect(punte.apeluri).toContainEqual({
        nume: 'raport.seteaza_antet',
        date: { valori: { lucrare: 'Bloc' }, ca_implicite: false },
      }),
    );
  });

  it('arată eroarea programului', async () => {
    punteSimulata({});
    arata(<EcranSetari parametri={{}} />);
    expect((await screen.findByRole('alert')).textContent).toContain('nu e simulată');
  });
});

describe('Regulile de armare', () => {
  const grinzi = { grinzi: [{ id: 'g1' }] } as unknown as Da<'proiect.stare'>;

  it('încarcă, salvează și readuce valorile din documente', async () => {
    const punte = punteSimulata({
      'setari.toate': setari,
      ...reguli,
      'reguli.incarca': null,
      'reguli.salveaza': 'r.json',
      'reguli.din_documente': reguli['reguli.valori'],
    });
    arata(
      <>
        <EcranSetari parametri={{ sectiune: 'reguli' }} />
        <Intrebare />
      </>,
    );
    fireEvent.click(await screen.findByRole('button', { name: 'Încarcă…' }));
    fireEvent.click(screen.getByRole('button', { name: 'Salvează în fișier…' }));
    fireEvent.click(screen.getByRole('button', { name: 'Din documente' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Înlocuiește' }));
    await waitFor(() =>
      expect(punte.apeluri.map((a) => a.nume)).toEqual(
        expect.arrayContaining(['reguli.incarca', 'reguli.salveaza', 'reguli.din_documente']),
      ),
    );
  });

  it('spune că atenționările se actualizează la recalculare și recalculează', async () => {
    const punte = punteSimulata({
      'setari.toate': setari,
      ...reguli,
      'proiect.stare': grinzi,
      'grinda.calculeaza': [],
      'reguli.seteaza': {
        ...reguli['reguli.valori'],
        valori: { ...reguli['reguli.valori'].valori, diametre: [20] },
      },
    });
    arata(<EcranSetari parametri={{ sectiune: 'reguli' }} />);
    expect(await screen.findByText('Atenționările se actualizează la recalculare.')).toBeTruthy();
    const camp = screen.getByLabelText('Diametre disponibile');
    fireEvent.change(camp, { target: { value: '20' } });
    fireEvent.blur(camp);
    expect(await screen.findByText(/Regulile s-au schimbat/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Recalculează toate grinzile' }));
    await waitFor(() => expect(punte.apeluri).toContainEqual({ nume: 'grinda.calculeaza', date: {} }));
    await waitFor(() => expect(screen.queryByText(/Regulile s-au schimbat/)).toBeNull());
  });
});

describe('listele din reguli', () => {
  it('se citesc din text', () => {
    expect(citesteLista('Φ14; 16')).toEqual([14, 16]);
    expect(citesteLista('14, x')).toBeNull();
    expect(citesteTabel('250:3, 350:4')).toEqual([
      [250, 3],
      [350, 4],
    ]);
    expect(citesteTabel('250:')).toBeNull();
  });
});
