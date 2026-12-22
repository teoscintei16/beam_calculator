/** Modulele și profilurile: ce apare în program. */
import { motion } from 'motion/react';
import { ShieldCheck, TriangleAlert } from 'lucide-react';
import { element } from '@/comune/miscare';
import { Card, Comutator, Segmente } from '@/comune/ui';
import type { ActiuniSetari, Modul, Setarile } from './useSetari';

const PROFILURI = [
  ['simplu', 'Simplu'],
  ['complet', 'Complet'],
  ['personalizat', 'Personalizat'],
] as const;

export function SectiuneModule({
  date,
  actiuni,
  module,
}: {
  date: Setarile;
  actiuni: ActiuniSetari;
  /** Cele de arătat (toate, sau cele găsite de căutare). */
  module: Modul[];
}) {
  const nume = (cheie: string) => date.module.find((m) => m.cheie === cheie)?.nume ?? cheie;
  const grupuri = [...new Set(module.map((m) => m.grup))];
  return (
    <>
      <div className="setari-profil">
        <span>Profil</span>
        <Segmente
          eticheta="Profil"
          valoare={date.profil}
          variante={PROFILURI}
          schimba={(p) => p !== 'personalizat' && void actiuni.profil(p)}
        />
        <p className="ui-note">„Personalizat” apare când alegi modulele unul câte unul.</p>
      </div>
      <p className="setari-nota">
        <ShieldCheck size={15} aria-hidden /> Verificările din normativ nu se pot opri: rămân active în orice
        profil.
      </p>
      {grupuri.map((grup) => (
        <Card key={grup} titlu={grup}>
          {module
            .filter((m) => m.grup === grup)
            .map((m, i) => (
              <Rand
                key={m.cheie}
                m={m}
                i={i}
                date={date}
                nume={nume}
                schimba={(activ) => void actiuni.modul(m.cheie, activ)}
              />
            ))}
        </Card>
      ))}
    </>
  );
}

function Rand({
  m,
  i,
  date,
  nume,
  schimba,
}: {
  m: Modul;
  i: number;
  date: Setarile;
  nume: (cheie: string) => string;
  schimba: (activ: boolean) => void;
}) {
  const folosit = date.module.filter((x) => x.depinde.includes(m.cheie)).map((x) => x.nume);
  return (
    <motion.div
      className="setari-rand"
      data-oprit={!m.activ}
      variants={element}
      initial="intra"
      animate="aici"
      custom={i}
    >
      <div>
        <strong>{m.nume}</strong>
        <p>{m.descriere}</p>
        {m.depinde.length > 0 && <p>Cere: {m.depinde.map(nume).join(', ')}</p>}
        {folosit.length > 0 && <p>Necesar pentru: {folosit.join(', ')}</p>}
        {m.date_in_proiect && (
          <p className="setari-avertisment" role="alert">
            <TriangleAlert size={14} aria-hidden /> Proiectul are date ale acestui modul. Ele rămân în proiect
            și în calcule, dar nu le vezi cât e oprit.
          </p>
        )}
      </div>
      <div className="setari-control">
        <span className="setari-stare">{m.activ ? 'Pornit' : 'Oprit'}</span>
        <Comutator eticheta={m.nume} activ={m.activ} schimba={schimba} />
      </div>
    </motion.div>
  );
}
