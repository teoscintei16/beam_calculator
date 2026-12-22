import { useState } from 'react';
import type { DetaliiGrinda, SetEtrieriDate } from '@/api/tipuri';
import { apeleaza } from '@/api/punte';
import { numar, raport } from '@/comune/formatare';
import { anuntaEroarea } from '@/comune/notificari';
import { Buton, Cifra, Comutator, Insigna, Segmente } from '@/comune/ui';
import { DIAMETRE, DIAMETRE_ETRIERI, numeSectiune } from '../date';
import { useCiorna } from '../useCiorna';
import { CampNumar } from './CampNumar';
import { Diametru, Pas } from './Pas';
import { Sectiune } from './Sectiune';

type Zona = 'toate' | 'I' | 'camp' | 'J';
const ZONE = [['toate', 'Toată'], ['I', 'St'], ['camp', 'Câmp'], ['J', 'Dr']] as const;

/** Etrierii (pe toată deschiderea sau pe o zonă) și barele înclinate, cu forța tăietoare. */
export function PanouEtrieri({ detalii, deschidere }: { detalii: DetaliiGrinda; deschidere: number }) {
  const [zona, setZona] = useState<Zona>('toate');
  const d = detalii.deschideri[deschidere], e = d.etrieri, id = detalii.rezumat.id;
  const proprii = zona === 'toate' ? e.seturi : e.zone[zona];
  const trimite = (seturi: SetEtrieriDate[], lungimi?: Record<string, number>) =>
    apeleaza('grinda.seteaza_etrieri', { id, deschidere, seturi, zona: zona === 'toate' ? null : zona, ...(lungimi && { lungimi }) }).catch(anuntaEroarea);
  return (
    <>
      <Sectiune titlu="Etrieri">
        <Segmente eticheta="Zona etrierilor" valoare={zona} variante={ZONE} schimba={setZona} />
        {proprii ? (
          <Seturi key={zona} id={id} deschidere={deschidere} zona={zona} seturi={proprii} />
        ) : (
          <p className="ui-note">Zona folosește etrierii deschiderii.</p>
        )}
        {zona !== 'toate' && (
          <Buton mic onClick={() => void trimite(proprii ? [] : e.seturi.map((x) => ({ ...x, pas: zona === 'camp' ? (x.pas_camp ?? x.pas) : x.pas, pas_camp: null })))}>
            {proprii ? 'Revino la etrierii deschiderii' : 'Etrieri proprii în zonă'}
          </Buton>
        )}
        {(zona === 'I' || zona === 'J') && proprii && (
          <CampNumar eticheta="Lungimea zonei" unitate="m" valoare={e.lungimi[zona] ?? null} scrie={(v) => v !== null && void trimite(proprii, { [zona]: v })} />
        )}
        <p className="ui-note">Pas maxim la reazem: {numar(e.pas_maxim, 0)} mm ({e.pas_maxim_explicatie}).</p>
      </Sectiune>
      <Inclinate detalii={detalii} deschidere={deschidere} />
      <Taiere detalii={detalii} deschidere={deschidere} />
    </>
  );
}

function Seturi({ id, deschidere, zona, seturi }: { id: string; deschidere: number; zona: Zona; seturi: SetEtrieriDate[] }) {
  const { valoare, schimba } = useCiorna(seturi, (s) => apeleaza('grinda.seteaza_etrieri', { id, deschidere, seturi: s, zona: zona === 'toate' ? null : zona }),
    (v) => v.length > 0);
  const pune = (k: number, x: Partial<SetEtrieriDate>) => schimba(valoare.map((y, j) => (j === k ? { ...y, ...x } : y)));
  return (
    <div className="seturi">
      {valoare.map((s, k) => (
        <fieldset key={k}>
          <legend>{valoare.length > 1 ? `Setul ${k + 1} (2 ramuri)` : '2 ramuri'}</legend>
          <div className="grupa">
            <Diametru valoare={s.diametru} variante={DIAMETRE_ETRIERI} eticheta={`Setul ${k + 1}, diametrul`} schimba={(diametru) => pune(k, { diametru })} />
            {valoare.length > 1 && <Buton fel="discret" mic onClick={() => schimba(valoare.filter((_, j) => j !== k))}>Scoate</Buton>}
          </div>
          <CampNumar eticheta={zona === 'toate' ? 'Pas la reazem' : 'Pas'} unitate="mm" valoare={s.pas} scrie={(v) => v && pune(k, { pas: v })} />
          {zona === 'toate' && <CampNumar eticheta="Pas în câmp" unitate="mm" valoare={s.pas_camp} gol="ca la reazem" scrie={(v) => pune(k, { pas_camp: v })} />}
        </fieldset>
      ))}
      {valoare.length < 3 && <Buton fel="discret" mic onClick={() => schimba([...valoare, valoare[valoare.length - 1]])}>+ Set de etrieri</Buton>}
    </div>
  );
}

function Inclinate({ detalii, deschidere }: { detalii: DetaliiGrinda; deschidere: number }) {
  const d = detalii.deschideri[deschidere], id = detalii.rezumat.id, t = d.rezultat?.taiere;
  const { valoare, schimba } = useCiorna(d.inclinate, (bare) => apeleaza('grinda.seteaza_inclinate', { id, deschidere, bare }));
  return (
    <Sectiune titlu="Bare înclinate" actiune={<Comutator eticheta="Bare înclinate" activ={valoare !== null} schimba={(a) => schimba(a ? { n: 2, d: 16 } : null)} />}>
      {valoare && (
        <div className="grupa">
          <Pas valoare={valoare.n} minim={1} maxim={8} eticheta="Bare înclinate pe direcție" schimba={(n) => schimba({ ...valoare, n })} />
          <Diametru valoare={valoare.d} variante={DIAMETRE} eticheta="Diametrul barelor înclinate" schimba={(x) => schimba({ ...valoare, d: x })} />
          <span className="arie">pe direcție</span>
        </div>
      )}
      {t?.inclinate_necesare
        ? <p className="ui-note">Necesare: {numar(t.Asi_nec, 0)} mm² pe direcție; puse: {numar(t.Asi_eff, 0)} mm². {t.ok_inclinate ? 'Ajung.' : 'Nu ajung.'}</p>
        : t && <p className="ui-note">Calculul nu cere bare înclinate.</p>}
    </Sectiune>
  );
}

function Taiere({ detalii, deschidere }: { detalii: DetaliiGrinda; deschidere: number }) {
  const t = detalii.deschideri[deschidere].rezultat?.taiere;
  if (!t) return null;
  return (
    <Sectiune titlu="Forța tăietoare" actiune={<Insigna stare={t.ok ? 'ok' : 'nu'} text={t.ok ? 'Trece' : 'Nu trece'} />}>
      <table className="tabel-taiere">
        <thead><tr><th>Zona</th><th>V etrieri</th><th>V<sub>Rd,s</sub></th><th>Raport</th></tr></thead>
        <tbody>
          {t.zone.map((z) => (
            <tr key={z.zona}>
              <td>{numeSectiune(z.zona)}</td>
              <td><Cifra valoare={z.V_etr} format={numar} /></td>
              <td><Cifra valoare={z.V_Rd_s} format={numar} /></td>
              <td><Cifra valoare={z.raport} format={raport} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="ui-note">Valorile sunt în kN.</p>
    </Sectiune>
  );
}
