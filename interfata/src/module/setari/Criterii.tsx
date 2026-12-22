/** Ordinea criteriilor de comparare: primul care deosebește două soluții decide. */
import { motion } from 'motion/react';
import { ArrowDown, ArrowUp } from 'lucide-react';
import { tranzitie } from '@/comune/miscare';
import { Buton, Card, Comutator } from '@/comune/ui';
import { CampText } from './Ciorna';
import type { Schema } from './useReguli';

export interface Criteriu {
  cheie: string;
  activ: boolean;
  prag: number | null;
  trepte: number | null;
}
const CU_PRAG = 'diametru_max';

export function Criterii({
  titlu,
  criterii,
  disponibile,
  salveaza,
}: {
  titlu: string;
  criterii: Criteriu[];
  disponibile: Schema['criterii'];
  salveaza: (criterii: Criteriu[]) => Promise<unknown>;
}) {
  const info = (cheie: string) => disponibile.find((c) => c.cheie === cheie);
  const muta = (i: number, d: number) => {
    const nou = [...criterii];
    [nou[i], nou[i + d]] = [nou[i + d], nou[i]];
    void salveaza(nou);
  };
  const schimba = (i: number, ce: Partial<Criteriu>) =>
    salveaza(criterii.map((c, j) => (j === i ? { ...c, ...ce } : c)));
  const lipsa = disponibile.filter((d) => !criterii.some((c) => c.cheie === d.cheie));
  return (
    <Card titlu={titlu} detaliu="Primul criteriu activ care deosebește două soluții decide.">
      <ol className="setari-criterii">
        {criterii.map((c, i) => {
          const nume = info(c.cheie)?.eticheta ?? c.cheie;
          return (
            <motion.li
              key={c.cheie}
              layout="position"
              transition={tranzitie(0.22)}
              data-oprit={!c.activ}
              title={info(c.cheie)?.ajutor}
            >
              <span className="num">{i + 1}</span>
              <Comutator eticheta={nume} activ={c.activ} schimba={(activ) => void schimba(i, { activ })} />
              <strong>{nume}</strong>
              {c.cheie === CU_PRAG &&
                (['prag', 'trepte'] as const).map((k) => (
                  <label key={k}>
                    {k}
                    <CampText
                      eticheta={`${nume}: ${k}`}
                      text={c[k] === null ? '' : String(c[k])}
                      numeric={{ minim: 0, pas: 1 }}
                      trimite={(t) => schimba(i, { [k]: t.trim() === '' ? null : Number(t) })}
                    />
                  </label>
                ))}
              <Buton
                mic
                fel="discret"
                pictograma={<ArrowUp size={13} />}
                aria-label={`Mută mai sus: ${nume}`}
                disabled={i === 0}
                onClick={() => muta(i, -1)}
              />
              <Buton
                mic
                fel="discret"
                pictograma={<ArrowDown size={13} />}
                aria-label={`Mută mai jos: ${nume}`}
                disabled={i === criterii.length - 1}
                onClick={() => muta(i, 1)}
              />
            </motion.li>
          );
        })}
      </ol>
      {lipsa.length > 0 && (
        <select
          className="ui-select"
          aria-label={`Adaugă un criteriu: ${titlu}`}
          value=""
          onChange={(e) =>
            void salveaza([...criterii, { cheie: e.target.value, activ: true, prag: null, trepte: null }])
          }
        >
          <option value="" disabled>
            Adaugă un criteriu…
          </option>
          {lipsa.map((d) => (
            <option key={d.cheie} value={d.cheie}>
              {d.eticheta}
            </option>
          ))}
        </select>
      )}
    </Card>
  );
}
