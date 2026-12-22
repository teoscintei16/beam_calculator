import { ArrowRight, X } from 'lucide-react';
import type { DetaliiGrinda } from '@/api/tipuri';
import { useOperatie } from '@/api/folosire';
import { apeleaza } from '@/api/punte';
import { numar } from '@/comune/formatare';
import { Buton } from '@/comune/ui';
import { type Fata, numeFata } from '../date';
import { Sectiune } from '../panou/Sectiune';
import type { FataReazem } from '../schita/useTragere';
import { useCiorna } from '../useCiorna';
import { acelasiReazem, type useRedistribuiri } from './useRedistribuiri';

/** Redistribuirile unui reazem, fără mouse: δ spre câmp și săgeata spre alt reazem al grinzii. */
export function DinReazem({ detalii, fata, redistribuiri }: {
  detalii: DetaliiGrinda;
  fata: FataReazem;
  redistribuiri: ReturnType<typeof useRedistribuiri>;
}) {
  return (
    <>
      {redistribuiri.spreCamp && <Delta key={`${fata.deschidere}${fata.sectiune}`} detalii={detalii} fata={fata} />}
      {redistribuiri.spreReazeme && detalii.deschideri.length > 0 && <SpreReazem detalii={detalii} fata={fata} redistribuiri={redistribuiri} />}
    </>
  );
}

const procente = (v: number) => Math.round(v * 100);

export function Delta({ detalii, fata }: { detalii: DetaliiGrinda; fata: FataReazem }) {
  const { deschidere, sectiune } = fata, id = detalii.rezumat.id;
  const x = detalii.deschideri[deschidere].delta[sectiune], limita = procente(x.limita);
  const { valoare, schimba } = useCiorna(procente(x.delta), (v) => apeleaza('redistribuiri.camp', { id, deschidere, fata: sectiune, delta: v / 100 }));
  return (
    <Sectiune titlu="Reazem → câmp" actiune={<output className="num">{valoare} %</output>}>
      <input type="range" min={0} max={Math.max(limita, 1)} step={1} value={valoare} disabled={limita === 0} aria-label={`δ, cât din momentul de la ${numeFata(fata)} trece în câmp`}
        aria-valuetext={`${valoare} %`} onChange={(e) => schimba(Number(e.target.value))} />
      <div className="ui-actions">
        {x.necesar > x.delta && <Buton mic onClick={() => schimba(procente(x.necesar))}>Cât e necesar: {procente(x.necesar)} %</Buton>}
        {valoare > 0 && <Buton fel="discret" mic onClick={() => schimba(0)}>Fără redistribuire</Buton>}
      </div>
      <p className="ui-note">{limita === 0 ? 'Limita din reguli e deja folosită pe acest reazem.' : `Cel mult ${limita} % pe acest reazem.`}</p>
    </Sectiune>
  );
}

function SpreReazem({ detalii, fata, redistribuiri }: { detalii: DetaliiGrinda; fata: FataReazem; redistribuiri: ReturnType<typeof useRedistribuiri> }) {
  const stare = useOperatie('redistribuiri.stare', { id: detalii.rezumat.id }).data;
  const sageata = stare?.reazeme.find((s) => s.cedeaza.deschidere === fata.deschidere && s.cedeaza.sectiune === fata.sectiune);
  const tinte: FataReazem[] = detalii.deschideri.flatMap((_, deschidere) => (['st', 'dr'] as Fata[]).map((sectiune) => ({ deschidere, sectiune })))
    .filter((t) => !(t.deschidere === fata.deschidere && t.sectiune === fata.sectiune) && !acelasiReazem(fata, t));
  return (
    <Sectiune titlu="Reazem → reazem">
      {sageata ? (
        <div className="sageata-aleasa">
          <ArrowRight size={14} aria-hidden />
          <span>
            {numeFata(sageata.preia)}
            <small>{sageata.deficit === null ? 'Acum reazemul nu are deficit, deci nu cedează nimic.' : `ΔM = ${numar(sageata.deficit)} kNm${sageata.ok ? '' : '; reazemul ales nu îl poate prelua'}`}</small>
          </span>
          <Buton fel="discret" mic pictograma={<X size={13} />} aria-label="Șterge săgeata" onClick={() => void redistribuiri.spreAltReazem(fata, null)} />
        </div>
      ) : (
        <select className="ui-select" value="" aria-label="Reazemul care preia deficitul"
          onChange={(e) => { const t = tinte[Number(e.target.value)]; if (t) void redistribuiri.spreAltReazem(fata, t); }}>
          <option value="" disabled>Alege reazemul care preia</option>
          {tinte.map((t, i) => <option key={i} value={i}>{numeFata(t)}</option>)}
        </select>
      )}
      <p className="ui-note">Sau trage săgeata direct pe schiță, din punctul de pe reazem.</p>
    </Sectiune>
  );
}
