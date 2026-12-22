import type { ReactNode } from 'react';

export function Card({ titlu, detaliu, actiune, subsol, faraSpatiu, children }: {
  titlu: ReactNode;
  detaliu?: ReactNode;
  actiune?: ReactNode;
  subsol?: ReactNode;
  /** Conținutul merge până la margini (tabele). */
  faraSpatiu?: boolean;
  children: ReactNode;
}) {
  return (
    <section className="ui-card">
      <div className="ui-card-head">
        <div>
          <h2>{titlu}</h2>
          {detaliu && <p>{detaliu}</p>}
        </div>
        {actiune}
      </div>
      {faraSpatiu ? children : <div className="ui-card-body">{children}</div>}
      {subsol && <div className="ui-card-foot">{subsol}</div>}
    </section>
  );
}
