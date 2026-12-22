/**
 * Editare pe loc: valoarea scrisă se vede imediat și se trimite după o pauză scurtă. Cât timp nu e nimic de trimis,
 * ciorna urmează datele din program (o modificare din alt loc sau o anulare se vede în editor).
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import { anuntaEroarea } from '@/comune/notificari';

export const PAUZA = 280; // ms

export function useCiorna<T>(dinProgram: T, trimite: (v: T) => Promise<unknown>, valida: (v: T) => boolean = () => true) {
  const semnatura = JSON.stringify(dinProgram);
  const [ciorna, setCiorna] = useState<{ valoare: T; din: string; atinsa: boolean }>({ valoare: dinProgram, din: semnatura, atinsa: false });
  const ceas = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const deTrimis = useRef<{ valoare: T } | null>(null);
  const curente = useRef({ trimite, valida });
  useEffect(() => {
    curente.current = { trimite, valida };
  });
  if (!ciorna.atinsa && ciorna.din !== semnatura) setCiorna({ valoare: dinProgram, din: semnatura, atinsa: false });

  const acum = useCallback(() => {
    clearTimeout(ceas.current);
    const x = deTrimis.current;
    deTrimis.current = null;
    if (!x || !curente.current.valida(x.valoare)) return;
    curente.current.trimite(x.valoare).then(() => true, (e) => { anuntaEroarea(e); return false; }).then((primita) => {
      if (deTrimis.current) return; // între timp s-a scris altceva
      setCiorna((c) => ({ ...c, atinsa: false, din: primita ? c.din : '' })); // refuzată: revine valoarea din program
    });
  }, []);
  const schimba = useCallback((valoare: T) => {
    setCiorna((c) => ({ ...c, valoare, atinsa: true }));
    deTrimis.current = { valoare };
    clearTimeout(ceas.current);
    ceas.current = setTimeout(acum, PAUZA);
  }, [acum]);
  useEffect(() => acum, [acum]); // la închiderea editorului, ce e scris se trimite
  return { valoare: ciorna.valoare, schimba, acum, atinsa: ciorna.atinsa };
}
