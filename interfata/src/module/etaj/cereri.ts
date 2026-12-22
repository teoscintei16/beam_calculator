/** Comenzile din paletă care au nevoie de ecranul Etaj: ajung la el chiar dacă abia se deschide. */
import { useEffect, useRef } from 'react';
import { locCurent, mergiLa } from '@/comune/navigare';

export type CerereEtaj = 'grinda-noua' | 'ignorate' | 'propune-tot' | 'reciteste-tot' | 'exporta-etaj' | 'exporta-tot';
let asteapta: CerereEtaj | null = null;
let primeste: ((c: CerereEtaj) => void) | null = null;

export function cereEtaj(c: CerereEtaj) {
  if (locCurent().ecran === 'etaj' && primeste) return primeste(c);
  asteapta = c;
  mergiLa('etaj');
}

export function useCereriEtaj(f: (c: CerereEtaj) => void) {
  const curenta = useRef(f);
  useEffect(() => {
    curenta.current = f;
  });
  useEffect(() => {
    primeste = (c) => curenta.current(c);
    const c = asteapta;
    asteapta = null;
    if (c) curenta.current(c);
    return () => {
      primeste = null;
    };
  }, []);
}
