import { motion } from 'motion/react';
import { tranzitie } from '@/comune/miscare';

/** Semnul programului: o grindă armată pe două reazeme. La pornire se desenează. */
export function Semn({ marime = 20, animat = false }: { marime?: number; animat?: boolean }) {
  const linie = (d: string, i: number, grosime = 2) => (
    <motion.path d={d} strokeWidth={grosime} initial={animat ? { pathLength: 0, opacity: 0 } : false} animate={{ pathLength: 1, opacity: 1 }} transition={tranzitie(0.6, i * 0.11)} />
  );
  return (
    <svg width={marime} height={marime} viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      {linie('M3 9H29V18H3Z', 0)}
      {linie('M7 18V27M25 18V27', 1)}
      {linie('M6 15.2H26', 2, 1.6)}
      {[10, 14, 18, 22].map((x, i) => <g key={x}>{linie(`M${x} 11.4V15.2`, 3 + i, 1.3)}</g>)}
    </svg>
  );
}
