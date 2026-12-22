import type { RezultatSectiune } from '@/api/tipuri';
import { clase } from '@/comune/clase';
import { numar, raport } from '@/comune/formatare';
import { Cifra, Insigna } from '@/comune/ui';
import { treceSectiunea } from '../date';

const MAXIM = 1.6; // capătul scalei; peste el bara rămâne plină

/** MRd / MEd mare, animat, cu momentele și ariile din care vine. */
export function RaportSectiune({ r }: { r: RezultatSectiune | null }) {
  if (!r) return <p className="ui-note">Secțiunea nu este calculată.</p>;
  const x = r.raport, trece = treceSectiunea(r), red = r.redistribuire;
  return (
    <div className="raport-sectiune">
      <div className="raport-mare" aria-live="polite">
        <span>M<sub>Rd</sub> / M<sub>Ed</sub></span>
        <strong><Cifra valoare={x} format={raport} /></strong>
        <Insigna stare={trece ? 'ok' : 'nu'} text={trece ? 'Trece' : 'Nu trece'} />
      </div>
      <div className={clase('scala', !trece && 'nu')} aria-hidden>
        <b style={{ transform: `scaleX(${Math.min((x ?? MAXIM) / MAXIM, 1)})` }} />
        <i style={{ left: `${100 / MAXIM}%` }} />
      </div>
      <dl className="valori">
        <Valoare nume="M_Ed" unitate="kNm"><Cifra valoare={r.M_Ed} format={numar} /></Valoare>
        <Valoare nume="M_Rd" unitate="kNm"><Cifra valoare={r.M_Rd} format={numar} /></Valoare>
        <Valoare nume="A_s" unitate="mm²"><Cifra valoare={r.As} format={intreg} /></Valoare>
        <Valoare nume="A_s,nec" unitate="mm²"><Cifra valoare={r.As_nec} format={intreg} /></Valoare>
        <Valoare nume="d" unitate="mm"><Cifra valoare={r.d} format={intreg} /></Valoare>
        <Valoare nume="ρ" unitate={`% (min. ${(r.rho_min * 100).toFixed(2)})`}><Cifra valoare={r.rho * 100} format={procent} /></Valoare>
      </dl>
      {r.rho < r.rho_min && <p className="ui-note">Sub procentul minim de armare.</p>}
      {red && (
        <p className="nota-redistribuire">
          {red.rol === 'cedeaza' ? `Cedează ${numar(red.deficit)} kNm către ${red.cu}` : `Preia ${numar(red.deficit)} kNm de la ${red.cu}`}
          {red.ok ? red.raport_final !== null && `; rămâne ${raport(red.raport_final)}.` : ', dar redistribuirea nu ajunge.'}
        </p>
      )}
    </div>
  );
}
const intreg = (v: number | null) => numar(v, 0);
const procent = (v: number | null) => numar(v, 2);

function Valoare({ nume, unitate, children }: { nume: string; unitate: string; children: React.ReactNode }) {
  const [baza, indice] = nume.split('_');
  return (
    <div>
      <dt>{baza}{indice && <sub>{indice}</sub>}</dt>
      <dd>{children} <small>{unitate}</small></dd>
    </div>
  );
}
