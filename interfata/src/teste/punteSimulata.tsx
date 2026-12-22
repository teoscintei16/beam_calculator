import type { ReactElement } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { EroarePunte, folosesteTransport } from '@/api/punte';
import type { Operatii } from '@/api/tipuri';

type Raspunsuri = { [K in keyof Operatii]?: Operatii[K]['da'] | ((cere: Operatii[K]['cere']) => Operatii[K]['da']) };

/** Punte simulată pentru teste: răspunde din `raspunsuri`, ține minte apelurile și poate trimite evenimente. */
export function punteSimulata(raspunsuri: Raspunsuri) {
  const apeluri: { nume: string; date: unknown }[] = [];
  let asculta: (nume: string, date: Record<string, unknown>) => void = () => {};
  folosesteTransport({
    async apel(nume, date) {
      apeluri.push({ nume, date });
      const r = raspunsuri[nume as keyof Operatii] as unknown;
      if (r === undefined) throw new EroarePunte('operatie_necunoscuta', `Operația ${nume} nu e simulată.`);
      return typeof r === 'function' ? (r as (d: unknown) => unknown)(date) : r;
    },
    asculta(f) {
      asculta = f;
      return () => {};
    },
  });
  return { apeluri, trimite: (nume: string, date: Record<string, unknown>) => asculta(nume, date) };
}

export function arata(element: ReactElement) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } });
  return render(<QueryClientProvider client={client}>{element}</QueryClientProvider>);
}
