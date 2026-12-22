import { motion } from 'motion/react';
import { PlugZap, Redo2, Save, Search, Undo2, Unplug } from 'lucide-react';
import { comandaFereastra } from '@/api/punte';
import { numeFisier } from '@/comune/formatare';
import { ARC, useNivelAnimatii } from '@/comune/miscare';
import type { Context, ModulInterfata } from '@/comune/modul';
import { mergiLa, useLoc } from '@/comune/navigare';
import { Buton } from '@/comune/ui';
import { anuleaza, refa, salveaza } from '@/comune/actiuniProiect';
import { Semn } from '@/comune/Semn';
import { ComenziFereastra } from './ComenziFereastra';

/** Apăsarea pe zona liberă mută fereastra; a doua apăsare o maximizează. */
function apasaTitlul(e: React.PointerEvent) {
  if (e.button !== 0 || (e.target as HTMLElement).closest('button')) return;
  comandaFereastra(e.detail >= 2 ? 'maximizeaza' : 'trage', 'titlu');
}

/** Bara de titlu a ferestrei: ecranele, proiectul, conexiunea și comenzile ferestrei. Se trage de ea ca să muți fereastra. */
export function BaraTitlu({ context, module, cauta }: { context: Context; module: readonly ModulInterfata[]; cauta: () => void }) {
  const { ecran } = useLoc();
  const nivel = useNivelAnimatii();
  const { proiect, aplicatie } = context;
  const { conectat, fisier } = aplicatie.etabs;
  return (
    <header className="bara-titlu" onPointerDown={apasaTitlul}>
      <button type="button" className="marca" onClick={() => mergiLa('start')} aria-label="Pagina de start">
        <Semn marime={20} />
        <strong>Grinzi</strong>
      </button>
      <nav aria-label="Ecrane">
        {module.filter((m) => m.inBara !== false).map((m) => (
          <button key={m.cheie} type="button" aria-current={ecran === m.cheie ? 'page' : undefined} onClick={() => mergiLa(m.cheie)}>
            {ecran === m.cheie && <motion.i layoutId="ecran-activ" transition={nivel === 'complete' ? ARC : { duration: 0 }} />}
            <m.pictograma size={14} aria-hidden />
            <span>{m.titlu}</span>
          </button>
        ))}
      </nav>
      <div className="titlu-proiect" title={proiect.cale ?? undefined}>
        {proiect.nume}
        {proiect.modificat && <span className="nesalvat" title="Modificări nesalvate"><span className="visually-hidden">nesalvat</span></span>}
      </div>
      <div className="unelte">
        <Buton mic fel="discret" pictograma={<Undo2 size={15} />} aria-label="Anulează" title={proiect.istoric.anulare ? `Anulează: ${proiect.istoric.anulare} (Ctrl+Z)` : 'Nimic de anulat'} disabled={!proiect.istoric.anulare} onClick={() => void anuleaza()} />
        <Buton mic fel="discret" pictograma={<Redo2 size={15} />} aria-label="Refă" title={proiect.istoric.refacere ? `Refă: ${proiect.istoric.refacere} (Ctrl+Y)` : 'Nimic de refăcut'} disabled={!proiect.istoric.refacere} onClick={() => void refa()} />
        <Buton mic fel="discret" pictograma={<Save size={15} />} aria-label="Salvează" title="Salvează (Ctrl+S)" disabled={!proiect.modificat && !!proiect.cale} onClick={() => void salveaza()} />
        <button type="button" className="cauta" onClick={cauta}><Search size={13} aria-hidden /><span>Caută</span><kbd>Ctrl+K</kbd></button>
        <button type="button" className="pastila" data-conectat={conectat} title={fisier || 'Alege instanța ETABS'} onClick={() => mergiLa('start', { etabs: 1 })}>
          {conectat ? <PlugZap size={13} aria-hidden /> : <Unplug size={13} aria-hidden />}
          <span>{conectat ? numeFisier(fisier) : 'ETABS neconectat'}</span>
        </button>
      </div>
      <ComenziFereastra />
    </header>
  );
}
