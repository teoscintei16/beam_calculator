import { useState } from 'react';
import { motion } from 'motion/react';
import { ArrowRight, Check, ChevronDown, RotateCw } from 'lucide-react';
import { useActiune } from '@/api/folosire';
import { EroarePunte } from '@/api/punte';
import type { GrindaPropunereTot, RezultatPropunereTot } from '@/api/tipuri';
import { Indici } from '@/comune/desen/TextCuIndici';
import { cate, raport } from '@/comune/formatare';
import { element } from '@/comune/miscare';
import { Buton, Dialog, Eroare, Insigna } from '@/comune/ui';

/** Propunerea pe tot etajul, înainte de aplicare: ce se schimbă la fiecare grindă. Proiectul e neatins până la „Aplică”. */
export function PreviziuneTot({ rezultat, inchide, aplicat, dinNou }: {
  rezultat: RezultatPropunereTot; inchide: () => void; aplicat: (grinzi: number) => void; dinNou: () => void;
}) {
  const aplica = useActiune('propunere.aplica_tot');
  const [deschisa, setDeschisa] = useState<string | null>(null);
  const { grinzi, verificate, total, schimbate } = rezultat;
  const depasita = aplica.error instanceof EroarePunte && aplica.error.cod === 'proiect_schimbat';
  const ordonate = [...grinzi].sort((a, b) => Number(a.ok) - Number(b.ok) || b.schimbari.length - a.schimbari.length);
  return (
    <Dialog titlu={schimbate ? `Armare propusă pentru ${cate(schimbate, 'grindă', 'grinzi')}` : 'Armarea actuală rămâne'} marime="wide" inchide={inchide}
      subtitlu={`${verificate} din ${total} trec toate verificările.${rezultat.redistribuiri_eliminate ? ' Redistribuirile salvate se elimină.' : ''}`}
      subsol={
        <>
          <Buton fel="discret" onClick={inchide}>{schimbate ? 'Renunță' : 'Închide'}</Buton>
          {depasita ? <Buton fel="principal" pictograma={<RotateCw size={14} />} onClick={dinNou}>Propune din nou</Buton>
            : schimbate > 0 && <Buton fel="principal" data-focus pictograma={<Check size={14} />} disabled={aplica.isPending}
              onClick={() => aplica.mutate({}, { onSuccess: () => aplicat(schimbate) })}>Aplică</Buton>}
        </>
      }>
      {aplica.error && <Eroare mesaj={aplica.error.message} />}
      <ul className="propuse">
        {ordonate.map((g, i) => (
          <motion.li key={g.id} variants={element} initial="intra" animate="aici" custom={i}>
            <Rand g={g} deschisa={deschisa === g.id} comuta={() => setDeschisa((d) => (d === g.id ? null : g.id))} />
          </motion.li>
        ))}
      </ul>
    </Dialog>
  );
}

function Rand({ g, deschisa, comuta }: { g: GrindaPropunereTot; deschisa: boolean; comuta: () => void }) {
  const schimbata = g.schimbari.length > 0;
  return (
    <>
      <button type="button" aria-expanded={schimbata ? deschisa : undefined} disabled={!schimbata} onClick={comuta}>
        <strong>{g.titlu}</strong>
        <span className="num">{raport(g.inainte.raport)}<ArrowRight size={12} aria-label="devine" />{raport(g.dupa.raport)}</span>
        <Insigna stare={g.dupa.stare} faraText />
        <small>{schimbata ? cate(g.schimbari.length, 'schimbare', 'schimbări') : 'neschimbată'}</small>
        {schimbata && <ChevronDown size={14} className="sageata" aria-hidden />}
      </button>
      {!g.ok && <p className="ui-note"><Indici text={g.text} /></p>}
      {deschisa && <ul className="schimbari">{g.schimbari.map((x) => <li key={x}>{x}</li>)}</ul>}
    </>
  );
}
