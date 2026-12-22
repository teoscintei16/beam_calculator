/** Fereastră destul de lată ca acțiunile secundare să stea în antet, nu în meniu. */
import { useSyncExternalStore } from 'react';

const CERERE = '(min-width: 1360px)';
const potrivire = () => window.matchMedia?.(CERERE);

export const useLat = () =>
  useSyncExternalStore(
    (f) => {
      const m = potrivire();
      m?.addEventListener('change', f);
      return () => m?.removeEventListener('change', f);
    },
    () => potrivire()?.matches ?? true,
  );
