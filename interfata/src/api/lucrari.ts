/** Starea lucrărilor din fundal, primită prin evenimente. */
import { useSyncExternalStore } from 'react';

export interface StareLucrare {
  id: string;
  nume: string;
  stare: 'ruleaza' | 'gata' | 'eroare' | 'anulata';
  k: number;
  n: number;
  text: string;
  eroare: { cod: string; mesaj: string; detalii: Record<string, unknown> } | null;
  rezultat?: unknown;
}

let lucrari: ReadonlyMap<string, StareLucrare> = new Map();
const ascultatori = new Set<() => void>();

export function primesteLucrare(l: StareLucrare) {
  const vechi = lucrari.get(l.id);
  if (vechi && vechi.stare !== 'ruleaza') return; // răspunsul la pornire poate veni după sfârșit
  lucrari = new Map(lucrari).set(l.id, l);
  ascultatori.forEach((f) => f());
}
export function uitaLucrare(id: string) {
  const nou = new Map(lucrari);
  if (nou.delete(id)) {
    lucrari = nou;
    ascultatori.forEach((f) => f());
  }
}
const aboneaza = (f: () => void) => {
  ascultatori.add(f);
  return () => ascultatori.delete(f);
};
export const lucrareaCu = (id: string) => lucrari.get(id);
export const laSchimbareLucrari = aboneaza;
export const useLucrari = () => useSyncExternalStore(aboneaza, () => lucrari);
