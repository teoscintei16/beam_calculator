/** Fișierul ales, ce se ia din el și ce ar face importul. */
import { useState } from 'react';
import { useActiune, useClient, useOperatie } from '@/api/folosire';
import type { Cere, Da } from '@/api/punte';
import { cate } from '@/comune/formatare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import { confirma } from '@/comune/confirmare';

export type Fisier = NonNullable<Da<'comparare.deschide'>>;
export type Dubluri = Cere<'comparare.importa'>['dubluri'];

export function useFisier() {
  const [cale, setCale] = useState<string | null>(null);
  const client = useClient();
  const { mutateAsync } = useActiune('comparare.deschide');
  // citire obișnuită după alegere: se reface singură când proiectul deschis se schimbă
  const fisier = useOperatie('comparare.deschide', { cale }, { activ: cale !== null, pastreaza: false });
  const alege = async () => {
    try {
      const r = await mutateAsync({});
      if (!r) return;
      client.setQueryData(['comparare.deschide', { cale: r.cale }], r);
      setCale(r.cale);
    } catch (e) {
      anuntaEroarea(e);
    }
  };
  return { fisier, alege };
}

export function useImport(fisier: Fisier, alese: number[]) {
  const [dubluri, setDubluri] = useState<Dubluri>('redenumeste');
  const cere = { cale: fisier.cale, amprenta: fisier.amprenta, alese, dubluri };
  const plan = useOperatie('comparare.previzualizeaza', cere, { activ: alese.length > 0, pastreaza: false });
  const actiune = useActiune('comparare.importa');

  const importa = async () => {
    if (!plan.data) return;
    if (plan.data.confirmare) {
      const raspuns = await confirma({
        titlu: 'Înlocuiești grinzi din proiect?',
        text: `Grinzile de mai jos se înlocuiesc cu cele din ${fisier.nume}. Se poate anula.`,
        lista: plan.data.inlocuite,
        da: 'Importă',
      });
      if (raspuns !== 'da') return;
    }
    try {
      const r = await actiune.mutateAsync(cere);
      const sarite = r.sarite.length ? `; sărite: ${r.sarite.join(', ')}` : '';
      anunta(`Importate ${cate(r.adaugate.length, 'grindă', 'grinzi')} din ${fisier.nume}${sarite}`);
    } catch (e) {
      anuntaEroarea(e);
    }
  };
  return { dubluri, setDubluri, plan, importa, importaAcum: actiune.isPending };
}
