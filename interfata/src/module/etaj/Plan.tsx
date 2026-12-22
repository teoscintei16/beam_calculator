import { memo, useEffect, useMemo, useRef, useState } from 'react';
import { animate, motion } from 'motion/react';
import { Maximize, Minus, Plus } from 'lucide-react';
import type { PlanEtaj } from '@/api/tipuri';
import { clase } from '@/comune/clase';
import { raport } from '@/comune/formatare';
import { linie, tranzitie } from '@/comune/miscare';
import { Buton } from '@/comune/ui';
import { type Cadru, useVedere, type Vedere } from '@/comune/vedere';
import { cadrulPlanului, contur, type GrindaPlan, inDesen, segmente, stareGrinda } from './date';
import { asazaEtichete, type Eticheta } from './etichete';

interface Proprietati {
  plan: PlanEtaj;
  /** Propunerea rulează: grinzile pulsează. */
  lucreaza: boolean;
  grinzi: GrindaPlan[];
  aleasa: string | null;
  subCursor: string | null;
  /** Barele alese pe rând, în modul „Leagă bare”; null = modul obișnuit. */
  bareAlese: string[] | null;
  alege: (cheie: string | null) => void;
  arata: (cheie: string | null) => void;
  /** Cere deschiderea unei grinzi; planul se apropie de ea și abia apoi se trece la ecranul ei. */
  deschide: (g: GrindaPlan) => void;
  inDeschidere: GrindaPlan | null;
  deschisa: (g: GrindaPlan) => void;
  /** Cheia grinzii de la care ne întoarcem: planul pornește apropiat de ea. */
  revineDe: string | null;
  alegeBara: (nume: string) => void;
}

/** Planul etajului: pereți, stâlpi și grinzi. La schimbarea etajului se redesenează, de la structură la grinzi. */
export function Plan(p: Proprietati) {
  const { plan, grinzi, aleasa } = p;
  const [scara, setScara] = useState(0);
  const vedere = useVedere(cadrulPlanului(plan.limite), { margine: 48, laScara: setScara });
  const etichete = useMemo(() => (scara ? asazaEtichete(grinzi, plan, scara) : []), [grinzi, plan, scara]);
  const titluri = useMemo(() => new Map(grinzi.map((g) => [g.cheie, g.lant.titlu])), [grinzi]);
  const { incadreaza } = vedere;
  useEffect(() => incadreaza(undefined, false), [plan.etaj, incadreaza]);
  useTrecere(p, vedere);
  const tasta = (e: React.KeyboardEvent) => {
    if (e.key === '+' || e.key === '=') vedere.mareste(1.3);
    else if (e.key === '-') vedere.mareste(1 / 1.3);
    else if (e.key === '0') incadreaza();
    else return;
    e.preventDefault();
  };
  return (
    <div className={clase('plan', p.lucreaza && 'lucreaza')} onKeyDown={tasta}>
      <svg ref={vedere.svg} role="group" aria-label={`Planul etajului ${plan.etaj}`} onClick={() => !vedere.aTras() && p.alege(null)}>
        <g ref={vedere.continut} key={plan.etaj}>
          <Structura plan={plan} />
          {p.bareAlese !== null
            ? <BareDeAles plan={plan} alese={p.bareAlese} alege={(n) => !vedere.aTras() && p.alegeBara(n)} />
            : (
              <>
                {grinzi.map((g, i) => (
                  <GrindaPePlan key={g.cheie} g={g} plan={plan} i={i} activa={g.cheie === aleasa} subCursor={g.cheie === p.subCursor}
                    arata={p.arata} deschide={p.deschide} alege={(c) => !vedere.aTras() && p.alege(c)} />
                ))}
                {etichete.map((e) => <Nume key={e.cheie} e={e} titlu={titluri.get(e.cheie) ?? ''} evident={e.cheie === aleasa || e.cheie === p.subCursor} />)}
              </>
            )}
        </g>
      </svg>
      <div className="plan-unelte">
        <Buton mic pictograma={<Plus size={14} />} aria-label="Mărește" onClick={() => vedere.mareste(1.4)} />
        <Buton mic pictograma={<Minus size={14} />} aria-label="Micșorează" onClick={() => vedere.mareste(1 / 1.4)} />
        <Buton mic pictograma={<Maximize size={13} />} aria-label="Tot etajul" onClick={() => incadreaza()} />
        {aleasa && <Buton mic onClick={() => incadreaza(imprejur(grinzi.find((g) => g.cheie === aleasa), plan))}>La grinda aleasă</Buton>}
      </div>
    </div>
  );
}

/** Trecerea între plan și grindă: planul se apropie și se rotește până grinda ajunge orizontală, ca în schiță. */
function useTrecere({ inDeschidere, revineDe, grinzi, plan, deschisa }: Proprietati, { svg, incadreaza }: Vedere) {
  const date = useRef({ grinzi, plan, deschisa });
  useEffect(() => { date.current = { grinzi, plan, deschisa }; });
  useEffect(() => {
    if (!inDeschidere || !svg.current) return;
    incadreaza(imprejur(inDeschidere, date.current.plan));
    const miscare = animate(svg.current, { rotate: unghi(inDeschidere), opacity: 0.25 }, tranzitie(0.42));
    let anulat = false;
    void miscare.then(() => !anulat && date.current.deschisa(inDeschidere));
    return () => {
      anulat = true;
      miscare.stop();
    };
  }, [inDeschidere, incadreaza, svg]);
  useEffect(() => {
    const g = date.current.grinzi.find((x) => x.cheie === revineDe);
    if (!g || !svg.current) return;
    incadreaza(imprejur(g, date.current.plan), false);
    incadreaza();
    animate(svg.current, { rotate: [unghi(g), 0] }, tranzitie(0.42));
  }, [revineDe, incadreaza, svg]);
}

/** Rotirea care aduce grinda la orizontală, pe drumul cel mai scurt (−90…90°). */
function unghi(g: GrindaPlan) {
  const [ax, ay] = inDesen(g.lant.a), [bx, by] = inDesen(g.lant.b);
  const u = (-Math.atan2(by - ay, bx - ax) * 180) / Math.PI;
  return u > 90 ? u - 180 : u < -90 ? u + 180 : u;
}

function imprejur(g: GrindaPlan | undefined, plan: PlanEtaj): Cadru | undefined {
  if (!g) return undefined;
  const s = segmente(g, plan), xs = s.flatMap((x) => [x.x1, x.x2]), ys = s.flatMap((x) => [x.y1, x.y2]);
  const [x, y] = [Math.min(...xs) - 3, Math.min(...ys) - 3];
  return [x, y, Math.max(...xs) + 3 - x, Math.max(...ys) + 3 - y];
}

const Structura = memo(function Structura({ plan }: { plan: PlanEtaj }) {
  return (
    <g className="structura" aria-hidden>
      {plan.pereti.map((x, i) => <polygon key={i} className="perete" points={contur(x)} />)}
      {plan.stalpi.map((x, i) => <polygon key={i} className="stalp" points={contur(x)} />)}
      {plan.bare.filter((b) => b.ignorata).map((b) => {
        const [x1, y1] = inDesen(b.a), [x2, y2] = inDesen(b.b);
        return <line key={b.nume} className="ignorata" {...{ x1, y1, x2, y2 }} />;
      })}
    </g>
  );
});

const SEMNE = { ok: 'verificată', atentie: 'cu atenționări', nu: 'nu trece', necalculata: 'necalculată', neimportata: 'neimportată' };

const GrindaPePlan = memo(function GrindaPePlan({ g, plan, i, activa, subCursor, alege, arata, deschide }: {
  g: GrindaPlan; plan: PlanEtaj; i: number; activa: boolean; subCursor: boolean;
  alege: (cheie: string) => void; arata: (cheie: string | null) => void; deschide: (g: GrindaPlan) => void;
}) {
  const s = segmente(g, plan), stare = stareGrinda(g), text = textRaport(g);
  return (
    <g className={clase('grinda', stare, activa && 'activa', subCursor && 'sub-cursor')} role="button" tabIndex={0}
      aria-label={`${g.lant.titlu}, ${SEMNE[stare]}${text ? `, raport ${text}` : ''}`} aria-pressed={activa}
      onClick={(e) => { e.stopPropagation(); alege(g.cheie); }} onDoubleClick={() => deschide(g)}
      onKeyDown={(e) => { if (e.key === 'Enter') deschide(g); else if (e.key === ' ') { e.preventDefault(); alege(g.cheie); } }}
      onPointerEnter={() => arata(g.cheie)} onPointerLeave={() => arata(null)} onFocus={() => arata(g.cheie)} onBlur={() => arata(null)}>
      {s.map((x, j) => <line key={`t${j}`} className="tinta" {...x} />)}
      {s.map((x, j) => <motion.line key={j} className="linie" {...x} variants={linie} initial="intra" animate="aici" custom={0.12 + Math.min(i, 40) * 0.014} />)}
    </g>
  );
});

const textRaport = (g: GrindaPlan) => (g.grinda?.raport != null ? raport(g.grinda.raport) : null);

/** Numele și raportul, într-un strat deasupra tuturor liniilor. Cititorul de ecran le are deja pe grindă. */
const Nume = memo(function Nume({ e, titlu, evident }: { e: Eticheta; titlu: string; evident: boolean }) {
  const nume = evident ? titlu : e.nume; // grinda ascultată își arată numele chiar dacă nu a încăput
  return (
    <text x={e.x} y={e.y} className={clase('nume', e.vertical && 'vertical', evident && 'evident')} style={{ '--parte': e.parte } as React.CSSProperties} aria-hidden>
      {nume && <tspan>{nume}</tspan>}
      {e.raport && <tspan className="raport" dx={nume ? '0.6em' : 0}>{e.raport}</tspan>}
    </text>
  );
});

function BareDeAles({ plan, alese, alege }: { plan: PlanEtaj; alese: string[]; alege: (nume: string) => void }) {
  return plan.bare.filter((b) => !b.ignorata).map((b) => {
    const [x1, y1] = inDesen(b.a), [x2, y2] = inDesen(b.b), activa = alese.includes(b.nume);
    return (
      <g key={b.nume} className={clase('grinda', 'de-ales', activa && 'activa')} role="checkbox" aria-checked={activa} tabIndex={0} aria-label={`Bara ${b.eticheta}`}
        onClick={(e) => { e.stopPropagation(); alege(b.nume); }} onKeyDown={(e) => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); alege(b.nume); } }}>
        <line className="tinta" {...{ x1, y1, x2, y2 }} />
        <line className="linie" {...{ x1, y1, x2, y2 }} />
        <text x={(x1 + x2) / 2} y={(y1 + y2) / 2} className="nume"><tspan>{b.eticheta}</tspan></text>
      </g>
    );
  });
}
