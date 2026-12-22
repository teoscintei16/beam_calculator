import { useState } from 'react';
import { Wand } from 'lucide-react';
import type { AnalizaRedistribuire, DetaliiGrinda, RezultatAutomat, RezultatRedistribuire } from '@/api/tipuri';
import { useActiune, useLucrare, useOperatie } from '@/api/folosire';
import { cate } from '@/comune/formatare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import { Buton, Incarcare } from '@/comune/ui';
import { Sectiune } from '../panou/Sectiune';
import { Transfer } from './Transfer';

const DIRECTII = [
  { modul: 'redistribuire_plan', cheie: 'plan', titlu: 'În plan', detaliu: 'Spre grinzile paralele de pe etaj.' },
  { modul: 'redistribuire_verticala', cheie: 'verticala', titlu: 'Pe verticală', detaliu: 'Spre grinzile aliniate, cel mult ±2 etaje.' },
] as const;
const FELURI = [['camp', 'Reazem → câmp'], ['reazeme', 'Reazem → reazem'], ['plan', 'În plan'], ['verticala', 'Pe verticală'], ['manuala', 'Transferuri alese']] as const;

/** Redistribuirile care nu pornesc de la un singur reazem: automat, în plan, pe verticală, și ce e activ acum. */
export function PanouRedistribuiri({ detalii }: { detalii: DetaliiGrinda }) {
  const module = useOperatie('aplicatie.stare', {}).data?.module ?? {};
  const intreGrinzi = DIRECTII.filter((d) => module[d.modul] !== false);
  return (
    <>
      <Automat id={detalii.rezumat.id} />
      {intreGrinzi.map((d) => <Directie key={d.cheie} id={detalii.rezumat.id} {...d} />)}
      {intreGrinzi.length > 0 && <Transfer detalii={detalii} />}
      <Active id={detalii.rezumat.id} />
    </>
  );
}

const rezumat = (r: RezultatRedistribuire) => anunta(`${r.ok ? 'Redistribuit' : 'Redistribuit parțial'}: ${cate(r.grinzi.length, 'grindă recalculată', 'grinzi recalculate')}.`);

function Automat({ id }: { id: string }) {
  const { porneste, ruleaza, opreste } = useLucrare('redistribuiri.automat');
  const [r, setR] = useState<RezultatAutomat | null>(null);
  const ruleazaAcum = async () => {
    try {
      const x = await porneste({ id });
      setR(x);
      if (x?.ok) anunta(`Grinda e armată${x.folosite.length ? ` cu redistribuire ${x.folosite.join(', ')}` : ''}.`);
    } catch (e) {
      anuntaEroarea(e);
    }
  };
  return (
    <Sectiune titlu="Automat">
      <p className="ui-note">Încearcă pe rând reazem → câmp, în plan și pe verticală, în limitele din reguli, până când armătura ajunge.</p>
      <div className="ui-actions">
        <Buton fel="principal" pictograma={<Wand size={14} />} disabled={ruleaza} onClick={() => void ruleazaAcum()}>{ruleaza ? 'Se caută' : 'Caută automat'}</Buton>
        {ruleaza && <Buton onClick={opreste}>Oprește</Buton>}
      </div>
      {r && !r.ok && <p className="nota-redistribuire">Nici cu toate redistribuirile armătura nu ajunge. Proiectul a rămas neschimbat; deficitul e în jurnal.</p>}
      {r && <details className="ui-details"><summary>Jurnalul căutării</summary><pre className="jurnal">{r.jurnal.join('\n')}</pre></details>}
    </Sectiune>
  );
}

function Directie({ id, cheie, titlu, detaliu }: { id: string; cheie: 'plan' | 'verticala'; titlu: string; detaliu: string }) {
  const analiza = useActiune(`redistribuiri.analiza_${cheie}`), aplica = useActiune(`redistribuiri.aplica_${cheie}`);
  const a: AnalizaRedistribuire | undefined = analiza.data;
  const scrie = () => aplica.mutate({ id }, { onSuccess: (r) => { rezumat(r); analiza.reset(); }, onError: anuntaEroarea });
  return (
    <Sectiune titlu={titlu} actiune={<Buton mic disabled={analiza.isPending} onClick={() => analiza.mutate({ id }, { onError: anuntaEroarea })}>Analizează</Buton>}>
      <p className="ui-note">{detaliu}</p>
      {analiza.isPending && <Incarcare randuri={3} />}
      {a && (
        <>
          <p>{!a.necesara ? 'Nu este necesară: armătura maximă ajunge.' : a.aplicabila ? 'Grinzile vecine pot prelua deficitul.' : 'Grinzile vecine nu au destulă rezervă.'}</p>
          <details className="ui-details" open={a.necesara}><summary>Analiza</summary><pre className="jurnal">{a.text}</pre></details>
          {a.aplicabila && <Buton fel="principal" disabled={aplica.isPending} onClick={scrie}>Aplică și rearmează</Buton>}
        </>
      )}
    </Sectiune>
  );
}

function Active({ id }: { id: string }) {
  const stare = useOperatie('redistribuiri.stare', { id }).data, anuleaza = useActiune('redistribuiri.anuleaza');
  if (!stare) return null;
  const active = FELURI.filter(([k]) => (k === 'camp' || k === 'reazeme' ? stare[k].length > 0 : stare[k]));
  const scoate = (fel: (typeof FELURI)[number][0] | 'toate') => anuleaza.mutate({ id, fel }, { onError: anuntaEroarea });
  return (
    <Sectiune titlu="Active pe grindă" actiune={active.length > 1 && <Buton fel="discret" mic onClick={() => scoate('toate')}>Anulează toate</Buton>}>
      {active.length === 0 && <p className="ui-note">Nicio redistribuire. Rezultatele folosesc momentele din calcul.</p>}
      <ul className="active">
        {active.map(([k, nume]) => (
          <li key={k}>
            <span>{nume}{k === 'camp' && stare.camp.map((t) => <small key={t}>{t}</small>)}{k === 'reazeme' && stare.reazeme.map((s) => <small key={s.text}>{s.text}</small>)}</span>
            <Buton fel="discret" mic onClick={() => scoate(k)} aria-label={`Anulează: ${nume}`}>Anulează</Buton>
          </li>
        ))}
      </ul>
    </Sectiune>
  );
}
