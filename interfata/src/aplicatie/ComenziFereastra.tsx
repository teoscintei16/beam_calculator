import { Minus, Square, X } from 'lucide-react';
import { comandaFereastra, inFereastra } from '@/api/punte';

/** Minimizează, maximizează, închide. Fereastra nu are chenar Windows, deci orice ecran întreg are nevoie de ele. */
export function ComenziFereastra() {
  if (!inFereastra()) return null;
  return (
    <div className="comenzi-fereastra">
      <button type="button" aria-label="Minimizează" onClick={() => comandaFereastra('minimizeaza')}><Minus size={15} /></button>
      <button type="button" aria-label="Maximizează sau restaurează" onClick={() => comandaFereastra('maximizeaza')}><Square size={12} /></button>
      <button type="button" className="inchide" aria-label="Închide programul" onClick={() => comandaFereastra('inchide')}><X size={16} /></button>
    </div>
  );
}
