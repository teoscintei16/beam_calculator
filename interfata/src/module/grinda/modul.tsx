import { RulerDimensionLine } from 'lucide-react';
import { definesteModul } from '@/comune/modul';
import { cere } from './cereri';
import { EcranGrinda } from './EcranGrinda';

export default definesteModul({
  cheie: 'grinda', titlu: 'Grinda', pictograma: RulerDimensionLine, ordine: 30, Ecran: EcranGrinda,
  comenzi: ({ proiect, aplicatie }) =>
    proiect.grinzi.length === 0 ? [] : [
      ...(aplicatie.module.propunere ? [{ id: 'grinda-propune', titlu: 'Propune armarea grindei', grup: 'Grinda', tasta: 'Ctrl+Enter', f: () => cere('propune') }] : []),
      { id: 'grinda-lista', titlu: 'Lista grinzilor', grup: 'Grinda', tasta: 'Ctrl+L', f: () => cere('lista') },
      { id: 'grinda-redenumeste', titlu: 'Redenumește grinda', grup: 'Grinda', tasta: 'F2', f: () => cere('redenumeste') },
      { id: 'grinda-urmatoarea', titlu: 'Grinda următoare', grup: 'Grinda', tasta: 'Alt+ArrowDown', f: () => cere('urmatoarea') },
      { id: 'grinda-precedenta', titlu: 'Grinda precedentă', grup: 'Grinda', tasta: 'Alt+ArrowUp', f: () => cere('precedenta') },
      { id: 'grinda-incadreaza', titlu: 'Încadrează schița', grup: 'Grinda', f: () => cere('incadreaza') },
      { id: 'grinda-calculeaza', titlu: 'Calculează grinda', grup: 'Grinda', tasta: 'F9', f: () => cere('calculeaza') },
      { id: 'grinda-exporta', titlu: 'Exportă schița', grup: 'Grinda', detaliu: 'ultimul format', tasta: 'Ctrl+E', f: () => cere('exporta') },
    ],
});
