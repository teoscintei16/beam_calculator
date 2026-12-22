/** O curbă a diagramelor. Când se schimbă, punctele curg spre locul nou: același id și tot atâtea puncte. */
import { motion } from 'motion/react';
import { clase } from '../clase';
import { tranzitie } from '../miscare';
import { cale, type CurbaDesen } from './tipuri';

export function CurbaDesenata({ e, clasa, intarziere }: { e: CurbaDesen; clasa: string; intarziere: number }) {
  const d = cale([e.puncte]) + (e.plin ? 'Z' : '');
  return (
    <motion.path className={clase(clasa, e.plin && 'plin')} strokeWidth={e.grosime}
      strokeDasharray={e.punctat ? `${4 * e.grosime} ${3 * e.grosime}` : undefined}
      initial={{ opacity: 0, d }} animate={{ opacity: 1, d }}
      transition={{ opacity: tranzitie(0.3, intarziere), d: tranzitie(0.6) }} />
  );
}
