/** Hook-urile prin care ecranele citesc și modifică date. */
import { useCallback, useMemo, useState } from 'react';
import {
  type QueryClient, useMutation, useQuery, useQueryClient, type UseQueryResult,
} from '@tanstack/react-query';
import { laSchimbareLucrari, lucrareaCu, primesteLucrare, type StareLucrare, useLucrari } from './lucrari';
import { apeleaza, asculta, type Cere, type Da, EroarePunte, type NumeLucrare, type NumeSimplu } from './punte';

type Optiuni = { activ?: boolean; pastreaza?: boolean };

/** Citire cu memorie. Se reîmprospătează singură când proiectul, setările sau conexiunea ETABS se schimbă. */
export function useOperatie<K extends NumeSimplu>(
  nume: K, date: Cere<K>, { activ = true, pastreaza = true }: Optiuni = {},
): UseQueryResult<Da<K>, EroarePunte> {
  return useQuery<Da<K>, EroarePunte>({
    queryKey: [nume, date],
    queryFn: () => apeleaza(nume, date),
    enabled: activ,
    placeholderData: pastreaza ? (vechi: Da<K> | undefined) => vechi as never : undefined,
  });
}

/** Modificare: `const salveaza = useActiune('proiect.salveaza'); salveaza.mutate({...})`. */
export function useActiune<K extends NumeSimplu>(nume: K) {
  return useMutation<Da<K>, EroarePunte, Cere<K>>({ mutationKey: [nume], mutationFn: (date) => apeleaza(nume, date) });
}

/** Pornește o lucrare și îi așteaptă rezultatul; `null` dacă a fost oprită. Pentru comenzi, în afara ecranelor. */
export async function ruleazaLucrarea<K extends NumeLucrare>(nume: K, date: Cere<K>, laPornire?: (id: string) => void): Promise<Da<K> | null> {
  const pornita = (await apeleaza(nume, date)) as unknown as StareLucrare;
  primesteLucrare(pornita);
  laPornire?.(pornita.id);
  const sfarsit = await asteaptaSfarsitul(pornita.id);
  if (sfarsit.stare === 'eroare' && sfarsit.eroare)
    throw new EroarePunte(sfarsit.eroare.cod, sfarsit.eroare.mesaj, sfarsit.eroare.detalii);
  return sfarsit.stare === 'gata' ? (sfarsit.rezultat as Da<K>) : null;
}

/** Lucrare din fundal: `porneste` se rezolvă cu rezultatul, sau cu `null` dacă a fost oprită. */
export function useLucrare<K extends NumeLucrare>(nume: K) {
  const [id, setId] = useState<string | null>(null);
  const toate = useLucrari();
  const stare = id ? toate.get(id) : undefined;
  const porneste = useCallback((date: Cere<K>) => ruleazaLucrarea(nume, date, setId), [nume]);
  const opreste = useCallback(() => {
    if (id) void apeleaza('lucrari.opreste', { id });
  }, [id]);
  return useMemo(
    () => ({ porneste, opreste, stare, ruleaza: stare?.stare === 'ruleaza' }),
    [porneste, opreste, stare],
  );
}

function asteaptaSfarsitul(id: string): Promise<StareLucrare> {
  return new Promise((rezolva) => {
    let renunta = () => {};
    const verifica = () => {
      const l = lucrareaCu(id);
      if (l && l.stare !== 'ruleaza') {
        renunta();
        rezolva(l);
      }
    };
    renunta = laSchimbareLucrari(verifica);
    verifica();
  });
}

const DE_SETARI = ['setari.', 'aplicatie.', 'reguli.'];
const DE_ETABS = ['etabs.', 'etaj.', 'aplicatie.'];
const incepeCu = (nume: unknown, prefixe: string[]) => prefixe.some((p) => String(nume).startsWith(p));

/** Leagă evenimentele din Python de memoria interogărilor. Se cheamă o singură dată, la pornire. */
export function leagaEvenimentele(client: QueryClient) {
  return asculta((nume, date) => {
    if (nume === 'lucrare') primesteLucrare(date as unknown as StareLucrare);
    else if (nume === 'setari') void client.invalidateQueries({ predicate: (q) => incepeCu(q.queryKey[0], DE_SETARI) });
    else if (nume === 'etabs') void client.invalidateQueries({ predicate: (q) => incepeCu(q.queryKey[0], DE_ETABS) });
    else if (nume === 'proiect') {
      const atinse = date.grinzi as string[] | null;
      void client.invalidateQueries({
        predicate: (q) => {
          if (incepeCu(q.queryKey[0], ['setari.', 'etabs.', 'aplicatie.'])) return false;
          const id = (q.queryKey[1] as { id?: string } | undefined)?.id;
          return atinse === null || !id || atinse.includes(id);
        },
      });
    }
  });
}
export const useClient = useQueryClient;
