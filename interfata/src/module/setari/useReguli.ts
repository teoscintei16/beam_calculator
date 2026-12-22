/** Regulile de armare: schema, valorile și salvarea lor. */
import { useCallback, useState } from 'react';
import { useActiune, useClient, useOperatie } from '@/api/folosire';
import type { Da } from '@/api/punte';
import { cate } from '@/comune/formatare';
import { confirma } from '@/comune/confirmare';
import { anunta, anuntaEroarea } from '@/comune/notificari';

export type Schema = Da<'reguli.schema'>;
export type CampRegula = Schema['grupuri'][number]['campuri'][number];
export type Valori = Da<'reguli.valori'>;

export function useReguli() {
  const schema = useOperatie('reguli.schema', {});
  const valori = useOperatie('reguli.valori', {});
  const proiect = useOperatie('proiect.stare', {});
  const client = useClient();
  const { mutateAsync: seteazaA } = useActiune('reguli.seteaza');
  const { mutateAsync: documenteA } = useActiune('reguli.din_documente');
  const { mutateAsync: incarcaA } = useActiune('reguli.incarca');
  const { mutateAsync: salveazaA } = useActiune('reguli.salveaza');
  const { mutateAsync: calculeazaA, isPending: seCalculeaza } = useActiune('grinda.calculeaza');
  // regulile nu recalculează singure: după o schimbare rămâne un mesaj până la recalculare
  const [schimbate, setSchimbate] = useState(false);

  /** `null` = refuzat (mesajul e deja afișat) sau renunțare. */
  const aplica = useCallback(
    async (cerere: Promise<Valori | null>): Promise<Valori | null> => {
      try {
        const vechi = client.getQueryData<Valori>(['reguli.valori', {}]);
        const nou = await cerere;
        if (nou) {
          client.setQueryData(['reguli.valori', {}], nou);
          if (JSON.stringify(vechi?.valori) !== JSON.stringify(nou.valori)) setSchimbate(true);
        }
        return nou;
      } catch (e) {
        anuntaEroarea(e);
        return null;
      }
    },
    [client],
  );
  const seteaza = useCallback(
    (schimbat: Record<string, unknown>) => aplica(seteazaA({ valori: schimbat, ca_implicite: false })),
    [aplica, seteazaA],
  );
  const caImplicite = useCallback(async () => {
    if (await aplica(seteazaA({ valori: {}, ca_implicite: true })))
      anunta('Regulile vor fi folosite la proiectele noi.');
  }, [aplica, seteazaA]);
  const laImplicite = useCallback(async () => {
    const raspuns = await confirma({
      titlu: 'Revii la regulile implicite?',
      text: 'Regulile proiectului se înlocuiesc cu cele implicite. Poți anula cu Ctrl+Z.',
      da: 'Înlocuiește',
    });
    if (raspuns === 'da' && valori.data) await seteaza(valori.data.implicite);
  }, [seteaza, valori.data]);
  const dinDocumente = useCallback(async () => {
    const raspuns = await confirma({
      titlu: 'Revii la regulile din documente?',
      text: 'Regulile proiectului se înlocuiesc cu valorile din documentele de reguli. Poți anula cu Ctrl+Z.',
      da: 'Înlocuiește',
    });
    if (raspuns === 'da') await aplica(documenteA({}));
  }, [aplica, documenteA]);
  const incarca = useCallback(async () => {
    if (await aplica(incarcaA({}))) anunta('Regulile din fișier au fost aplicate.');
  }, [aplica, incarcaA]);
  const salveaza = useCallback(async () => {
    try {
      const cale = await salveazaA({});
      if (cale) anunta(`Regulile au fost salvate: ${cale}`);
    } catch (e) {
      anuntaEroarea(e);
    }
  }, [salveazaA]);
  const recalculeaza = useCallback(async () => {
    try {
      const grinzi = await calculeazaA({});
      setSchimbate(false);
      anunta(`Calculat: ${cate(grinzi.length, 'grindă', 'grinzi')}`);
    } catch (e) {
      anuntaEroarea(e);
    }
  }, [calculeazaA]);

  return {
    schema,
    valori,
    seteaza,
    caImplicite,
    laImplicite,
    dinDocumente,
    incarca,
    salveaza,
    recalculeaza,
    seCalculeaza,
    schimbate,
    areGrinzi: !!proiect.data?.grinzi.length,
  };
}
