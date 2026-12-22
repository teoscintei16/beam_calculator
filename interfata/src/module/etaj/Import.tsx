import { useState } from 'react';
import { TriangleAlert } from 'lucide-react';
import { useOperatie } from '@/api/folosire';
import type { StareEtabs } from '@/api/tipuri';
import { cate } from '@/comune/formatare';
import { Buton, Dialog, Eroare, Segmente } from '@/comune/ui';

export interface CerereImport {
  seismica: string;
  gravitationala: string;
  ductilitate: string;
  /** Toate grinzile modelului, nu numai cele alese. */
  toate: boolean;
}

/** Combinațiile și clasa de ductilitate, confirmate înainte de citire. Arată ce lipsește din înfășurătoare.
 *  `etaj`: importul e pentru tot etajul, deci se poate extinde la toate etajele. */
export function DialogImport({ numar, etaj, etabs, ductilitate, inchide, porneste }: {
  numar: number; etaj?: string; etabs: StareEtabs; ductilitate: string; inchide: () => void; porneste: (c: CerereImport) => void;
}) {
  const [seismica, setSeismica] = useState(etabs.combinatie_seismica);
  const [gravitationala, setGravitationala] = useState(etabs.combinatie_gravitationala);
  const [dc, setDc] = useState(ductilitate === 'DCM' ? 'DCM' : 'DCH');
  const [toate, setToate] = useState(false);
  const aleasa = seismica.split(';')[0].trim();
  const verificare = useOperatie('etabs.verifica_combinatii', { seismica: aleasa }, { activ: !!aleasa });
  const lipsa = verificare.data?.lipsa ?? [];
  const cuLipsa = seismica.includes(';');
  const optiuni = (valoare: string) => (etabs.combinatii.includes(valoare) || !valoare ? etabs.combinatii : [valoare, ...etabs.combinatii]);
  return (
    <Dialog titlu={toate ? 'Importă toate etajele' : `Importă ${cate(numar, 'grindă', 'grinzi')}`} subtitlu="Geometria și eforturile se citesc din ETABS. Modelul nu se modifică." marime="medium" inchide={inchide}
      subsol={
        <>
          <Buton fel="discret" onClick={inchide}>Renunță</Buton>
          <Buton fel="principal" data-focus disabled={!seismica || !gravitationala} onClick={() => porneste({ seismica, gravitationala, ductilitate: dc, toate })}>Importă</Buton>
        </>
      }>
      {etaj !== undefined && etabs.etaje.length > 1 && (
        <Segmente eticheta="Ce se importă" valoare={toate ? 'toate' : 'etaj'} schimba={(v) => setToate(v === 'toate')}
          variante={[['etaj', `Etajul ${etaj}`], ['toate', `Toate etajele (${etabs.etaje.length})`]] as const} />
      )}
      <div className="ui-form-grid">
        <label className="ui-field"><span>Momente, din seism</span>
          <select value={aleasa} onChange={(e) => setSeismica(e.target.value)}>
            {!aleasa && <option value="">Alege combinația</option>}
            {optiuni(aleasa).map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
        <label className="ui-field"><span>Forța tăietoare V<sub>G</sub>, din gravitație</span>
          <select value={gravitationala} onChange={(e) => setGravitationala(e.target.value)}>
            {!gravitationala && <option value="">Alege combinația</option>}
            {optiuni(gravitationala).map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
      </div>
      {verificare.error && <Eroare mesaj={verificare.error.message} />}
      {lipsa.length > 0 && (
        <div className="import-lipsa" role="status">
          <TriangleAlert size={16} aria-hidden />
          <div>
            <strong>{aleasa} nu cuprinde {cate(lipsa.length, 'combinație seismică', 'combinații seismice')} din model</strong>
            <p>{lipsa.join(', ')}. Eforturile lor pot fi mai mari decât cele din înfășurătoare.</p>
            <label className="ui-check"><input type="checkbox" checked={cuLipsa} onChange={(e) => setSeismica(e.target.checked ? [aleasa, ...lipsa].join('; ') : aleasa)} />Ia-le și pe ele în calcul</label>
          </div>
        </div>
      )}
      <div className="import-dc">
        <span>Bare „Secondary” sau fără clasă de ductilitate în ETABS</span>
        <Segmente eticheta="Clasa de ductilitate presupusă" valoare={dc} schimba={setDc} variante={[['DCH', 'DCH'], ['DCM', 'DCM']] as const} />
      </div>
    </Dialog>
  );
}
