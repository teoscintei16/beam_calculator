/** Setările: secțiunile în stânga, căutare peste toate, efect imediat. */
import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { Download, Search, SearchX, Upload } from 'lucide-react';
import { confirma } from '@/comune/confirmare';
import { FormularAntet } from '@/comune/FormularAntet';
import { ecran } from '@/comune/miscare';
import type { Parametri } from '@/comune/navigare';
import { Buton, Card, Dialog, Eroare, Gol, Incarcare } from '@/comune/ui';
import { CampSetare } from './CampSetare';
import { potriveste } from './cautare';
import { SectiuneMcp } from './SectiuneMcp';
import { SectiuneModule } from './SectiuneModule';
import { SectiuneReguli } from './SectiuneReguli';
import { type ActiuniSetari, type Setarile, useSetari } from './useSetari';
import './setari.css';

export function EcranSetari({ parametri }: { parametri: Parametri }) {
  const actiuni = useSetari();
  const [sectiune, setSectiune] = useState(String(parametri.sectiune ?? 'module'));
  const [cautat, setCautat] = useState('');
  const [probleme, setProbleme] = useState<string[]>([]);
  useEffect(() => {
    if (parametri.sectiune) setSectiune(String(parametri.sectiune));
  }, [parametri]);
  const { data, error, refetch } = actiuni.toate;
  if (error && !data)
    return (
      <Eroare mesaj={error.message} actiune={<Buton onClick={() => void refetch()}>Reîncearcă</Buton>} />
    );
  if (!data) return <Incarcare eticheta="Se încarcă setările" />;

  const activ = (cheie: string) => data.module.find((m) => m.cheie === cheie)?.activ !== false;
  const dinSchema = [...new Set(data.schema.map((c) => c.sectiune))];
  const sectiuni = [
    ['module', 'Module'],
    ...dinSchema.map((s) => [s, s]),
    ['reguli', 'Reguli de armare'],
    ...(activ('raport') ? [['antet', 'Date pentru raport']] : []),
    ...(activ('mcp') ? [['mcp', 'Asistent AI (MCP)']] : []),
  ];
  const cauta = cautat.trim();
  const aleasa = sectiuni.some(([c]) => c === sectiune) ? sectiune : 'module';
  const reseteaza = async () => {
    const raspuns = await confirma({
      titlu: 'Resetezi setările?',
      text: 'Setările, modulele și valorile tale implicite revin la cele de la instalare. Proiectele nu se schimbă.',
      da: 'Resetează',
    });
    if (raspuns === 'da') await actiuni.reseteaza();
  };

  return (
    <div className="setari">
      <aside>
        <label className="ui-search">
          <Search size={14} aria-hidden />
          <input
            className="ui-input"
            type="search"
            value={cautat}
            placeholder="Caută în setări"
            aria-label="Caută în setări"
            onChange={(e) => setCautat(e.target.value)}
          />
        </label>
        <nav aria-label="Secțiunile setărilor">
          {sectiuni.map(([cheie, titlu]) => (
            <button
              key={cheie}
              type="button"
              aria-current={!cauta && cheie === aleasa ? 'page' : undefined}
              onClick={() => {
                setSectiune(cheie);
                setCautat('');
              }}
            >
              {titlu}
            </button>
          ))}
        </nav>
        <div className="setari-fisier">
          <Buton mic pictograma={<Download size={13} />} onClick={() => void actiuni.exporta()}>
            Exportă
          </Buton>
          <Buton
            mic
            pictograma={<Upload size={13} />}
            onClick={() => void actiuni.importa().then((p) => setProbleme(p ?? []))}
          >
            Importă
          </Buton>
          <Buton mic fel="discret" onClick={() => void reseteaza()}>
            Resetează
          </Buton>
        </div>
      </aside>
      <AnimatePresence mode="wait" initial={false}>
        <motion.section
          key={cauta ? 'cautare' : aleasa}
          className="setari-continut"
          variants={ecran}
          initial="intra"
          animate="aici"
          exit="iese"
        >
          {cauta ? (
            <Gasite
              date={data}
              actiuni={actiuni}
              cautat={cauta}
              cuAntet={activ('raport')}
              cuMcp={activ('mcp')}
            />
          ) : aleasa === 'module' ? (
            <SectiuneModule date={data} actiuni={actiuni} module={data.module} />
          ) : aleasa === 'reguli' ? (
            <SectiuneReguli cautat="" />
          ) : aleasa === 'antet' ? (
            <Antet cautat="" />
          ) : aleasa === 'mcp' ? (
            <SectiuneMcp />
          ) : (
            <Campuri titlu={aleasa} date={data} actiuni={actiuni} cautat="" />
          )}
        </motion.section>
      </AnimatePresence>
      {probleme.length > 0 && (
        <Dialog
          titlu="Import cu probleme"
          subtitlu="Restul setărilor au fost aplicate."
          inchide={() => setProbleme([])}
          subsol={
            <Buton fel="principal" data-focus onClick={() => setProbleme([])}>
              Am înțeles
            </Buton>
          }
        >
          <ul>
            {probleme.map((p) => (
              <li key={p}>{p}</li>
            ))}
          </ul>
        </Dialog>
      )}
    </div>
  );
}

function Antet({ cautat }: { cautat: string }) {
  return (
    <FormularAntet
      titlu="Date pentru raport"
      detaliu="Apar în antetul raportului și în cartușul cu semnături. Câmpurile goale nu se afișează."
      arata={(eticheta) => potriveste(cautat, eticheta, 'date pentru raport')}
    />
  );
}

/** Setările unei secțiuni din schemă. Cele ale unui modul oprit nu apar. */
function campurile(date: Setarile, sectiune: string, cautat: string) {
  return date.schema.filter(
    (c) =>
      c.sectiune === sectiune &&
      (!c.modul || date.module.find((m) => m.cheie === c.modul)?.activ !== false) &&
      potriveste(cautat, c.eticheta, c.ajutor, c.sectiune),
  );
}

function Campuri({
  titlu,
  date,
  actiuni,
  cautat,
}: {
  titlu: string;
  date: Setarile;
  actiuni: ActiuniSetari;
  cautat: string;
}) {
  const campuri = campurile(date, titlu, cautat);
  if (!campuri.length) return null;
  return (
    <Card titlu={titlu}>
      {campuri.map((c) => (
        <CampSetare
          key={c.cheie}
          camp={c}
          valoare={date.valori[c.cheie]}
          schimba={(v) => actiuni.seteaza(c.cheie, v)}
        />
      ))}
    </Card>
  );
}

function Gasite({
  date,
  actiuni,
  cautat,
  cuAntet,
  cuMcp,
}: {
  date: Setarile;
  actiuni: ActiuniSetari;
  cautat: string;
  cuAntet: boolean;
  cuMcp: boolean;
}) {
  const module = date.module.filter((m) => potriveste(cautat, m.nume, m.descriere, m.grup, 'modul'));
  const sectiuni = [...new Set(date.schema.map((c) => c.sectiune))].filter(
    (s) => campurile(date, s, cautat).length,
  );
  return (
    <>
      {module.length > 0 && <SectiuneModule date={date} actiuni={actiuni} module={module} />}
      {sectiuni.map((s) => (
        <Campuri key={s} titlu={s} date={date} actiuni={actiuni} cautat={cautat} />
      ))}
      <SectiuneReguli cautat={cautat} />
      {cuAntet && <Antet cautat={cautat} />}
      {cuMcp && potriveste(cautat, 'asistent ai mcp claude server') && <SectiuneMcp />}
      {/* apare numai când nimic altceva nu s-a desenat (vezi setari.css) */}
      <div className="setari-nimic">
        <Gol pictograma={<SearchX size={28} aria-hidden />} titlu="Nimic găsit">
          Nicio setare pentru „{cautat}”.
        </Gol>
      </div>
    </>
  );
}
