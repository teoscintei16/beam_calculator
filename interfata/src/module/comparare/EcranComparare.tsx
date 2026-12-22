/** Grinzi între proiecte: import (cu comparare) și export. Nimic nu se scrie înainte de confirmare. */
import { useEffect, useState } from 'react';
import type { Parametri } from '@/comune/navigare';
import { Segmente } from '@/comune/ui';
import { Export } from './Export';
import { Import } from './Import';
import './comparare.css';

type Fila = 'import' | 'export';
const FILE = [
  ['import', 'Importă din alt proiect'],
  ['export', 'Exportă ca proiect nou'],
] as const;

export function EcranComparare({ parametri }: { parametri: Parametri }) {
  const [fila, setFila] = useState<Fila>(parametri.fila === 'export' ? 'export' : 'import');
  useEffect(() => {
    if (parametri.fila) setFila(parametri.fila === 'export' ? 'export' : 'import');
  }, [parametri]);
  return (
    <div className="comparare">
      <header>
        <h1>Grinzi între proiecte</h1>
        <Segmente eticheta="Ce faci" valoare={fila} variante={FILE} schimba={setFila} />
      </header>
      {fila === 'import' ? <Import /> : <Export />}
    </div>
  );
}
