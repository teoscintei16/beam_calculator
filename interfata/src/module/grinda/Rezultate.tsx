import type { DetaliiGrinda } from '@/api/tipuri';
import { clase } from '@/comune/clase';
import { raport } from '@/comune/formatare';
import { Cifra, Insigna } from '@/comune/ui';
import type { CheieDesen } from '@/comune/desen';
import { aceeasiCheie } from '@/comune/desen';
import { numeFata, rezultatul, SECTIUNI, taierea, treceSectiunea } from './date';

const SCURT = { st: 'st', jos: 'câmp', dr: 'dr' };

/** Rezultatele pe deschideri, pe un rând. Fiecare valoare deschide secțiunea ei. */
export function Rezultate({ detalii, aleasa, alege }: { detalii: DetaliiGrinda; aleasa: CheieDesen | null; alege: (c: CheieDesen) => void }) {
  return (
    <section className="rezultate" aria-label="Rezultate pe deschideri">
      {detalii.deschideri.map((d, i) => (
        <article key={d.index}>
          <header><strong>D{d.index}</strong><Insigna stare={d.stare} faraText /></header>
          {!d.rezultat && <p title={d.erori.join('\n')}>{d.erori[0] ?? 'Necalculată'}</p>}
          {d.rezultat && SECTIUNI.map((k) => {
            const r = rezultatul(d, k), cheie: CheieDesen = { rol: 'armare', deschidere: i, sectiune: k };
            return (
              <Valoare key={k} nume={SCURT[k]} trece={!r || treceSectiunea(r)} redistribuita={!!r?.redistribuire?.ok} activa={aceeasiCheie(aleasa, cheie)}
                descriere={`MRd / MEd, ${numeFata({ deschidere: i, sectiune: k })}`} valoare={r?.redistribuire?.ok ? r.redistribuire.raport_final : (r?.raport ?? null)} alege={() => alege(cheie)} />
            );
          })}
          {d.rezultat && <Taiere r={d.rezultat} i={i} aleasa={aleasa} alege={alege} />}
        </article>
      ))}
    </section>
  );
}

function Taiere({ r, i, aleasa, alege }: { r: NonNullable<DetaliiGrinda['deschideri'][number]['rezultat']>; i: number; aleasa: CheieDesen | null; alege: (c: CheieDesen) => void }) {
  const { trece, valoare, decidInclinate } = taierea(r);
  return (
    <Valoare nume={decidInclinate ? 'înclinate' : 'V'} trece={trece} valoare={valoare} activa={aleasa?.rol === 'etrieri' && aleasa.deschidere === i}
      descriere={`${decidInclinate ? 'Bare înclinate, puse / necesare' : 'VRd,s / V'}, deschiderea ${i + 1}`}
      alege={() => alege({ rol: 'etrieri', deschidere: i, sectiune: null })} />
  );
}

function Valoare({ nume, valoare, trece, activa, redistribuita, descriere, alege }: {
  nume: string; valoare: number | null; trece: boolean; activa: boolean; redistribuita?: boolean; descriere: string; alege: () => void;
}) {
  return (
    <button type="button" className={clase('valoare-rezultat', !trece && 'nu')} aria-pressed={activa} onClick={alege}
      aria-label={`${descriere}: ${raport(valoare)}, ${trece ? 'trece' : 'nu trece'}${redistribuita ? ', cu redistribuire' : ''}`}>
      <small>{nume}</small>
      <span aria-hidden>{!trece && '✕ '}{redistribuita && '⇄ '}<Cifra valoare={valoare} format={raport} /></span>
    </button>
  );
}
