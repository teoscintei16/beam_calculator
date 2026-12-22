import { type ReactNode, useEffect, useRef } from 'react';
import { ChevronDown } from 'lucide-react';

/** Meniu derulant; orice buton din el îl închide, la fel Escape și clicul în afară. */
export function Meniu({ eticheta, dezactivat, children }: { eticheta: ReactNode; dezactivat?: boolean; children: ReactNode }) {
  const nod = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const inchide = (e: Event) => {
      const d = nod.current;
      if (!d?.open) return;
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !d.contains(e.target as Node)) d.open = false;
    };
    document.addEventListener('pointerdown', inchide);
    document.addEventListener('keydown', inchide);
    return () => {
      document.removeEventListener('pointerdown', inchide);
      document.removeEventListener('keydown', inchide);
    };
  }, []);
  return (
    <details ref={nod} className="ui-menu" onToggle={(e) => dezactivat && (e.currentTarget.open = false)}>
      <summary aria-disabled={dezactivat}>
        {eticheta}
        <ChevronDown size={13} aria-hidden />
      </summary>
      {!dezactivat && (
        <div className="ui-menu-content" onClick={(e) => (e.target as HTMLElement).closest('button') && nod.current && (nod.current.open = false)}>
          {children}
        </div>
      )}
    </details>
  );
}
