import { useEffect } from 'react';
import type { Comanda } from '@/comune/modul';

const inText = (e: KeyboardEvent) =>
  e.target instanceof HTMLElement && (e.target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName));

function scrie(e: KeyboardEvent) {
  const tasta = e.key.length === 1 ? e.key.toUpperCase() : e.key;
  return [e.ctrlKey && 'Ctrl', e.shiftKey && 'Shift', e.altKey && 'Alt', tasta].filter(Boolean).join('+');
}

/** Ale browserului: reîncărcarea ar pierde starea ferestrei, iar tipărirea ar scoate ecranul, nu raportul. */
const ALE_BROWSERULUI = ['F5', 'Shift+F5', 'Ctrl+F5', 'Ctrl+R', 'Ctrl+Shift+R', 'Ctrl+P'];

/** Scurtăturile comenzilor. În câmpurile de text merg numai cele cu Ctrl, fără Ctrl+Z / Ctrl+Y. */
export function useTaste(comenzi: readonly Comanda[], blocat: boolean) {
  useEffect(() => {
    const asculta = (e: KeyboardEvent) => {
      const tratata = e.defaultPrevented;
      const apasat = scrie(e);
      // și cu un dialog deschis; în dezvoltare reîncărcarea rămâne
      if (!import.meta.env.DEV && ALE_BROWSERULUI.includes(apasat)) e.preventDefault();
      if (blocat || tratata) return;
      if (inText(e) && (!e.ctrlKey || ['Ctrl+Z', 'Ctrl+Y'].includes(apasat))) return;
      const c = comenzi.find((x) => x.tasta === apasat);
      if (!c) return;
      e.preventDefault();
      c.f();
    };
    window.addEventListener('keydown', asculta);
    return () => window.removeEventListener('keydown', asculta);
  }, [comenzi, blocat]);
}
