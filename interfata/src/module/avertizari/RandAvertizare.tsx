/** O cauză la o grindă: clic = grinda, pe prima deschidere atinsă; săgeata arată toate locurile. */
import { useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { ChevronRight } from 'lucide-react';
import { clase } from '@/comune/clase';
import { Indici } from '@/comune/desen/TextCuIndici';
import { tranzitie } from '@/comune/miscare';
import { mergiLa } from '@/comune/navigare';
import { FORME, type Grup, SURSE } from './gravitati';

const spre = (id: string, deschidere: number | null) =>
  mergiLa('grinda', { id, deschidere: deschidere ?? undefined });

export function RandAvertizare({ grup }: { grup: Grup }) {
  const [desfacut, setDesfacut] = useState(false);
  const { Semn, nume } = FORME[grup.gravitate];
  const loc = [...new Set(grup.aparitii.map((a) => a.eticheta || 'toată grinda'))].join(', ');
  return (
    <li className={clase('avertizare', grup.gravitate)}>
      <div className="avertizare-cap">
        {grup.numar === 1 ? (
          <span className="avertizare-desface" />
        ) : (
          <button
            type="button"
            className="avertizare-desface"
            aria-expanded={desfacut}
            aria-label={`${desfacut ? 'Ascunde' : 'Arată'} aparițiile: ${grup.cauza}`}
            onClick={() => setDesfacut(!desfacut)}
          >
            <ChevronRight size={14} aria-hidden />
          </button>
        )}
        <button
          type="button"
          className="avertizare-text"
          onClick={() => spre(grup.grinda_id, grup.aparitii[0].deschidere)}
        >
          <span className="avertizare-semn" title={nume}>
            <Semn size={14} aria-hidden />
            <span className="visually-hidden">{nume}</span>
          </span>
          <span>
            <strong><Indici text={grup.cauza} /></strong>
            <small>
              {loc} · {SURSE[grup.sursa] ?? grup.sursa}
            </small>
          </span>
          {grup.numar > 1 && (
            <em className="num" title={`${grup.numar} apariții`}>
              ×{grup.numar}
            </em>
          )}
        </button>
      </div>
      <AnimatePresence initial={false}>
        {desfacut && (
          <motion.ul
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={tranzitie(0.22)}
          >
            {grup.aparitii.map((a, i) => (
              <li key={i}>
                <button type="button" onClick={() => spre(grup.grinda_id, a.deschidere)}>
                  <small>{a.eticheta || 'toată grinda'}</small>
                  <span><Indici text={a.text} /></span>
                </button>
              </li>
            ))}
          </motion.ul>
        )}
      </AnimatePresence>
    </li>
  );
}
