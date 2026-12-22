/** Alegerea raportului (grinda, deschiderile), previzualizarea și exportul. */
import { useEffect, useState } from 'react';
import { useLucrare, useOperatie } from '@/api/folosire';
import type { Parametri } from '@/comune/navigare';
import { anunta, anuntaEroarea } from '@/comune/notificari';

export function useRaport(parametri: Parametri) {
  const proiect = useOperatie('proiect.stare', {});
  const grinzi = proiect.data?.grinzi ?? [];
  // null = nealeasă încă (prima grindă); '' = tot proiectul
  const [aleasa, setAleasa] = useState<string | null>(
    parametri.id === undefined ? null : String(parametri.id),
  );
  const [fara, setFara] = useState<ReadonlySet<number>>(new Set());
  useEffect(() => {
    if (parametri.id !== undefined) {
      setAleasa(String(parametri.id));
      setFara(new Set());
    }
  }, [parametri]);

  const grinda = aleasa === '' ? undefined : (grinzi.find((g) => g.id === aleasa) ?? grinzi[0]);
  const toate = grinda?.deschideri.map((_, i) => i) ?? [];
  const alese = toate.filter((i) => !fara.has(i));
  const cere = { id: grinda?.id ?? null, deschideri: grinda && alese.length < toate.length ? alese : null };
  const html = useOperatie('raport.html', cere, { activ: grinzi.length > 0 });
  const lucrare = useLucrare('raport.exporta');

  const alege = (id: string) => {
    setAleasa(id);
    setFara(new Set());
  };
  const comuta = (i: number) => {
    const nou = new Set(fara);
    if (!nou.delete(i)) nou.add(i);
    if (nou.size < toate.length) setFara(nou); // cel puțin o deschidere rămâne în raport
  };
  const exporta = async (format: 'pdf' | 'html') => {
    try {
      const ids = grinda ? [grinda.id] : null;
      const r = await lucrare.porneste({ ids, deschideri: cere.deschideri, format });
      if (r) anunta(`Raport salvat: ${r.cale}`);
    } catch (e) {
      anuntaEroarea(e);
    }
  };
  return { proiect, grinzi, grinda, fara, alege, comuta, html, exporta, exportaAcum: lucrare.ruleaza };
}
