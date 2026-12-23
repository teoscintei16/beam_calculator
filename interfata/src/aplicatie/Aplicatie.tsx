import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';
import { useOperatie } from '@/api/folosire';
import { useIntrebare } from '@/comune/confirmare';
import { cate } from '@/comune/formatare';
import { ecran as miscareEcran } from '@/comune/miscare';
import type { Comanda, Context } from '@/comune/modul';
import { mergiInapoi, mergiLa, useLoc } from '@/comune/navigare';
import { Eroare } from '@/comune/ui';
import { useAspect } from './aspect';
import { BaraTitlu } from './BaraTitlu';
import { ComenziFereastra } from './ComenziFereastra';
import { moduleActive } from './module';
import { Margini } from './Margini';
import { Paleta } from './Paleta';
import { Plasa } from './Plasa';
import { anuleaza, deschide, proiectNou, refa, salveaza } from '@/comune/actiuniProiect';
import { Semn } from '@/comune/Semn';
import { Confirmare, LucrariActive, Notificari } from './Suprapuneri';
import { useTaste } from './taste';

const COMENZI: Comanda[] = [
  { id: 'nou', titlu: 'Proiect nou', grup: 'Proiect', tasta: 'Ctrl+N', f: () => void proiectNou() },
  { id: 'deschide', titlu: 'Deschide proiect', grup: 'Proiect', tasta: 'Ctrl+O', f: () => void deschide() },
  { id: 'salveaza', titlu: 'Salvează', grup: 'Proiect', tasta: 'Ctrl+S', f: () => void salveaza() },
  { id: 'salveaza-ca', titlu: 'Salvează ca', grup: 'Proiect', tasta: 'Ctrl+Shift+S', f: () => void salveaza(true) },
  { id: 'anuleaza', titlu: 'Anulează ultima modificare', grup: 'Proiect', tasta: 'Ctrl+Z', f: () => void anuleaza() },
  { id: 'refa', titlu: 'Refă modificarea', grup: 'Proiect', tasta: 'Ctrl+Y', f: () => void refa() },
  { id: 'inapoi', titlu: 'Înapoi la ecranul anterior', grup: 'Navigare', tasta: 'Alt+ArrowLeft', f: mergiInapoi },
];

function comenzileProgramului(context: Context): Comanda[] {
  const module = moduleActive(context.aplicatie.module);
  return [
    ...module.filter((m) => m.inBara !== false).map((m, i) => ({ id: `ecran-${m.cheie}`, titlu: m.titlu, grup: 'Ecrane', tasta: `Ctrl+${i + 1}`, f: () => mergiLa(m.cheie) })),
    ...module.flatMap((m) => m.comenzi?.(context) ?? []),
    ...COMENZI,
    ...context.proiect.grinzi.map((g) => ({
      id: `grinda-${g.id}`, titlu: g.titlu, grup: 'Grinzi', detaliu: [g.etichete, g.etaj, g.sectiune].filter(Boolean).join(' · '), f: () => mergiLa('grinda', { id: g.id }),
    })),
  ];
}

/** Pornit cu un proiect (dublu clic pe fișier): direct la etaj, nu la Start. */
function useEcranInitial(context: Context | null) {
  const asezat = useRef(false);
  useLayoutEffect(() => {
    if (!context || asezat.current) return;
    asezat.current = true;
    if (context.proiect.cale) mergiLa('etaj');
  }, [context]);
}

export function Aplicatie() {
  const aplicatie = useOperatie('aplicatie.stare', {});
  const proiect = useOperatie('proiect.stare', {});
  const [paleta, setPaleta] = useState(false);
  const intrebare = useIntrebare();
  const loc = useLoc();
  useAspect(aplicatie.data?.setari);
  const context = useMemo(() => (aplicatie.data && proiect.data ? { aplicatie: aplicatie.data, proiect: proiect.data } : null), [aplicatie.data, proiect.data]);
  const comenzi = useMemo(() => (context ? comenzileProgramului(context) : []), [context]);
  const taste = useMemo(() => [...comenzi, { id: 'paleta', titlu: '', grup: '', tasta: 'Ctrl+K', f: () => setPaleta(true) }], [comenzi]);
  useTaste(taste, paleta || intrebare !== null);
  const eroare = aplicatie.error ?? proiect.error;
  useEffect(() => {
    if (context) document.title = `${context.proiect.modificat ? '• ' : ''}${context.proiect.nume} – Grinzi`;
  }, [context]);
  useEcranInitial(context);

  if (!context)
    return (
      <div className="pornire">
        <ComenziFereastra />
        <Semn marime={72} animat />
        <h1>Grinzi</h1>
        {eroare ? <Eroare mesaj={eroare.message} /> : <p>Se pornește</p>}
      </div>
    );
  const module = moduleActive(context.aplicatie.module);
  const curent = module.find((m) => m.cheie === loc.ecran) ?? module[0];
  const { grinzi } = context.proiect;
  return (
    <div className="cadru">
      <BaraTitlu context={context} module={module} cauta={() => setPaleta(true)} />
      <LucrariActive />
      <main>
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={curent.cheie} className="ecran" variants={miscareEcran} initial="intra" animate="aici" exit="iese">
            <Plasa><curent.Ecran parametri={loc.parametri} /></Plasa>
          </motion.div>
        </AnimatePresence>
      </main>
      <footer className="subsol">
        <span>{cate(grinzi.length, 'grindă', 'grinzi')} în proiect</span>
        <span className="num">{grinzi.filter((g) => g.stare === 'ok' || g.stare === 'atentie').length} verificate</span>
        <span className="umplere" />
        <span>P 100-1/2013 · SR EN 1992-1-1</span>
        <span>versiunea {context.aplicatie.versiune}</span>
      </footer>
      <Notificari />
      <Confirmare />
      <Margini />
      <AnimatePresence>{paleta && <Paleta comenzi={comenzi} inchide={() => setPaleta(false)} />}</AnimatePresence>
    </div>
  );
}
