/** Un rând din Setări: eticheta și explicația în stânga, controlul în dreapta. */
import type { ReactNode } from 'react';
import { RotateCcw } from 'lucide-react';
import { Buton } from '@/comune/ui';

export function RandSetare({
  eticheta,
  ajutor,
  revino,
  children,
}: {
  eticheta: string;
  ajutor?: string;
  /** Prezent numai când valoarea diferă de cea implicită. */
  revino?: () => void;
  children: ReactNode;
}) {
  return (
    <div className="setari-rand" data-modificat={!!revino}>
      <div>
        <strong>{eticheta}</strong>
        {ajutor && <p>{ajutor}</p>}
      </div>
      <div className="setari-control">
        {revino && (
          <Buton
            mic
            fel="discret"
            pictograma={<RotateCcw size={12} />}
            aria-label={`Revino la implicit: ${eticheta}`}
            title="Schimbată față de implicit. Revino."
            onClick={revino}
          />
        )}
        {children}
      </div>
    </div>
  );
}
