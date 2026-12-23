/** Grinzile deschise de la pornirea programului, cea mai recentă prima. */
import { useSyncExternalStore } from 'react';

const MAXIM = 8;
let ids: readonly string[] = [];
const ascultatori = new Set<() => void>();
const pune = (noi: readonly string[]) => {
  ids = noi;
  ascultatori.forEach((f) => f());
};

/** O grindă deja în listă își păstrează locul, ca lista să nu sară la fiecare clic. */
export const tineMinte = (id: string) => void (ids.includes(id) || pune([id, ...ids].slice(0, MAXIM)));
export const inchide = (id: string) => pune(ids.filter((x) => x !== id));
export const golesteDeschise = () => pune([]);
export const useDeschise = () =>
  useSyncExternalStore((f) => {
    ascultatori.add(f);
    return () => ascultatori.delete(f);
  }, () => ids);
