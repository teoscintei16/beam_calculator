import type { DetaliiGrinda, ValoriGeometrie, ValoriMateriale } from '@/api/tipuri';
import { apeleaza } from '@/api/punte';
import { anuntaEroarea } from '@/comune/notificari';
import { Comutator, Segmente } from '@/comune/ui';
import { CampNumar } from './CampNumar';
import { Sectiune } from './Sectiune';

const CLASE = [['DCL', 'DCL'], ['DCM', 'DCM'], ['DCH', 'DCH']] as const;
const TAIERE = [['capete', 'Pe capete'], ['maxima', 'Maximă']] as const;
const CAPETE = [['I', 'Stânga'], ['camp', 'Câmp'], ['J', 'Dreapta']] as const;
const EFORTURI = [['M_max', 'M max', 'kNm'], ['M_min', 'M min', 'kNm'], ['V_G', 'V G', 'kN']] as const;

/** Datele întregii grinzi, când nu e nimic ales. */
export function Materiale({ detalii }: { detalii: DetaliiGrinda }) {
  const m = detalii.materiale;
  const scrie = (valori: ValoriMateriale) => void apeleaza('grinda.seteaza_materiale', { id: detalii.rezumat.id, valori }).catch(anuntaEroarea);
  const camp = (k: 'fyk' | 'fyd' | 'gamma_Rd' | 'c_sup' | 'c_inf', eticheta: string, unitate?: string) => (
    <CampNumar eticheta={eticheta} unitate={unitate} valoare={m[k]} scrie={(v) => v !== null && scrie({ [k]: v })} />
  );
  return (
    <>
      <Sectiune titlu="Materiale">
        <label className="camp-numar">
          <span>Beton</span>
          <select className="ui-select" value={m.beton} onChange={(e) => scrie({ beton: e.target.value })}>
            {detalii.clase_beton.map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
        {camp('fyk', 'fyk', 'N/mm²')}
        {camp('fyd', 'fyd', 'N/mm²')}
        {camp('gamma_Rd', 'γRd')}
      </Sectiune>
      <Sectiune titlu="Acoperiri">
        {camp('c_sup', 'Sus', 'mm')}
        {camp('c_inf', 'Jos', 'mm')}
        <CampNumar eticheta="Între rânduri" unitate="mm" valoare={m.e} gol="25" ajutor="Distanța liberă dintre rândurile de bare" scrie={(e) => scrie({ e })} />
      </Sectiune>
      <Sectiune titlu="Calcul">
        <div className="camp-numar"><span>Forța tăietoare</span>
          <Segmente eticheta="Forța tăietoare" valoare={m.forta_taietoare as 'capete' | 'maxima'} variante={TAIERE} schimba={(forta_taietoare) => scrie({ forta_taietoare })} />
        </div>
        {detalii.deschideri.length > 1 && (
          <div className="camp-numar"><span>Armătură continuă pe reazeme</span>
            <Comutator eticheta="Armătură continuă pe reazeme" activ={detalii.armare_continua} schimba={(armare_continua) => scrie({ armare_continua })} />
          </div>
        )}
      </Sectiune>
    </>
  );
}

/** Datele unei deschideri: geometria și eforturile, fiecare cu sursa ei. */
export function DateDeschidere({ detalii, deschidere }: { detalii: DetaliiGrinda; deschidere: number }) {
  const d = detalii.deschideri[deschidere], id = detalii.rezumat.id;
  const geometrie = (valori: ValoriGeometrie) => void apeleaza('grinda.seteaza_geometrie', { id, deschidere, valori }).catch(anuntaEroarea);
  const din = (cheie: string) => d.surse[cheie] ?? '';
  return (
    <>
      <Sectiune titlu="Geometria">
        {(['b', 'h'] as const).map((k) => <CampNumar key={k} eticheta={k} unitate="mm" valoare={d[k]} sursa={din(k)} scrie={(v) => v !== null && geometrie({ [k]: v })} />)}
        <CampNumar eticheta="L (ax la ax)" unitate="m" valoare={d.L} sursa={din('L')} scrie={(v) => v !== null && geometrie({ L: v })} />
        <CampNumar eticheta="Lumina" unitate="m" valoare={d.L0_impusa} gol={`automat: ${d.L0.toFixed(3)}`} scrie={(L0) => geometrie({ L0 })} />
        <div className="camp-numar" title={din('dc') || undefined}><span>Ductilitate</span>
          <Segmente eticheta="Clasa de ductilitate" valoare={d.dc as 'DCH'} variante={CLASE} schimba={(dc) => geometrie({ dc })} />
        </div>
        <p className="ui-note">Reazeme: {d.reazem_st.tip} la stânga, {d.reazem_dr.tip} la dreapta.</p>
      </Sectiune>
      <Sectiune titlu="Eforturi">
        {CAPETE.map(([capat, nume]) => (
          <fieldset key={capat} className="eforturi">
            <legend>{nume}</legend>
            {EFORTURI.map(([k, eticheta, unitate]) => (
              <CampNumar key={k} eticheta={eticheta} unitate={unitate} valoare={d.eforturi[capat][k]} sursa={din(`${capat}.${k}`)}
                scrie={(v) => v !== null && void apeleaza('grinda.seteaza_eforturi', { id, deschidere, capat, valori: { [k]: v } }).catch(anuntaEroarea)} />
            ))}
          </fieldset>
        ))}
      </Sectiune>
    </>
  );
}
