import type { ZonaDesen } from '@/api/tipuri';
import { caleCurba, type Punct, varf } from '@/comune/desen';
import { clase } from '@/comune/clase';
import { eReazem, type Fata, numeFata } from '../date';
import { centrul, type Tragere } from './useTragere';

/** Mânerele de pe reazeme: de aici se trage săgeata. Din tastatură, aceeași acțiune e în panoul reazemului. */
export function Manere({ zone, activ }: { zone: readonly ZonaDesen[]; activ: { deschidere: number; sectiune: Fata } | null }) {
  return (
    <g className="manere" aria-hidden>
      {zone.filter((z) => eReazem(z.sectiune)).map((z) => {
        const [x, y] = centrul(z);
        const ales = activ?.deschidere === z.deschidere && activ.sectiune === z.sectiune;
        return (
          <g key={`${z.deschidere}-${z.sectiune}`} data-maner={`${z.deschidere}-${z.sectiune}`} className={clase('maner', ales && 'ales')} transform={`translate(${x} ${y})`}>
            <title>{`Trage spre câmp sau spre alt reazem: ${numeFata(z)}`}</title>
            <circle className="margine" />
            <circle className="miez" />
          </g>
        );
      })}
    </g>
  );
}

/** Zonele spre care se poate trage și săgeata de sub cursor, cu momentul care s-ar muta. */
export function SageataTrasa({ tragere, zone, admisa, eticheta }: {
  tragere: Tragere;
  zone: readonly ZonaDesen[];
  admisa: (z: ZonaDesen) => boolean;
  eticheta: string;
}) {
  const { start, tinta } = tragere;
  const z = tinta && zone.find((x) => x.deschidere === tinta.deschidere && x.sectiune === tinta.sectiune);
  const capat: Punct = z ? centrul(z) : tragere.punct;
  const dx = capat[0] - start[0];
  const control: Punct = [(start[0] + capat[0]) / 2, Math.min(start[1], capat[1]) - Math.min(Math.abs(dx) * 0.28 + 120, 900)];
  const d = caleCurba(start, control, capat);
  return (
    <g className="tragere" aria-hidden>
      {zone.filter(admisa).map((x) => (
        <rect key={`${x.deschidere}-${x.sectiune}`} className={clase('zona-tinta', x === z && 'sub-cursor')} x={x.x} y={x.y} width={x.latime} height={x.inaltime} rx={40} />
      ))}
      <path d={d} className={clase('linie-trasa', z && 'prinsa')} />
      <path d={d} className="curge-trasa" />
      <polygon points={varf(control, capat, 130)} />
      <text x={capat[0]} y={capat[1]} className="eticheta-trasa">{eticheta}</text>
    </g>
  );
}
