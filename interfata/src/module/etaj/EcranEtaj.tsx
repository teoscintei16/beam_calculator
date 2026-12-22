import { useEffect, useMemo, useState } from 'react';
import { Building2, PlugZap, Plus } from 'lucide-react';
import { useLucrare, useOperatie } from '@/api/folosire';
import type { RezultatPropunereTot } from '@/api/tipuri';
import { cate } from '@/comune/formatare';
import { mergiLa, type Parametri } from '@/comune/navigare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import { Buton, Eroare, Gol, Incarcare } from '@/comune/ui';
import { ActiuniEtaj } from './ActiuniEtaj';
import { dezleaga, leaga, useExportSchite, useImport, useRecitire } from './actiuni';
import { useCereriEtaj } from './cereri';
import { type GrindaPlan, grinziPePlan, rezumatEtaje } from './date';
import { Etaje } from './Etaje';
import { GrindaNouaDialog } from './GrindaNouaDialog';
import { IgnorateDialog } from './IgnorateDialog';
import { DialogImport } from './Import';
import { Detalii, Lista } from './Panou';
import { Plan } from './Plan';
import { PreviziuneTot } from './PreviziuneTot';
import { Recitire } from './Recitire';
import './etaj.css';
import './dialoguri.css';

/** Rămân între vizite: revii la etajul de unde ai plecat, cu planul apropiat de grinda închisă. */
const memorie = { etaj: '', deschisa: null as string | null };

/** Ecranul principal: planul etajului, cu starea fiecărei grinzi. */
export function EcranEtaj({ parametri }: { parametri: Parametri }) {
  const plan = useOperatie('etaj.plan', { etaj: String(parametri.etaj ?? memorie.etaj) });
  const proiect = useOperatie('proiect.stare', {});
  const aplicatie = useOperatie('aplicatie.stare', {});
  const etabs = useOperatie('etabs.stare', {});
  const [aleasa, setAleasa] = useState<string | null>(null);
  const [subCursor, setSubCursor] = useState<string | null>(null);
  const [deImportat, setDeImportat] = useState<{ grinzi: GrindaPlan[]; totEtajul: boolean } | null>(null);
  const [bareAlese, setBareAlese] = useState<string[] | null>(null);
  const [propus, setPropus] = useState<RezultatPropunereTot | null>(null);
  const [inDeschidere, setInDeschidere] = useState<GrindaPlan | null>(null);
  const [revineDe] = useState(() => memorie.deschisa);
  const etajul = plan.data?.etaj ?? '';
  const { importa, ruleaza } = useImport(etajul);
  const propune = useLucrare('propunere.tot');
  const recitire = useRecitire();
  const exportaSchite = useExportSchite();
  // cerută din paletă înainte să se știe etajul: așteaptă planul
  const [deExportat, setDeExportat] = useState(false);
  useEffect(() => {
    if (!deExportat || !etajul) return;
    setDeExportat(false);
    void exportaSchite('pdf', etajul);
  }, [deExportat, etajul, exportaSchite]);
  const [dialog, setDialog] = useState<'grinda-noua' | 'ignorate' | null>(null);
  /** `null` = tot proiectul. */
  const propuneArmarea = async (ids: string[] | null) => {
    try {
      setPropus(await propune.porneste({ ids }));
    } catch (e) {
      anuntaEroarea(e);
    }
  };
  useCereriEtaj((c) => {
    if (c === 'propune-tot') void propuneArmarea(null);
    else if (c === 'reciteste-tot') void recitire.reciteste();
    else if (c === 'exporta-etaj') setDeExportat(true);
    else if (c === 'exporta-tot') void exportaSchite('pdf', null);
    else setDialog(c);
  });
  const grinzi = useMemo(() => (plan.data && proiect.data ? grinziPePlan(plan.data, proiect.data) : []), [plan.data, proiect.data]);
  const etaje = useMemo(() => (plan.data && proiect.data ? rezumatEtaje(plan.data.etaje, proiect.data) : []), [plan.data, proiect.data]);
  useEffect(() => {
    setAleasa(null);
    setBareAlese(null);
    if (etajul) memorie.etaj = etajul;
  }, [etajul]);
  useEffect(() => {
    const tasta = (e: KeyboardEvent) => {
      const pas = e.key === 'PageUp' ? -1 : e.key === 'PageDown' ? 1 : 0;
      const nou = etaje[etaje.findIndex((x) => x.etaj === etajul) + pas];
      if (pas && nou) mergiLa('etaj', { etaj: nou.etaj });
    };
    window.addEventListener('keydown', tasta);
    return () => window.removeEventListener('keydown', tasta);
  }, [etaje, etajul]);

  // și fără niciun etaj, comenzile din paletă au dialogurile lor
  const suprapuneri = (
    <>
      {dialog === 'grinda-noua' && <GrindaNouaDialog etaj={etajul} inchide={() => setDialog(null)} />}
      {dialog === 'ignorate' && <IgnorateDialog inchide={() => setDialog(null)} />}
      {recitire.rezumat && <Recitire rezumat={recitire.rezumat} inchide={recitire.inchide} />}
      {propus && (
        <PreviziuneTot rezultat={propus} inchide={() => setPropus(null)}
          dinNou={() => { setPropus(null); void propuneArmarea(propus.grinzi.map((g) => g.id)); }}
          aplicat={(n) => { setPropus(null); anunta(`Armare aplicată la ${cate(n, 'grindă', 'grinzi')}`); }} />
      )}
    </>
  );
  if (plan.error) return <Eroare mesaj={plan.error.message} />;
  if (!plan.data || !proiect.data) return <Incarcare randuri={8} eticheta="Se citește planul etajului" />;
  if (!plan.data.etaje.length)
    return (
      <>
        <Gol pictograma={<Building2 size={30} />} titlu="Niciun etaj încă" actiune={
          <div className="ui-actions">
            <Buton pictograma={<Plus size={14} />} onClick={() => setDialog('grinda-noua')}>Grindă nouă</Buton>
            <Buton fel="principal" pictograma={<PlugZap size={14} />} onClick={() => mergiLa('start', { etabs: 1 })}>Conectează la ETABS</Buton>
          </div>
        }>
          Conectează-te la modelul din ETABS ca să vezi planul și să alegi grinzile.
        </Gol>
        {suprapuneri}
      </>
    );

  const conectat = plan.data.sursa === 'etabs';
  const neimportate = grinzi.filter((x) => !x.grinda);
  const importate = grinzi.flatMap((x) => (x.grinda ? [x.grinda.id] : []));
  const deschide = (x: GrindaPlan) => (x.grinda ? setInDeschidere(x) : conectat && setDeImportat({ grinzi: [x], totEtajul: false }));
  const deschisa = (x: GrindaPlan) => {
    memorie.deschisa = x.cheie;
    mergiLa('grinda', { id: x.grinda?.id });
  };
  const module = aplicatie.data?.module ?? {};

  return (
    <div className="etaj">
      <Etaje etaje={etaje} curent={etajul} alege={(e) => mergiLa('etaj', { etaj: e })} />
      <section className="etaj-plan" aria-label={`Etajul ${etajul}`}>
        <header>
          <div>
            <h1>{etajul}</h1>
            <p>{cate(grinzi.length, 'grindă', 'grinzi')}{conectat ? `, ${importate.length} în proiect` : ' din proiect. Conectează ETABS pentru structură.'}</p>
          </div>
          <ActiuniEtaj
            leaga={conectat && bareAlese === null ? () => setBareAlese([]) : undefined}
            importa={conectat && neimportate.length > 0 ? {
              text: `Importă ${importate.length ? 'restul' : 'etajul'}`, principal: !importate.length,
              oprit: ruleaza || !etabs.data, f: () => setDeImportat({ grinzi: neimportate, totEtajul: true }),
            } : undefined}
            reciteste={conectat && importate.length > 0 ? { oprit: recitire.ruleaza, f: () => void recitire.reciteste(importate) } : undefined}
            propune={module.propunere_tot && importate.length > 0 ? { oprit: propune.ruleaza, f: () => void propuneArmarea(importate) } : undefined}
            grindaNoua={() => setDialog('grinda-noua')}
            ignorate={() => setDialog('ignorate')}
            schiteEtaj={importate.length > 0 ? (format) => void exportaSchite(format, etajul) : undefined}
            schiteTot={proiect.data.grinzi.length > 0 ? () => void exportaSchite('pdf', null) : undefined}
          />
        </header>
        {proiect.data.schimbate.length > 0 && (
          <p className="nota-schimbate" role="status">
            {cate(proiect.data.schimbate.length, 'grindă are', 'grinzi au')} acum un rezultat mai slab decât la salvare: proiectul a fost calculat cu o versiune mai veche a verificărilor.
            {module.avertizari && <Buton mic fel="discret" onClick={() => mergiLa('avertizari')}>Vezi cauzele</Buton>}
          </p>
        )}
        {bareAlese !== null && (
          <div className="mod-legare" role="status">
            <span>{bareAlese.length ? cate(bareAlese.length, 'bară aleasă', 'bare alese') : 'Alege pe plan barele care formează o singură grindă.'}</span>
            <Buton mic fel="discret" onClick={() => setBareAlese(null)}>Renunță</Buton>
            <Buton mic fel="principal" disabled={bareAlese.length < 2} onClick={async () => (await leaga(bareAlese)) && setBareAlese(null)}>Leagă</Buton>
          </div>
        )}
        <Plan lucreaza={propune.ruleaza} plan={plan.data} grinzi={grinzi} aleasa={aleasa} subCursor={subCursor} bareAlese={bareAlese} alege={setAleasa} arata={setSubCursor}
          deschide={deschide} inDeschidere={inDeschidere} deschisa={deschisa} revineDe={revineDe}
          alegeBara={(n) => setBareAlese((b) => (b?.includes(n) ? b.filter((x) => x !== n) : [...(b ?? []), n]))} />
        <Legenda />
      </section>
      <aside className="etaj-panou">
        <Lista grinzi={grinzi} aleasa={aleasa} alege={setAleasa} arata={setSubCursor} deschide={deschide}
          detalii={(g) => <Detalii g={g} deschide={() => deschide(g)} importa={() => setDeImportat({ grinzi: [g], totEtajul: false })} dezleaga={() => void dezleaga(g.lant.titlu)} />} />
      </aside>
      {deImportat && etabs.data && (
        <DialogImport numar={deImportat.grinzi.length} etaj={deImportat.totEtajul ? etajul : undefined} etabs={etabs.data} ductilitate={String(aplicatie.data?.setari['etabs.ductilitate_secundare'] ?? '')}
          inchide={() => setDeImportat(null)} porneste={(c) => { setDeImportat(null); void importa(deImportat.grinzi, c); }} />
      )}
      {suprapuneri}
    </div>
  );
}

function Legenda() {
  return (
    <ul className="legenda" aria-label="Legenda">
      <li><i className="ok" />verificată</li>
      <li><i className="atentie" />△ cu atenționări</li>
      <li><i className="nu" />✕ nu trece</li>
      <li><i className="necalculata" />necalculată</li>
      <li><i className="neimportata" />neimportată</li>
    </ul>
  );
}
