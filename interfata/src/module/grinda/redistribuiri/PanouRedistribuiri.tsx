import { useState } from 'react';
import { Wand } from 'lucide-react';
import type { AnalizaRedistribuire, DetaliiGrinda, RezultatAutomat, RezultatRedistribuire } from '@/api/tipuri';
import { useActiune, useClient, useLucrare, useOperatie } from '@/api/folosire';
import { cate } from '@/comune/formatare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import { Buton, Incarcare } from '@/comune/ui';
import { Sectiune } from '../panou/Sectiune';
import { DesenLegaturi, PANOU } from './DesenLegaturi';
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
      {intreGrinzi.map((d) => <Directie key={d.cheie} id={detalii.rezumat.id} revizie={detalii.revizie} {...d} />)}
      {intreGrinzi.length > 0 && <Transfer detalii={detalii} />}
      <Active id={detalii.rezumat.id} />
      {DIRECTII.map((d) => <Aplicata key={d.cheie} id={detalii.rezumat.id} {...d} />)}
    </>
  );
}

const rezumat = (r: RezultatRedistribuire) => anunta(`${r.ok ? 'Redistribuit' : 'Redistribuit parțial'}: ${cate(r.grinzi.length, 'grindă recalculată', 'grinzi recalculate')}.`);

function Automat({ id }: { id: string }) {
  const { porneste, ruleaza, opreste, stare } = useLucrare('redistribuiri.automat');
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
      {ruleaza && stare?.text && <p className="ui-note" role="status">{stare.text}</p>}
      {r && !r.ok && <p className="nota-redistribuire">Nici cu toate redistribuirile armătura nu ajunge. Proiectul a rămas neschimbat; deficitul e în jurnal.</p>}
      {r && <details className="ui-details"><summary>Jurnalul căutării</summary><pre className="jurnal">{r.jurnal.join('\n')}</pre></details>}
    </Sectiune>
  );
}

function Directie({ id, revizie, cheie, titlu, detaliu }: { id: string; revizie: number; cheie: 'plan' | 'verticala'; titlu: string; detaliu: string }) {
  const analiza = useActiune(`redistribuiri.analiza_${cheie}`), aplica = useActiune(`redistribuiri.aplica_${cheie}`);
  const client = useClient();
  const [facutaLa, setFacutaLa] = useState<number | null>(null);
  // după orice modificare a grinzii (și după aplicarea celeilalte direcții) analiza veche nu mai e adevărată
  const a: AnalizaRedistribuire | undefined = facutaLa === revizie ? analiza.data : undefined;
  const analizeaza = () => {
    setFacutaLa(revizie);
    analiza.mutate({ id }, {
      // desenul vechi poate fi de dinaintea unei modificări la o grindă vecină
      onSuccess: () => void client.invalidateQueries({ queryKey: ['redistribuiri.desen'] }), onError: anuntaEroarea,
    });
  };
  const scrie = () => aplica.mutate({ id }, { onSuccess: rezumat, onError: anuntaEroarea });
  return (
    <Sectiune titlu={titlu} actiune={<Buton mic disabled={analiza.isPending} onClick={analizeaza}>Analizează</Buton>}>
      <p className="ui-note">{detaliu}</p>
      {analiza.isPending && <Incarcare randuri={3} />}
      {a && (
        <>
          <p>{!a.necesara ? 'Nu este necesară: armătura maximă ajunge.' : a.aplicabila ? 'Grinzile vecine pot prelua deficitul.' : 'Grinzile vecine nu au destulă rezervă.'}</p>
          {a.necesara && <DesenLegaturi id={id} directie={cheie} sursa="analiza" />}
          {a.avertizari.map((t) => <p key={t} className="nota-redistribuire">{t}</p>)}
          {a.aplicabila && <Buton fel="principal" disabled={aplica.isPending} onClick={scrie}>{aplica.isPending ? 'Se rearmează' : 'Aplică și rearmează'}</Buton>}
          <details className="ui-details"><summary>Detalii</summary><pre className="jurnal">{a.text}</pre></details>
        </>
      )}
    </Sectiune>
  );
}

/** Transferurile deja aplicate pe o direcție, fie că grinda cedează, fie că preia. */
function Aplicata({ id, cheie, titlu }: { id: string; cheie: 'plan' | 'verticala'; titlu: string }) {
  const { data } = useOperatie('redistribuiri.desen', { id, directie: cheie, sursa: 'proiect', loc: PANOU }, { pastreaza: false });
  if (!data || data.mutat <= 0) return null;
  return <Sectiune titlu={`${titlu}, aplicat`}><DesenLegaturi id={id} directie={cheie} sursa="proiect" /></Sectiune>;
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
