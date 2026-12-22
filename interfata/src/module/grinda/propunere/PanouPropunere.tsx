import { motion } from 'motion/react';
import { ArrowRight, Check, RefreshCw, TriangleAlert } from 'lucide-react';
import type { DetaliiGrinda, RezultatPropunere, VariantaPropunere, ZonaPropusa } from '@/api/tipuri';
import { useOperatie } from '@/api/folosire';
import { clase } from '@/comune/clase';
import { cate, numar, raport } from '@/comune/formatare';
import { element } from '@/comune/miscare';
import { Buton, Cifra, Incarcare, Insigna, Segmente } from '@/comune/ui';
import { rezultatul } from '../date';
import { Sectiune } from '../panou/Sectiune';
import type { Propunere } from './usePropunere';

const COMPARA = [['acum', 'Acum'], ['propus', 'Propus']] as const;

/** Variantele găsite, cu diferențele față de armătura de acum. Desenul fiecăreia se vede pe schiță. */
export function PanouPropunere({ p, detalii, inchide }: { p: Propunere; detalii: DetaliiGrinda; inchide: () => void }) {
  if (p.ruleaza)
    return (
      <Sectiune titlu="Propunere">
        <p role="status">{p.stare?.text || 'Se caută armătura'}</p>
        <Incarcare randuri={6} />
        <Buton onClick={p.opreste}>Oprește</Buton>
      </Sectiune>
    );
  const { rezultat: r, curenta: v } = p;
  if (!r)
    return (
      <Sectiune titlu="Propunere">
        <p className="ui-note">Nu există o propunere pentru armătura de acum.</p>
        <Buton fel="principal" onClick={() => void p.cauta()}>Caută armătura</Buton>
      </Sectiune>
    );
  if (!v) return <FaraSolutie r={r} p={p} />;
  const ramase = r.variante.filter((x, i) => !x.ok && i !== p.varianta);
  const carte = (x: VariantaPropunere, i: number) => <Varianta key={x.index} v={x} i={i} aleasa={i === p.varianta} alege={() => p.setVarianta(i)} />;
  return (
    <>
      <div className="variante" role="radiogroup" aria-label="Variante de armare">
        {r.variante.map((x, i) => (x.ok || i === p.varianta) && carte(x, i))}
        {ramase.length > 0 && (
          <details className="ui-details">
            <summary>Variante care nu trec ({ramase.length})</summary>
            <div className="variante-ramase">{r.variante.map((x, i) => ramase.includes(x) && carte(x, i))}</div>
          </details>
        )}
      </div>
      <Sectiune titlu="Înainte și după" actiune={<Segmente eticheta="Ce se vede pe schiță" valoare={p.arata} variante={COMPARA} schimba={p.setArata} />}>
        <ul className="diferente">
          {v.zone.map((z) => <Diferenta key={z.eticheta} z={z} inainte={raportActual(z, detalii)} />)}
          {v.etrieri.map((e) => (
            <li key={`e${e.deschidere}`} className={clase(!e.schimbati && 'la-fel')}>
              <span>Etrieri {e.eticheta}</span>
              <Schimbare acum={e.acum} propus={e.propus} schimbat={e.schimbati} />
              {e.inclinate && <small>{e.inclinate}</small>}
              {!e.ok && <small>{e.motiv}</small>}
            </li>
          ))}
        </ul>
      </Sectiune>
      <Verificari v={v} r={r} />
      <div className="panou-subsol">
        <Buton fel="principal" pictograma={<Check size={14} />} disabled={!v.ok || p.seAplica} onClick={() => void p.aplica()}>Aplică</Buton>
        <Buton onClick={() => { p.renunta(); inchide(); }}>Renunță</Buton>
        {!v.ok && <small>Varianta nu trece toate verificările.</small>}
      </div>
    </>
  );
}

function Varianta({ v, i, aleasa, alege }: { v: VariantaPropunere; i: number; aleasa: boolean; alege: () => void }) {
  return (
    <motion.button type="button" role="radio" aria-checked={aleasa} className="varianta" onClick={alege} variants={element} initial="intra" animate="aici" custom={i}>
      <span><strong>{i === 0 ? 'Recomandată' : `Varianta ${i + 1}`}</strong><Insigna stare={v.ok ? v.rezumat.stare : 'nu'} faraText /></span>
      <small>Profil {v.profil}</small>
      <small className="num">{cate(v.metrici.bare, 'bară', 'bare')} · Ø max {v.metrici.diametru_maxim} · {numar(v.metrici.arie / 100, 1)} cm²</small>
    </motion.button>
  );
}

const Schimbare = ({ acum, propus, schimbat }: { acum: string; propus: string; schimbat: boolean }) =>
  schimbat ? <span className="schimbare"><s>{acum}</s><ArrowRight size={12} aria-label="devine" /><b>{propus}</b></span> : <span className="schimbare">{propus}</span>;

function Diferenta({ z, inainte }: { z: ZonaPropusa; inainte: number | null }) {
  return (
    <li className={clase(!z.schimbata && 'la-fel')}>
      <span>{z.eticheta}</span>
      <Schimbare acum={z.acum} propus={z.propus} schimbat={z.schimbata} />
      <small className="num">
        MRd / MEd {inainte !== null && z.schimbata && <>{raport(inainte)} → </>}<Cifra valoare={z.raport} format={raport} />
        {' · '}A<sub>s</sub> {z.schimbata && <>{numar(z.As_acum, 0)} → </>}<Cifra valoare={z.As} format={(x) => numar(x, 0)} /> mm²
      </small>
    </li>
  );
}

/** Cel mai mic raport de acum pe fețele zonei. */
function raportActual(z: ZonaPropusa, detalii: DetaliiGrinda): number | null {
  const v = z.fete.flatMap((f) => rezultatul(detalii.deschideri[f.deschidere], f.sectiune)?.raport ?? []);
  return v.length ? Math.min(...v) : null;
}

function Verificari({ v, r }: { v: VariantaPropunere; r: RezultatPropunere }) {
  const probleme = v.verificari.filter((x) => !x.ok), note = [...r.mesaje, ...v.verificari.flatMap((x) => x.avertizari.map((a) => `${x.eticheta}: ${a}`))];
  if (!probleme.length && !note.length) return null;
  return (
    <Sectiune titlu={probleme.length ? 'Verificări care nu trec' : 'De știut'}>
      <ul className="note">
        {probleme.map((x) => <li key={x.eticheta}><TriangleAlert size={12} aria-hidden /> {x.eticheta}: {x.probleme.join('; ')}</li>)}
        {note.map((t) => <li key={t}>{t}</li>)}
      </ul>
    </Sectiune>
  );
}

function FaraSolutie({ r, p }: { r: RezultatPropunere; p: Propunere }) {
  const module = useOperatie('aplicatie.stare', {}).data?.module;
  return (
    <Sectiune titlu={r.stare === 'date' ? 'Date incomplete' : 'Armătura maximă nu ajunge'}>
      <ul className="note">{r.mesaje.map((t) => <li key={t}>{t}</li>)}</ul>
      <div className="ui-actions">
        {r.stare === 'insuficient' && module?.redistribuire_camp !== false && <Buton fel="principal" onClick={() => void p.cauta(true)}>Caută cu redistribuire în câmp</Buton>}
        <Buton pictograma={<RefreshCw size={13} />} onClick={() => void p.cauta()}>Caută din nou</Buton>
      </div>
      {r.diagnostic.length > 0 && <details className="ui-details"><summary>Profilele încercate</summary><ul className="note">{r.diagnostic.map((t) => <li key={t}>{t}</li>)}</ul></details>}
    </Sectiune>
  );
}
