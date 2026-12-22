/** Întrebări înainte de o acțiune care pierde ceva: `if ((await confirma({...})) === 'da')`. */
import { useSyncExternalStore } from 'react';

export interface Intrebare {
  titlu: string;
  text: string;
  lista?: string[];
  da: string;
  alternativ?: string;
}
export type Raspuns = 'da' | 'alternativ' | null;

let deschisa: (Intrebare & { raspunde: (r: Raspuns) => void }) | null = null;
const ascultatori = new Set<() => void>();
const schimba = (x: typeof deschisa) => {
  deschisa = x;
  ascultatori.forEach((f) => f());
};
export function confirma(i: Intrebare): Promise<Raspuns> {
  deschisa?.raspunde(null);
  return new Promise((rezolva) =>
    schimba({
      ...i,
      raspunde: (r) => {
        schimba(null);
        rezolva(r);
      },
    }),
  );
}
export const useIntrebare = () =>
  useSyncExternalStore((f) => {
    ascultatori.add(f);
    return () => ascultatori.delete(f);
  }, () => deschisa);
