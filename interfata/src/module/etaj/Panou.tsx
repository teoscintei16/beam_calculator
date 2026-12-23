import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import type { RezumatGrinda } from '@/api/tipuri';
import { ArrowRight, Link2, Search, Trash2, Unlink } from 'lucide-react';
import { cate, faraDiacritice, numar, raport, VERIFICARI } from '@/comune/formatare';
import { element, tranzitie } from '@/comune/miscare';
import { Buton, Insigna } from '@/comune/ui';
import { sterge } from './actiuni';
import { dupaUrgenta, type GrindaPlan } from './date';

/** Lista grinzilor etajului, cu cele care cer atenție primele. Detaliile celei alese se deschid sub rândul ei. */
export function Lista({ grinzi, aleasa, alege, arata, deschide, detalii }: {
  grinzi: GrindaPlan[]; aleasa: string | null; alege: (c: string | null) => void; arata: (c: string | null) => void;
  deschide: (g: GrindaPlan) => void; detalii: (g: GrindaPlan) => ReactNode;
}) {
  const [text, setText] = useState('');
  const lista = useRef<HTMLUListElement>(null);
  // grinda aleasă pe plan se aduce în vedere; la clic în listă rândul e deja vizibil și nu se mișcă
  useEffect(() => {
    if (aleasa) lista.current?.querySelector('[aria-expanded="true"]')?.scrollIntoView?.({ block: 'nearest' });
  }, [aleasa]);
  const vizibile = useMemo(() => {
    const t = faraDiacritice(text);
    return grinzi.filter((g) => faraDiacritice(`${g.nume} ${g.lant.titlu}`).includes(t)).sort(dupaUrgenta);
  }, [grinzi, text]);
  return (
    <>
      <label className="ui-search">
        <Search size={13} aria-hidden />
        <input className="ui-input" value={text} placeholder="Caută pe etaj" aria-label="Caută o grindă pe etaj" onChange={(e) => setText(e.target.value)} />
      </label>
      <ul className="lista-grinzi" ref={lista}>
        {vizibile.map((g, i) => (
          <motion.li key={g.cheie} variants={element} initial="intra" animate="aici" custom={i}>
            <button type="button" className="rand" aria-expanded={g.cheie === aleasa} onClick={(e) => alege(g.cheie === aleasa && e.detail < 2 ? null : g.cheie)} onDoubleClick={() => deschide(g)}
              onPointerEnter={() => arata(g.cheie)} onPointerLeave={() => arata(null)}>
              <span><strong>{g.nume}</strong><small>{numar(g.lant.lungime, 2)} m · {cate(g.lant.deschideri, 'deschidere', 'deschideri')}</small></span>
              {g.grinda ? <><span className="num">{raport(g.grinda.raport)}</span><Insigna stare={g.grinda.stare} faraText /></> : <small>neimportată</small>}
            </button>
            <AnimatePresence initial={false}>
              {g.cheie === aleasa && (
                <motion.div className="sub-rand" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={tranzitie(0.24)}>
                  {detalii(g)}
                </motion.div>
              )}
            </AnimatePresence>
          </motion.li>
        ))}
        {!vizibile.length && <li className="ui-note">Nicio grindă pentru „{text}”.</li>}
      </ul>
    </>
  );
}

const felul = (v: RezumatGrinda['verificare']) => (v ? `, la ${VERIFICARI[v]}` : '');

export function Detalii({ g, deschide, importa, dezleaga }: {
  g: GrindaPlan; deschide: () => void; importa: () => void; dezleaga: () => void;
}) {
  const x = g.grinda;
  return (
    <section className="detalii" aria-label={`Detalii ${g.nume}`}>
      <div className="ui-values">
        {g.nume !== g.lant.titlu && <div><span>În ETABS</span><strong>{g.lant.titlu}</strong></div>}
        {x && <div><span>Secțiune</span><strong>{x.sectiune} mm</strong></div>}
        {x && <div><span>Raport minim{felul(x.verificare)}</span><strong>{raport(x.raport)}</strong></div>}
        {(x?.deschideri ?? []).length > 1 && x!.deschideri.map((d, i) => (
          <div key={i}><span>D{i + 1} · {d.eticheta}{felul(d.verificare)}</span><strong>{raport(d.raport)}</strong></div>
        ))}
      </div>
      {g.lant.avertizari.map((a) => <p key={a} className="ui-note">{a}</p>)}
      <div className="ui-actions">
        {x ? <Buton fel="principal" pictograma={<ArrowRight size={14} />} onClick={deschide}>Deschide grinda</Buton>
          : <Buton fel="principal" onClick={importa}>Importă din ETABS</Buton>}
        {g.lant.din_regula && <Buton pictograma={<Unlink size={13} />} onClick={dezleaga}>Dezleagă barele</Buton>}
        {x && (
          <Buton mic fel="discret" pictograma={<Trash2 size={13} />} onClick={() => void sterge(x.id, x.titlu)}>
            Șterge din proiect
          </Buton>
        )}
      </div>
      {g.lant.din_regula && <p className="ui-note"><Link2 size={11} aria-hidden /> Legată de tine, pe toate etajele cu aceleași bare.</p>}
    </section>
  );
}
