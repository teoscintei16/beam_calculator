/** Un element al desenului, ca SVG. Culoarea vine din clase (desen.css), animația de apariție din miscare.ts. */
import { type CSSProperties, memo } from 'react';
import { motion, steps } from 'motion/react';
import { clase } from '../clase';
import { linie, tranzitie } from '../miscare';
import { CurbaDesenata } from './CurbaDesenata';
import { NumarDesenat } from './NumarDesenat';
import { TextCuIndici } from './TextCuIndici';
import { cale, caleCurba, type ElementDesen, mijlocCurba, type SageataDesen, varf } from './tipuri';

const ANCORE = { stanga: 'start', centru: 'middle', dreapta: 'end' } as const;
const CENTRARE = 0.36; // din mărimea textului: coboară linia de bază, ca textul să fie centrat pe y

type Proprietati = { e: ElementDesen; intarziere: number };

export const ElementDesenat = memo(function ElementDesenat({ e, intarziere }: Proprietati) {
  const clasa = clase('d', `d-${e.strat}`, `d-${e.rol}`, e.stare !== 'neutru' && `d-${e.stare}`);
  const apare = { initial: { opacity: 0 }, animate: { opacity: 1 }, transition: tranzitie(0.3, intarziere) };
  switch (e.tip) {
    case 'poligon': {
      const [[x, y], , [x2, y2]] = e.puncte;
      return <motion.rect {...apare} className={clase(clasa, e.plin && 'plin')} x={x} y={y} width={x2 - x} height={y2 - y} rx={e.raza} strokeWidth={e.grosime} />;
    }
    case 'traseu':
      if (e.rol === 'etrier') return <Etrieri clasa={clasa} linii={e.linii} grosime={e.grosime} intarziere={intarziere} />;
      return <motion.path className={clasa} d={cale(e.linii)} strokeWidth={e.grosime} variants={linie} initial="intra" animate="aici" custom={intarziere} />;
    case 'linie':
      return <motion.line {...apare} className={clasa} x1={e.x1} y1={e.y1} x2={e.x2} y2={e.y2} strokeWidth={e.grosime} />;
    case 'cerc':
      return <motion.circle className={clasa} cx={e.x} cy={e.y} initial={{ r: 0 }} animate={{ r: e.raza }} transition={tranzitie(0.35, intarziere)} />;
    case 'text':
      return (
        <motion.text {...apare} className={clasa} x={e.x} y={e.y + CENTRARE * e.marime} fontSize={e.marime} fontWeight={e.aldin ? 600 : 400} textAnchor={ANCORE[e.ancora]}>
          {e.numar ? <NumarDesenat numar={e.numar} marime={e.marime} /> : <TextCuIndici text={e.text} marime={e.marime} />}
        </motion.text>
      );
    case 'cota':
      return (
        <motion.g {...apare} className={clasa}>
          <path strokeWidth={6} d={`M${e.x1} ${e.y}H${e.x2}${[e.x1, e.x2].map((x) => `M${x} ${e.y - 60}V${e.y + 60}M${x - 30} ${e.y + 30}L${x + 30} ${e.y - 30}`).join('')}`} />
          <text x={(e.x1 + e.x2) / 2} y={e.y - (1.2 - CENTRARE) * e.marime} fontSize={e.marime} textAnchor="middle">{e.text}</text>
        </motion.g>
      );
    case 'curba':
      return <CurbaDesenata e={e} clasa={clasa} intarziere={intarziere} />;
    case 'sageata':
      return <Sageata e={e} clasa={clasa} intarziere={intarziere} />;
  }
});

/** Toți etrierii unei zone sunt un singur `path`; cascada e o fereastră care se deschide în trepte peste el. */
function Etrieri({ clasa, linii, grosime, intarziere }: { clasa: string; linii: readonly (readonly (readonly number[])[])[]; grosime: number; intarziere: number }) {
  const trepte = Math.max(linii.length, 1);
  return (
    <motion.path className={clasa} d={cale(linii)} strokeWidth={grosime}
      initial={{ clipPath: 'inset(0% 100% 0% 0%)' }} animate={{ clipPath: 'inset(0% 0% 0% 0%)' }}
      transition={{ ...tranzitie(Math.min(0.25 + trepte * 0.018, 0.9), intarziere), ease: steps(trepte) }} />
  );
}

/** Punctele care se mișcă pe săgeată: perioada liniuțelor e și pasul animației din desen.css. */
export const curgere = (grosime: number) => ({
  strokeDasharray: `${grosime * 0.1} ${grosime * 9}`,
  style: { '--pas-curgere': grosime * 9.1 } as CSSProperties,
});

function Sageata({ e, clasa, intarziere }: { e: SageataDesen; clasa: string; intarziere: number }) {
  const a = [e.x1, e.y1] as const, c = [e.cx, e.cy] as const, b = [e.x2, e.y2] as const;
  const [x, y] = mijlocCurba(a, c, b);
  const d = caleCurba(a, c, b);
  return (
    <g className={clasa}>
      <motion.path d={d} strokeWidth={e.grosime} variants={linie} initial="intra" animate="aici" custom={intarziere} />
      <path className="curge" d={d} strokeWidth={e.grosime * 1.9} {...curgere(e.grosime)} />
      <motion.g initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={tranzitie(0.25, intarziere + 0.45)}>
        <polygon points={varf(c, b, 6 * e.grosime)} />
        <text className="cu-fundal" x={x} y={y + CENTRARE * e.marime} fontSize={e.marime} strokeWidth={e.marime * 0.35} fontWeight={600} textAnchor="middle">{e.text}</text>
      </motion.g>
    </g>
  );
}
