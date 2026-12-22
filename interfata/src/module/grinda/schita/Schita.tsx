import { type KeyboardEvent, type MouseEvent, type ReactNode, useCallback, useEffect } from 'react';
import type { Desen, DetaliiGrinda, FataGrinda } from '@/api/tipuri';
import { useOperatie } from '@/api/folosire';
import { clase } from '@/comune/clase';
import { CursorDiagrame, DesenArmare, Indici, straturiAscunse } from '@/comune/desen';
import { useVedere } from '@/comune/vedere';
import { useCereri } from '../cereri';
import { descrieCheia, eReazem } from '../date';
import { useRedistribuiri } from '../redistribuiri/useRedistribuiri';
import type { Ecran } from '../useStareEcran';
import { Manere, SageataTrasa } from './Sageti';
import { Unelte } from './Unelte';
import { useCadru } from './useCadru';
import { MARGINE } from './useLocEcran';
import { useTragere, zonaLa } from './useTragere';

const NOTA_BARE = 'Lungimile barelor sunt schematice; ancorarea și înnădirile nu sunt calculate.';

interface Proprietati {
  desen: Desen;
  detalii: DetaliiGrinda;
  ecran: Ecran;
  /** Se arată o variantă propusă: nu se editează, iar secțiunile schimbate sunt marcate. */
  schimbate: readonly FataGrinda[] | null;
  lucreaza: boolean;
  /** Ce se vede (o variantă propusă), scris sub schiță în locul notei. */
  children?: ReactNode;
}

/** Schița mare: zoom, deplasare, alegerea elementelor și săgețile trase între reazeme. */
export function Schita({ desen, detalii, ecran, schimbate, lucreaza, children }: Proprietati) {
  const id = detalii.rezumat.id;
  const vederea = `${id}/${desen.vedere}/${desen.titlu}`;
  const vedere = useVedere(useCadru(desen, vederea), { margine: MARGINE });
  const setari = useOperatie('aplicatie.stare', {}).data?.setari;
  const redistribuiri = useRedistribuiri(detalii, ecran);
  const tragere = useTragere(vedere.continut, desen.zone, redistribuiri.admisa, redistribuiri.trage);
  useCereri({ incadreaza: () => vedere.incadreaza() });
  const { incadreaza } = vedere;
  useEffect(() => incadreaza(undefined, false), [vederea, incadreaza]);

  const { alege, arata, aleasa } = ecran;
  const { aTras } = vedere;
  const alegeCheia = useCallback((c: Parameters<typeof alege>[0], cuFocus: boolean) => {
    if (cuFocus || !aTras()) alege(c, cuFocus);
  }, [alege, aTras]);
  const tasta = (e: KeyboardEvent) => {
    const f = { '+': () => vedere.mareste(1.35), '=': () => vedere.mareste(1.35), '-': () => vedere.mareste(1 / 1.35), '0': () => incadreaza(), Escape: () => alege(null) }[e.key];
    if (!f || e.ctrlKey) return;
    e.preventDefault();
    f();
  };
  const editabila = schimbate === null, eforturi = desen.vedere === 'eforturi';
  const zonaDe = (e: MouseEvent) => {
    const m = vedere.continut.current?.getScreenCTM?.();
    if (!m) return null;
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(m.inverse());
    return zonaLa([p.x, p.y], desen.zone, 0);
  };
  const reazemAles = aleasa && eReazem(aleasa.sectiune) ? { deschidere: aleasa.deschidere, sectiune: aleasa.sectiune } : null;
  return (
    <div className={clase('schita', lucreaza && 'lucreaza', tragere && 'trage')} onKeyDown={tasta}>
      <svg ref={vedere.svg} role="group" aria-label={`${eforturi ? 'Diagramele de eforturi' : 'Schița armării'}: ${desen.titlu}`}
        onClick={(e) => {
          if (aTras()) return;
          const z = editabila ? zonaDe(e) : null;
          alege(z ? { rol: 'armare', deschidere: z.deschidere, sectiune: z.sectiune } : null);
        }}
        onDoubleClick={(e) => {
          const z = zonaDe(e);
          if (z && ecran.deschidere === null) arata(z.deschidere);
        }}>
        <g ref={vedere.continut}>
          <DesenArmare key={vederea} desen={desen} ascunse={straturiAscunse(setari)} aleasa={aleasa} alege={editabila ? alegeCheia : undefined} descrie={descrieCheia} />
          <g className="zone" aria-hidden>
            {desen.zone.map((z) => (
              <rect key={`${z.deschidere}-${z.sectiune}`} x={z.x} y={z.y} width={z.latime} height={z.inaltime} rx={40}
                className={clase('zona', schimbate?.some((f) => f.deschidere === z.deschidere && f.sectiune === z.sectiune) && 'schimbata',
                  aleasa?.deschidere === z.deschidere && aleasa.sectiune === z.sectiune && 'aleasa')} />
            ))}
          </g>
          {editabila && !eforturi && redistribuiri.active && <Manere zone={desen.zone} activ={reazemAles} />}
          {eforturi && <CursorDiagrame svg={vedere.svg} continut={vedere.continut} diagrame={desen.diagrame} />}
          {tragere && <SageataTrasa tragere={tragere} zone={desen.zone} admisa={(z) => redistribuiri.admisa(tragere.dela, z)} eticheta={redistribuiri.eticheta(tragere.dela, tragere.tinta)} />}
        </g>
      </svg>
      <div className="schita-subsol">
        {children || <p className="nota-schita" title={desen.nota || undefined}><Indici text={desen.nota || NOTA_BARE} /></p>}
        <Unelte vedere={vedere} />
      </div>
    </div>
  );
}
