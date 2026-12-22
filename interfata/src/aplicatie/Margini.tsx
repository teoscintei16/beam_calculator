import { comandaFereastra, inFereastra } from '@/api/punte';

const ZONE = ['sus', 'jos', 'stanga', 'dreapta', 'stanga-sus', 'dreapta-sus', 'stanga-jos', 'dreapta-jos'];

/** Marginile ferestrei fără chenar: de aici se redimensionează. */
export function Margini() {
  if (!inFereastra()) return null;
  return ZONE.map((z) => <i key={z} className={`margine ${z}`} aria-hidden onPointerDown={(e) => e.button === 0 && comandaFereastra('trage', z)} />);
}
