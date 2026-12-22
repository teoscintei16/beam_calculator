import { type ReactNode, useEffect, useId, useRef } from 'react';
import { X } from 'lucide-react';
import { clase } from '../clase';
import { Buton } from './Buton';

/** Dialog modal: Escape și fundalul închid (dacă `inchide` există), focusul rămâne înăuntru și revine la sfârșit. */
export function Dialog({ titlu, subtitlu, marime, inchide, subsol, children }: {
  titlu: ReactNode;
  subtitlu?: ReactNode;
  marime?: 'medium' | 'wide';
  inchide?: () => void;
  subsol?: ReactNode;
  children: ReactNode;
}) {
  const id = useId();
  const cadru = useRef<HTMLElement>(null);
  const laInchidere = useRef(inchide);
  useEffect(() => {
    laInchidere.current = inchide;
  });
  useEffect(() => {
    const inainte = document.activeElement as HTMLElement | null;
    const focusabile = () =>
      [...(cadru.current?.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select, textarea, a[href], [tabindex="0"]') ?? [])];
    (cadru.current?.querySelector<HTMLElement>('[data-focus]') ?? focusabile()[1] ?? cadru.current)?.focus();
    const tasta = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        laInchidere.current?.();
      } else if (e.key === 'Tab') {
        const f = focusabile();
        const capat = e.shiftKey ? f[0] : f[f.length - 1];
        if (f.length && document.activeElement === capat) {
          e.preventDefault();
          (e.shiftKey ? f[f.length - 1] : f[0]).focus();
        }
      }
    };
    const nod = cadru.current;
    nod?.addEventListener('keydown', tasta);
    return () => {
      nod?.removeEventListener('keydown', tasta);
      inainte?.focus?.();
    };
  }, []);
  return (
    <div className="ui-modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && inchide?.()}>
      <section ref={cadru} className={clase('ui-modal', marime)} role="dialog" aria-modal="true" aria-labelledby={id} tabIndex={-1}>
        <header className="ui-modal-head">
          <div>
            <h2 id={id}>{titlu}</h2>
            {subtitlu && <p>{subtitlu}</p>}
          </div>
          {inchide && <Buton fel="discret" pictograma={<X size={18} />} aria-label="Închide dialogul" onClick={inchide} />}
        </header>
        <div className="ui-modal-body">{children}</div>
        {subsol && <footer className="ui-modal-foot">{subsol}</footer>}
      </section>
    </div>
  );
}
