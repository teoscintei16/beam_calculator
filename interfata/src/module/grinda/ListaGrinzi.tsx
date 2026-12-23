import { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { ChevronDown, Pencil, Search, X } from 'lucide-react';
import type { RezumatGrinda } from '@/api/tipuri';
import { useOperatie } from '@/api/folosire';
import { cate, raport } from '@/comune/formatare';
import { tranzitie } from '@/comune/miscare';
import { mergiLa } from '@/comune/navigare';
import { Buton, Insigna } from '@/comune/ui';
import { inchide as scoate, tineMinte, useDeschise } from './deschise';
import { cauta, type Filtru, FILTRE, inOrdine, numara } from './ordine';

/** Numele grinzii; apăsat, deschide lista tuturor grinzilor din proiect. */
export function ListaGrinzi({ curenta, deschisa, setDeschisa, redenumeste }: {
  curenta: RezumatGrinda; deschisa: boolean; setDeschisa: (d: boolean) => void; redenumeste: () => void;
}) {
  const nod = useRef<HTMLDivElement>(null), buton = useRef<HTMLButtonElement>(null);
  useEffect(() => tineMinte(curenta.id), [curenta.id]);
  useEffect(() => {
    if (!deschisa) return;
    const afara = (e: Event) => !nod.current?.contains(e.target as Node) && setDeschisa(false);
    document.addEventListener('pointerdown', afara);
    return () => document.removeEventListener('pointerdown', afara);
  }, [deschisa, setDeschisa]);
  const inchide = () => {
    setDeschisa(false);
    buton.current?.focus();
  };
  return (
    <div className="lista-grinzilor" ref={nod} onKeyDown={(e) => deschisa && e.key === 'Escape' && (e.stopPropagation(), inchide())}>
      <h1>
        <button ref={buton} type="button" aria-haspopup="dialog" aria-expanded={deschisa} title="Toate grinzile (Ctrl+L)" onClick={() => setDeschisa(!deschisa)}>
          <span>{curenta.titlu}</span>
          <ChevronDown size={15} aria-hidden />
        </button>
      </h1>
      <Buton fel="discret" mic pictograma={<Pencil size={12} />} aria-label="Redenumește grinda" title="Redenumește (F2)" onClick={redenumeste} />
      <AnimatePresence>
        {deschisa && (
          <motion.div className="lista-fereastra" role="dialog" aria-label="Grinzile proiectului" initial={{ opacity: 0, y: -8, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -4, transition: tranzitie(0.1) }} transition={tranzitie(0.2)}>
            <Continut curenta={curenta} inchide={inchide} />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function Continut({ curenta, inchide }: { curenta: RezumatGrinda; inchide: () => void }) {
  const proiect = useOperatie('proiect.stare', {}).data;
  const [text, setText] = useState(''), [filtru, setFiltru] = useState<Filtru>('toate');
  const toate = useMemo(() => (proiect ? inOrdine(proiect) : []), [proiect]);
  const gasite = useMemo(() => cauta(toate, text, filtru), [toate, text, filtru]);
  // rândul ales cu săgețile; fără alegere, grinda deschisă sau primul rezultat
  const [marcat, setMarcat] = useState(curenta.id);
  const activ = Math.max(0, gasite.findIndex((g) => g.id === marcat));
  const lista = useRef<HTMLUListElement>(null), prima = useRef(true);
  useEffect(() => {
    lista.current?.querySelector('[aria-selected="true"]')?.scrollIntoView?.({ block: prima.current ? 'center' : 'nearest' });
    prima.current = false;
  }, [activ, gasite]);
  const deschide = (g: RezumatGrinda | undefined) => {
    if (!g) return;
    inchide();
    if (g.id !== curenta.id) mergiLa('grinda', { id: g.id });
  };
  const tasta = (e: React.KeyboardEvent) => {
    const pas = { ArrowDown: 1, ArrowUp: -1, PageDown: 10, PageUp: -10 }[e.key];
    if (pas) setMarcat(gasite[Math.min(Math.max(activ + pas, 0), gasite.length - 1)]?.id ?? '');
    else if (e.key === 'Enter') deschide(gasite[activ]);
    else return;
    e.preventDefault();
  };
  return (
    <>
      <label className="ui-search">
        <Search size={13} aria-hidden />
        <input autoFocus className="ui-input" value={text} placeholder="Nume, etichetă, etaj sau secțiune" aria-label="Caută o grindă" role="combobox" aria-expanded
          aria-controls="lista-grinzilor" aria-activedescendant={gasite[activ] && `lg-${gasite[activ].id}`} onChange={(e) => setText(e.target.value)} onKeyDown={tasta} />
      </label>
      <div className="filtre" role="group" aria-label="După stare">
        {FILTRE.map(([cheie, nume]) => {
          const n = numara(toate, cheie);
          return (n > 0 || cheie === 'toate') && (
            <button key={cheie} type="button" aria-pressed={filtru === cheie} onClick={() => setFiltru(cheie)}>{nume} <span className="num">{n}</span></button>
          );
        })}
      </div>
      <Deschise toate={toate} curenta={curenta.id} deschide={deschide} />
      <ul id="lista-grinzilor" role="listbox" aria-label="Grinzi" ref={lista}>
        {gasite.map((g, i) => [
          gasite[i - 1]?.etaj !== g.etaj && (
            <li key={`etaj-${g.etaj}`} role="presentation" className="etaj">
              <strong>{g.etaj || 'Fără etaj'}</strong>
              <span>{cate(gasite.filter((x) => x.etaj === g.etaj).length, 'grindă', 'grinzi')}</span>
            </li>
          ),
          <li key={g.id} id={`lg-${g.id}`} role="option" aria-selected={i === activ} aria-current={g.id === curenta.id || undefined} onClick={() => deschide(g)}>
            <Insigna stare={g.stare} faraText />
            <span><strong>{g.titlu}</strong><small>{[g.etichete, g.sectiune, g.deschideri.length > 1 && `${g.deschideri.length} deschideri`].filter(Boolean).join(' · ')}</small></span>
            <span className="num" title="Raportul minim capacitate / efort">{raport(g.raport)}</span>
          </li>,
        ])}
        {!gasite.length && <li role="presentation" className="nimic">Nicio grindă{text && ` pentru „${text}”`}.</li>}
      </ul>
    </>
  );
}

function Deschise({ toate, curenta, deschide }: { toate: RezumatGrinda[]; curenta: string; deschide: (g: RezumatGrinda) => void }) {
  const grinzi = useDeschise().flatMap((id) => toate.find((g) => g.id === id) ?? []);
  if (grinzi.length < 2) return null; // numai cea de pe ecran
  return (
    <section className="deschise" aria-label="Deschise">
      <h2>Deschise</h2>
      {grinzi.map((g) => (
        <span key={g.id} className="deschisa" aria-current={g.id === curenta || undefined}>
          <button type="button" onClick={() => deschide(g)}><Insigna stare={g.stare} faraText /><b>{g.titlu}</b><small>{g.etaj}</small></button>
          {g.id !== curenta && <button type="button" aria-label={`Scoate ${g.titlu} ${g.etaj} din cele deschise`} onClick={() => scoate(g.id)}><X size={12} aria-hidden /></button>}
        </span>
      ))}
    </section>
  );
}
