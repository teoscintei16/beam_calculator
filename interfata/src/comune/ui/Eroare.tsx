import type { ReactNode } from 'react';

export function Eroare({ mesaj, actiune }: { mesaj: string; actiune?: ReactNode }) {
  return (
    <div className="ui-error" role="alert">
      <span>{mesaj}</span>
      {actiune}
    </div>
  );
}
