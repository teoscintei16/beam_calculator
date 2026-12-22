/** Legătura cu Python: un apel cu răspuns și evenimente. Fereastra și dezvoltarea au același contract. */
import type { Operatii } from './tipuri';

export type NumeOperatie = keyof Operatii;
export type Cere<K extends NumeOperatie> = Operatii[K]['cere'];
export type Da<K extends NumeOperatie> = Operatii[K]['da'];
export type NumeLucrare = { [K in NumeOperatie]: Operatii[K]['lucrare'] extends true ? K : never }[NumeOperatie];
export type NumeSimplu = Exclude<NumeOperatie, NumeLucrare>;
export type Ascultator = (nume: string, date: Record<string, unknown>) => void;

/** O eroare prevăzută de program: `cod` e stabil, `message` e textul pentru utilizator. */
export class EroarePunte extends Error {
  constructor(
    readonly cod: string,
    mesaj: string,
    readonly detalii: Record<string, unknown> = {},
  ) {
    super(mesaj);
    this.name = 'EroarePunte';
  }
}

export interface Transport {
  apel(nume: string, date: unknown): Promise<unknown>;
  asculta(f: Ascultator): () => void;
}

interface Raspuns {
  ok: boolean;
  date?: unknown;
  eroare?: { cod: string; mesaj: string; detalii: Record<string, unknown> };
}

function desfa(text: string): unknown {
  const r = JSON.parse(text) as Raspuns;
  if (!r.ok) throw new EroarePunte(r.eroare?.cod ?? 'eroare', r.eroare?.mesaj ?? 'Eroare necunoscută', r.eroare?.detalii);
  return r.date;
}

interface ApiFereastra {
  apel(nume: string, date: unknown): Promise<string>;
  fereastra(actiune: string, valoare?: string): Promise<void>;
}
declare global {
  interface Window {
    pywebview?: { api: ApiFereastra };
    __grinzi?: (nume: string, date: Record<string, unknown>) => void;
  }
}

/** Fereastra programului: `window.pywebview.api`, disponibil după evenimentul `pywebviewready`. */
export function transportFereastra(): Transport {
  const gata = new Promise<ApiFereastra>((rezolva) => {
    if (window.pywebview?.api?.apel) rezolva(window.pywebview.api);
    else window.addEventListener('pywebviewready', () => rezolva(window.pywebview!.api), { once: true });
  });
  const ascultatori = new Set<Ascultator>();
  window.__grinzi = (nume, date) => ascultatori.forEach((f) => f(nume, date));
  return {
    apel: async (nume, date) => desfa(await (await gata).apel(nume, date)),
    asculta(f) {
      ascultatori.add(f);
      return () => ascultatori.delete(f);
    },
  };
}

/** Dezvoltare: puntea HTTP din `desktop/dezvoltare.py`, prin proxy-ul Vite. */
export function transportDezvoltare(): Transport {
  return {
    async apel(nume, date) {
      let r: Response;
      try {
        r = await fetch('/api/apel', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ nume, date }),
        });
      } catch {
        throw new EroarePunte('fara_punte', 'Programul nu răspunde.');
      }
      if (!r.ok) throw new EroarePunte('fara_punte', 'Programul nu răspunde. Pornește puntea de dezvoltare.');
      return desfa(await r.text());
    },
    asculta(f) {
      const flux = new EventSource('/api/evenimente');
      flux.onmessage = (e) => {
        const { nume, date } = JSON.parse(e.data as string) as { nume: string; date: Record<string, unknown> };
        f(nume, date);
      };
      return () => flux.close();
    },
  };
}

let transport: Transport | null = null;
const curent = () => (transport ??= import.meta.env.PROD ? transportFereastra() : transportDezvoltare());

export const folosesteTransport = (t: Transport) => {
  transport = t;
};
export const inFereastra = () => window.pywebview !== undefined;
export const comandaFereastra = (actiune: string, valoare?: string) =>
  void window.pywebview?.api.fereastra(actiune, valoare);

/** Cheamă o operație; ridică `EroarePunte` cu mesajul pentru utilizator. */
export async function apeleaza<K extends NumeOperatie>(nume: K, date: Cere<K>): Promise<Da<K>> {
  return (await curent().apel(nume, date)) as Da<K>;
}
export const asculta = (f: Ascultator) => curent().asculta(f);
