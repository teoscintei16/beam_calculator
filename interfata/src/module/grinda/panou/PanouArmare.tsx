import type { DetaliiGrinda } from '@/api/tipuri';
import { apeleaza } from '@/api/punte';
import { numar } from '@/comune/formatare';
import { arieBare, bareCurate, eReazem, numeFata, rezultatul, type Sectiune as LocSectiune } from '../date';
import type { useRedistribuiri } from '../redistribuiri/useRedistribuiri';
import { DinReazem } from '../redistribuiri/DinReazem';
import { useCiorna } from '../useCiorna';
import { EditorArmare } from './EditorArmare';
import { RaportSectiune } from './Raport';
import { Sectiune } from './Sectiune';

/** Barele unei secțiuni, cu rezultatul ei lângă ele. Fiecare schimbare se aplică singură. */
export function PanouArmare({ detalii, deschidere, sectiune, cuFocus, redistribuiri }: {
  detalii: DetaliiGrinda;
  deschidere: number;
  sectiune: LocSectiune;
  cuFocus: boolean;
  redistribuiri: ReturnType<typeof useRedistribuiri>;
}) {
  const id = detalii.rezumat.id, d = detalii.deschideri[deschidere], a = d.armare[sectiune], r = rezultatul(d, sectiune);
  const { valoare, schimba } = useCiorna(a.randuri, (randuri) => apeleaza('grinda.seteaza_armare', { id, deschidere, sectiune, randuri: bareCurate(randuri) }),
    (v) => bareCurate(v).length > 0);
  const lipsa = r?.As_nec != null ? r.As_nec - arieBare(valoare) : 0;
  return (
    <>
      <Sectiune titlu="Armătura">
        <EditorArmare randuri={valoare} schimba={schimba} focus={cuFocus} />
        {a.comuna_cu && (
          <p className="ui-note">{a.doar_rand1 ? 'Rândul 1 trece peste reazem: se schimbă și la' : 'Reazem comun: se schimbă și la'} {numeFata(a.comuna_cu)}.</p>
        )}
        {lipsa > 1 && <p className="ui-note">Mai sunt necesari {numar(lipsa, 0)} mm².</p>}
      </Sectiune>
      <Sectiune titlu="Verificarea la moment"><RaportSectiune r={r} /></Sectiune>
      {eReazem(sectiune) && redistribuiri.active && <DinReazem detalii={detalii} fata={{ deschidere, sectiune }} redistribuiri={redistribuiri} />}
    </>
  );
}
