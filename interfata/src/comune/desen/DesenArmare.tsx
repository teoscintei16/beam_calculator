/**
 * Un `Desen` întreg, pentru interiorul unui `<svg>`. La prima afișare se desenează în ordinea execuției (reazeme,
 * beton, bare, etrieri, etichete); după o modificare se redesenează numai elementele schimbate.
 */
import { memo, type KeyboardEvent, type ReactNode, useEffect, useRef } from 'react';
import { clase } from '../clase';
import './desen.css';
import { ElementDesenat } from './ElementDesenat';
import { aceeasiCheie, type CheieDesen, type Desen, type ElementDesen, type Strat } from './tipuri';

const PAS_ORDINE = 0.11; // s între două trepte ale desenării

export interface PropDesen {
  desen: Desen;
  /** Straturile ascunse; lipsa = toate vizibile. */
  ascunse?: ReadonlySet<Strat>;
  aleasa?: CheieDesen | null;
  alege?: (cheie: CheieDesen, dinTastatura: boolean) => void;
  /** Numele citit de cititoarele de ecran pentru un element care se poate alege. */
  descrie?: (cheie: CheieDesen, text: string) => string;
}

export const DesenArmare = memo(function DesenArmare({ desen, ascunse, aleasa = null, alege, descrie }: PropDesen) {
  const prima = useRef(true);
  useEffect(() => {
    prima.current = false;
  }, []);
  return (
    <g className="desen">
      <Hasuri />
      {desen.elemente.filter((e) => e.rol === 'titlu' || !ascunse?.has(e.strat)).map((e) => (
        <Tinta key={semnatura(e)} e={e} activa={!!aleasa && aceeasiCheie(aleasa, e.cheie)} alege={alege} descrie={descrie}>
          <ElementDesenat e={e} intarziere={prima.current ? e.ordine * PAS_ORDINE : 0} />
        </Tinta>
      ))}
    </g>
  );
});

/**
 * Cheia React: aceeași cât timp elementul arată la fel. Rapoartele și curbele o păstrează, ca numărul să continue de unde
 * era, iar curba să curgă spre forma nouă.
 */
function semnatura(e: ElementDesen): string {
  if (e.tip === 'traseu') return `${e.id}|${e.grosime}|${e.linii.length}|${e.linii[0]?.join(';')}|${e.linii.at(-1)?.join(';')}`;
  if (e.tip === 'curba') return `${e.id}|${e.puncte.length}|${e.stare}`;
  if (e.tip === 'text' && !e.numar) return `${e.id}|${e.text}`;
  return e.id;
}

/** Textele se pot alege și din tastatură; barele și etrierii numai cu mouse-ul (au aceeași țintă). */
function Tinta({ e, activa, alege, descrie, children }: Pick<PropDesen, 'alege' | 'descrie'> & { e: ElementDesen; activa: boolean; children: ReactNode }) {
  const { cheie } = e;
  if (!cheie || !alege) return children;
  const cuTastatura = e.tip === 'text' || e.tip === 'sageata';
  const tasta = (x: KeyboardEvent) => {
    if (x.key !== 'Enter' && x.key !== ' ') return;
    x.preventDefault();
    alege(cheie, true);
  };
  return (
    <g className={clase('tinta', activa && 'aleasa', cuTastatura && 'cu-text')} data-cheie={cheie.rol}
      onClick={(x) => { x.stopPropagation(); alege(cheie, false); }}
      {...(cuTastatura ? { role: 'button', tabIndex: 0, 'aria-pressed': activa, 'aria-label': descrie?.(cheie, e.text) ?? e.text, onKeyDown: tasta } : { 'aria-hidden': true })}>
      {children}
    </g>
  );
}

const Hasuri = () => (
  <defs>
    <pattern id="hasura-perete" width="80" height="80" patternUnits="userSpaceOnUse"><path d="M0 80L80 0" /></pattern>
    {(['nu', 'redistribuire'] as const).map((stare) => (
      <pattern key={stare} id={`hasura-${stare}`} width="60" height="60" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><path d="M0 0V60" /></pattern>
    ))}
    <pattern id="hasura-grinda" width="80" height="80" patternUnits="userSpaceOnUse"><path d="M0 80L80 0M0 0L80 80" /></pattern>
  </defs>
);
