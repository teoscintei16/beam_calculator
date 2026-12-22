/** Citirea diagramelor cu mouse-ul: o linie la abscisa cursorului și valorile de acolo. */
import { type RefObject, useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { clase } from '../clase';
import { Indici } from './TextCuIndici';
import type { DiagramaDesen, Punct } from './tipuri';

export interface Citire {
  diagrama: DiagramaDesen;
  /** Abscisa în desen și distanța de la fața din stânga, în m. */
  x: number;
  distanta: number;
  /** Pe fibra întinsă (sus, jos); null = mărimea nu există acolo. */
  grupuri: { grup: string; valori: { nume: string; valoare: number | null }[] }[];
}

/** Valoarea unei mărimi la abscisa x, liniar între puncte; null în afara ei. */
export function valoareaLa(puncte: readonly Punct[], x: number): number | null {
  if (!puncte.length || x < puncte[0][0] || x > puncte[puncte.length - 1][0]) return null;
  const i = puncte.findIndex((p) => p[0] >= x);
  if (i <= 0) return puncte[0][1];
  const [[x1, y1], [x2, y2]] = [puncte[i - 1], puncte[i]];
  return y1 + ((y2 - y1) * (x - x1)) / (x2 - x1);
}

export function citeste(diagrame: readonly DiagramaDesen[], [x, y]: Punct): Citire | null {
  const diagrama = diagrame.find((d) => x >= d.x1 && x <= d.x2 && y >= d.y1 && y <= d.y2);
  if (!diagrama) return null;
  const grupuri: Citire['grupuri'] = [];
  for (const { grup, nume, puncte } of diagrama.serii) {
    const valoare = valoareaLa(puncte, x);
    let g = grupuri.find((o) => o.grup === grup);
    if (!g) grupuri.push((g = { grup, valori: [] }));
    // aceeași mărime poate avea mai multe porțiuni (M_Rd la stânga și la dreapta)
    const v = g.valori.find((o) => o.nume === nume);
    if (!v) g.valori.push({ nume, valoare });
    else v.valoare ??= valoare;
  }
  return { diagrama, x, distanta: (x - diagrama.x1) / 1000, grupuri };
}

interface Loc {
  px: number;
  py: number;
  spreStanga: boolean;
}

/** Stă în conținutul schiței; caseta cu valori se pune peste schiță, lângă cursor. */
export function CursorDiagrame({ svg, continut, diagrame }: { svg: RefObject<SVGSVGElement | null>; continut: RefObject<SVGGElement | null>; diagrame: readonly DiagramaDesen[] }) {
  const [cursor, setCursor] = useState<{ punct: Punct; loc: Loc } | null>(null);
  useEffect(() => {
    const nod = svg.current;
    if (!nod) return;
    const misca = (e: PointerEvent) => {
      const m = continut.current?.getScreenCTM?.();
      if (!m || e.buttons) return setCursor(null);
      const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse());
      const r = nod.getBoundingClientRect(), px = e.clientX - r.left;
      setCursor({ punct: [p.x, p.y], loc: { px, py: e.clientY - r.top, spreStanga: px > r.width / 2 } });
    };
    const iese = () => setCursor(null);
    nod.addEventListener('pointermove', misca);
    nod.addEventListener('pointerleave', iese);
    nod.addEventListener('wheel', iese, { passive: true });
    return () => {
      nod.removeEventListener('pointermove', misca);
      nod.removeEventListener('pointerleave', iese);
      nod.removeEventListener('wheel', iese);
    };
  }, [svg, continut]);
  const citire = cursor && citeste(diagrame, cursor.punct);
  if (!citire || !svg.current?.parentElement) return null;
  return (
    <>
      <line className="linie-cursor" x1={citire.x} x2={citire.x} y1={citire.diagrama.y1} y2={citire.diagrama.y2} />
      {createPortal(<Valori citire={citire} loc={cursor.loc} />, svg.current.parentElement)}
    </>
  );
}

function Valori({ citire, loc }: { citire: Citire; loc: Loc }) {
  const { diagrama, distanta, grupuri } = citire;
  return (
    <div className={clase('valori-cursor', loc.spreStanga && 'spre-stanga')} style={{ left: loc.px, top: loc.py }} role="status" aria-live="off">
      <p>D{diagrama.deschidere + 1} · {distanta.toFixed(2)} m de la fața stângă</p>
      <table>
        <tbody>
          {grupuri.map(({ grup, valori }) => valori.map(({ nume, valoare }, i) => (
            <tr key={grup + nume}>
              {grup && i === 0 && <th scope="rowgroup" rowSpan={valori.length}>{grup}</th>}
              <th scope="row"><Indici text={nume} /></th>
              <td>{valoare === null ? '—' : `${valoare.toFixed(1)} ${diagrama.unitate}`}</td>
            </tr>
          )))}
        </tbody>
      </table>
    </div>
  );
}
