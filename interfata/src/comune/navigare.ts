/** Ecranul curent. Un ecran trece la altul prin nume, fără să îl importe: `mergiLa('grinda', { id })`. */
import { useSyncExternalStore } from 'react';

export type Parametri = Record<string, string | number | undefined>;
export interface Loc {
  ecran: string;
  parametri: Parametri;
}

let loc: Loc = { ecran: 'start', parametri: {} };
const inapoi: Loc[] = [];
const ascultatori = new Set<() => void>();
const anunta = () => ascultatori.forEach((f) => f());

/** O schimbare de ecran poate fi oprită (ex. un formular nesalvat): întoarce false. */
type Paznic = () => boolean;
const paznici = new Set<Paznic>();
export const pazeste = (p: Paznic) => {
  paznici.add(p);
  return () => paznici.delete(p);
};

export function mergiLa(ecran: string, parametri: Parametri = {}) {
  if ([...paznici].some((p) => !p())) return;
  if (loc.ecran !== ecran) inapoi.push(loc);
  if (inapoi.length > 50) inapoi.shift();
  loc = { ecran, parametri };
  anunta();
}
export function mergiInapoi() {
  const vechi = inapoi.pop();
  if (!vechi) return;
  loc = vechi;
  anunta();
}
export const locCurent = () => loc;
export const useLoc = () =>
  useSyncExternalStore((f) => {
    ascultatori.add(f);
    return () => ascultatori.delete(f);
  }, locCurent);
