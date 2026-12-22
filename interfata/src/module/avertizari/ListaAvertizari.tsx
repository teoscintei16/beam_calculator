/** Cardurile pe grinzi. Cât există blocante sau atenționări, informativele stau restrânse dedesubt. */
import { useState } from 'react';
import { motion } from 'motion/react';
import { ChevronRight } from 'lucide-react';
import { cate } from '@/comune/formatare';
import { element } from '@/comune/miscare';
import { mergiLa } from '@/comune/navigare';
import { Buton, Card } from '@/comune/ui';
import { FORME, type Grup, peGrinzi } from './gravitati';
import { RandAvertizare } from './RandAvertizare';

function CarduriGrinzi({ grupuri }: { grupuri: readonly Grup[] }) {
  return peGrinzi(grupuri).map((g, i) => (
    <motion.div key={g.id} variants={element} initial="intra" animate="aici" custom={i}>
      <Card
        titlu={g.nume}
        detaliu={`${g.etaj ? `etaj ${g.etaj} · ` : ''}${cate(g.grupuri.length, 'cauză', 'cauze')}`}
        faraSpatiu
        actiune={
          <Buton mic onClick={() => mergiLa('grinda', { id: g.id })}>
            Deschide grinda
          </Buton>
        }
      >
        <ul>
          {g.grupuri.map((x) => (
            <RandAvertizare key={x.cheie} grup={x} />
          ))}
        </ul>
      </Card>
    </motion.div>
  ));
}

export function ListaAvertizari({ grupuri, restrange }: { grupuri: readonly Grup[]; restrange: boolean }) {
  const [deschise, setDeschise] = useState(false);
  const grave = grupuri.filter((g) => g.gravitate !== 'info');
  const informative = grupuri.filter((g) => g.gravitate === 'info');
  if (!restrange || !grave.length || !informative.length) return <CarduriGrinzi grupuri={grupuri} />;
  const numar = informative.reduce((n, g) => n + g.numar, 0);
  return (
    <>
      <CarduriGrinzi grupuri={grave} />
      <Buton
        className="avertizari-informative"
        pictograma={<ChevronRight size={14} aria-hidden />}
        aria-expanded={deschise}
        onClick={() => setDeschise(!deschise)}
      >
        {FORME.info.multe} ({numar})
      </Buton>
      {deschise && <CarduriGrinzi grupuri={informative} />}
    </>
  );
}
