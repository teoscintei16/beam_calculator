import { Fragment } from 'react';

const INDICE = /\b([MVAc])_(Rd,s|Rd|Ed|etr|G|sup|inf|s)\b/;

/** „M_Rd / M_Ed” scris cu indici, în text obișnuit. */
export const Indici = ({ text }: { text: string }) => text.split(INDICE).map((b, i) => (i % 3 === 2 ? <sub key={i}>{b}</sub> : <Fragment key={i}>{b}</Fragment>));

/** Același lucru în interiorul unui `<text>` cu mărimea dată. */
export function TextCuIndici({ text, marime }: { text: string; marime: number }) {
  const bucati = text.split(INDICE); // text, literă, indice, text, literă, indice, …, text
  const jos = 0.18 * marime;
  return bucati.map((b, i) => {
    if (i % 3 === 1) return <Fragment key={i}>{b}</Fragment>;
    if (i % 3 === 2) return <tspan key={i} dy={jos} fontSize={0.72 * marime}>{b}</tspan>;
    return <tspan key={i} dy={i ? -jos : undefined}>{b}</tspan>;
  });
}
