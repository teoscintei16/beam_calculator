/** Mesaje scurte, afișate de cadru. Erorile rămân până sunt închise. */
import { useSyncExternalStore } from 'react';

export interface Notificare {
  id: number;
  fel: 'info' | 'eroare';
  text: string;
  actiune?: { text: string; f: () => void };
}
let lista: readonly Notificare[] = [];
let numar = 0;
const ascultatori = new Set<() => void>();
const schimba = (nou: readonly Notificare[]) => {
  lista = nou;
  ascultatori.forEach((f) => f());
};

export function anunta(text: string, optiuni: Partial<Pick<Notificare, 'fel' | 'actiune'>> = {}) {
  const n: Notificare = { id: ++numar, fel: 'info', text, ...optiuni };
  schimba([...lista.filter((x) => x.text !== text), n].slice(-4));
  if (n.fel === 'info') setTimeout(() => inchideNotificarea(n.id), n.actiune ? 7000 : 3800);
}
/** Pentru `catch`: arată mesajul erorii venite din program. */
export const anuntaEroarea = (e: unknown) => anunta(e instanceof Error ? e.message : String(e), { fel: 'eroare' });
export const inchideNotificarea = (id: number) => schimba(lista.filter((x) => x.id !== id));
export const useNotificari = () =>
  useSyncExternalStore((f) => {
    ascultatori.add(f);
    return () => ascultatori.delete(f);
  }, () => lista);
