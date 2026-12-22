import type { ReactNode } from 'react';

/** Stare goală: ce e aici și ce poți face. */
export function Gol({ pictograma, titlu, children, actiune }: {
  pictograma?: ReactNode;
  titlu: string;
  children?: ReactNode;
  actiune?: ReactNode;
}) {
  return (
    <div className="ui-placeholder">
      {pictograma}
      <strong>{titlu}</strong>
      {children && <p>{children}</p>}
      {actiune}
    </div>
  );
}
