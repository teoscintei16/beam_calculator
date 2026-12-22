import type { ReactNode } from 'react';

/** O parte a panoului din dreapta. */
export function Sectiune({ titlu, actiune, children }: { titlu: ReactNode; actiune?: ReactNode; children: ReactNode }) {
  return (
    <section className="panou-sectiune">
      <header><h3>{titlu}</h3>{actiune}</header>
      {children}
    </section>
  );
}
