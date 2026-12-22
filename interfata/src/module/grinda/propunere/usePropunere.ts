/** Propunerea pe o grindă: căutarea, varianta previzualizată pe schiță și aplicarea ei. */
import { useCallback, useEffect, useState } from 'react';
import type { FataGrinda, RezultatPropunere } from '@/api/tipuri';
import { useLucrare } from '@/api/folosire';
import { apeleaza, EroarePunte } from '@/api/punte';
import { anunta, anuntaEroarea } from '@/comune/notificari';

export type Comparare = 'propus' | 'acum';

export function usePropunere(id: string, dupa: () => void) {
  const lucrare = useLucrare('propunere.grinda');
  const [rezultat, setRezultat] = useState<RezultatPropunere | null>(null);
  const [varianta, setVarianta] = useState(0);
  const [arata, setArata] = useState<Comparare>('propus');
  const [aplica, setAplica] = useState(false);
  const { porneste } = lucrare;

  const renunta = useCallback(() => setRezultat(null), []);
  useEffect(() => renunta, [id, renunta]);

  const cauta = useCallback(async (cuRedistribuire = false) => {
    setRezultat(null);
    try {
      const r = await porneste({ id, cu_redistribuire_camp: cuRedistribuire });
      if (!r) return;
      const buna = r.variante.findIndex((v) => v.ok);
      setVarianta(Math.max(buna, 0));
      setArata('propus');
      setRezultat(r);
    } catch (e) {
      anuntaEroarea(e);
    }
  }, [id, porneste]);

  const scrie = useCallback(async () => {
    setAplica(true); // întâi se închide previzualizarea: după aplicare varianta nu mai există în program
    try {
      await apeleaza('propunere.aplica', { id, varianta });
      setRezultat(null);
      anunta('Armătura propusă a fost aplicată.', { actiune: { text: 'Anulează', f: () => void apeleaza('proiect.anuleaza', {}) } });
      dupa();
    } catch (e) {
      if (e instanceof EroarePunte && ['proiect_schimbat', 'propunere_lipsa'].includes(e.cod)) setRezultat(null);
      anuntaEroarea(e);
    } finally {
      setAplica(false);
    }
  }, [id, varianta, dupa]);

  const curenta = rezultat?.id === id ? (rezultat.variante[varianta] ?? null) : null;
  const seVede = curenta !== null && !aplica;
  const schimbate: FataGrinda[] | null = seVede ? curenta.zone.filter((z) => z.schimbata).flatMap((z) => z.fete) : null;
  return {
    ruleaza: lucrare.ruleaza, stare: lucrare.stare, opreste: lucrare.opreste, cauta, renunta, aplica: scrie, seAplica: aplica,
    rezultat, curenta, varianta, setVarianta, arata, setArata, schimbate,
    /** Ce se desenează: varianta, sau null = grinda din proiect. */
    previzualizare: seVede && arata === 'propus' ? { varianta } : null,
  };
}
export type Propunere = ReturnType<typeof usePropunere>;
