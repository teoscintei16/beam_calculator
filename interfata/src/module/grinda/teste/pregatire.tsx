/** Grinda de probă (două deschideri, date generate de Python) și ecranul montat peste o punte simulată. */
import type { Da } from '@/api/punte';
import type { Desen, DetaliiGrinda, RezumatGrinda } from '@/api/tipuri';
import { seteazaNivelul } from '@/comune/miscare';
import { arata, punteSimulata } from '@/teste/punteSimulata';
import { EcranGrinda } from '../EcranGrinda';
import proba from './proba.json';

export const { detalii, ansamblu, deschidere, eforturi } = proba as unknown as { detalii: DetaliiGrinda } & Record<'ansamblu' | 'deschidere' | 'eforturi', Desen>;

const TOATE = { propunere: true, redistribuire_camp: true, redistribuire_reazeme: true, redistribuire_plan: true, redistribuire_verticala: true };

export function monteaza(raspunsuri: Parameters<typeof punteSimulata>[0] = {}, { module = {}, grinzi = [detalii.rezumat], id = 'g1', etaje = ['E1'] }: { module?: Record<string, boolean>; grinzi?: RezumatGrinda[]; id?: string; etaje?: string[] } = {}) {
  seteazaNivelul('fara');
  const punte = punteSimulata({
    'aplicatie.stare': { module: { ...TOATE, ...module }, setari: { 'calcul.automat': true } } as unknown as Da<'aplicatie.stare'>,
    'proiect.stare': { grinzi, etaje, schimbate: [], istoric: {} } as unknown as Da<'proiect.stare'>,
    'grinda.detalii': detalii,
    'grinda.desen': (c) => ({ ansamblu, eforturi }[c.vedere as string] ?? deschidere),
    'redistribuiri.stare': { reazeme: [], camp: [], plan: false, verticala: false, manuala: false, factori: [] },
    ...raspunsuri,
  });
  arata(<EcranGrinda parametri={{ id }} />);
  return { ...punte, date: (nume: string) => punte.apeluri.filter((a) => a.nume === nume).map((a) => a.date) };
}
