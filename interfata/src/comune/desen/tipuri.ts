/** Tipurile desenului venit din Python (`beam_calculator/desen/`) și ajutoarele de geometrie. */
import type { CheieDesen, CurbaDesen, Desen, DiagramaDesen, NumarDesen, SageataDesen, ZonaDesen } from '@/api/tipuri';

export type { CheieDesen, CurbaDesen, Desen, DiagramaDesen, NumarDesen, SageataDesen, ZonaDesen };
export type ElementDesen = Desen['elemente'][number];
export type Strat = ElementDesen['strat'];
export type Punct = readonly [number, number];

export const aceeasiCheie = (a: CheieDesen | null, b: CheieDesen | null) =>
  a === b || (!!a && !!b && a.rol === b.rol && a.deschidere === b.deschidere && a.sectiune === b.sectiune);
export const textCheie = (c: CheieDesen) => `${c.rol}-${c.deschidere}-${c.sectiune ?? ''}`;

export const cale = (linii: readonly (readonly (readonly number[])[])[]) =>
  linii.map((l) => `M${l.map((p) => `${p[0]} ${p[1]}`).join('L')}`).join('');

/** Curba unei săgeți de la `a` la `b`, prin punctul de control `c`. */
export const caleCurba = (a: Punct, c: Punct, b: Punct) => `M${a[0]} ${a[1]}Q${c[0]} ${c[1]} ${b[0]} ${b[1]}`;
export const mijlocCurba = (a: Punct, c: Punct, b: Punct): Punct =>
  [0.25 * a[0] + 0.5 * c[0] + 0.25 * b[0], 0.25 * a[1] + 0.5 * c[1] + 0.25 * b[1]];

/** Vârful săgeții, pe tangenta de la capăt; `h` = lungimea lui. */
export function varf(c: Punct, b: Punct, h: number): string {
  const [dx, dy] = [b[0] - c[0], b[1] - c[1]];
  const l = Math.hypot(dx, dy) || 1;
  const [ux, uy] = [dx / l, dy / l];
  const p = [b, [b[0] - h * ux - (h / 2) * uy, b[1] - h * uy + (h / 2) * ux], [b[0] - h * ux + (h / 2) * uy, b[1] - h * uy - (h / 2) * ux]];
  return p.map((x) => x.join(',')).join(' ');
}
