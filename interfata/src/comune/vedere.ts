/**
 * Zoom și deplasare pe un desen SVG: rotița mărește spre cursor, tragerea mută, `incadreaza` revine animat.
 * Transformarea se scrie direct pe nod, fără redesenare React; `--k` e scara, pentru texte cu mărime constantă
 * pe ecran: `font-size: calc(12px / var(--k))`.
 */
import { type RefObject, useCallback, useEffect, useRef } from 'react';
import { animate } from 'motion/react';
import { tranzitie } from './miscare';

/** x, y, lățime, înălțime în unitățile desenului. */
export type Cadru = readonly [number, number, number, number];
interface Pozitie {
  k: number;
  x: number;
  y: number;
}
const PRAG_TRAGERE = 4; // px: sub atât e clic, nu deplasare

export interface Vedere {
  svg: RefObject<SVGSVGElement | null>;
  continut: RefObject<SVGGElement | null>;
  incadreaza: (cadru?: Cadru, animat?: boolean) => void;
  mareste: (factor: number) => void;
  /** Adevărat imediat după o tragere: clicul care urmează nu e o alegere. */
  aTras: () => boolean;
}

export function useVedere(limite: Cadru, { margine = 32, maxim = 40, laScara }: { margine?: number; maxim?: number; laScara?: (k: number) => void } = {}): Vedere {
  const svg = useRef<SVGSVGElement>(null);
  const continut = useRef<SVGGElement>(null);
  const pozitie = useRef<Pozitie>({ k: 1, x: 0, y: 0 });
  const potrivita = useRef<Pozitie>({ k: 1, x: 0, y: 0 });
  const tras = useRef(false);
  const miscare = useRef<{ stop: () => void } | null>(null);
  const mutata = useRef(false);
  const anunta = useRef({ laScara, k: 0 });
  useEffect(() => { anunta.current.laScara = laScara; });

  const scrie = useCallback((p: Pozitie) => {
    pozitie.current = p;
    // ce depinde de scară (așezarea etichetelor) se reface în trepte de 12 %, nu la fiecare cadru
    const a = anunta.current;
    if (a.laScara && Math.abs(Math.log(p.k / (a.k || 1e-9))) > 0.12) a.laScara((a.k = p.k));
    continut.current?.setAttribute('transform', `translate(${p.x} ${p.y}) scale(${p.k})`);
    svg.current?.style.setProperty('--k', String(p.k));
  }, []);
  const muta = useCallback((spre: Pozitie, animat: boolean) => {
    miscare.current?.stop();
    const dela = pozitie.current;
    const t = tranzitie(0.42);
    if (!animat || !t.duration) return scrie(spre);
    miscare.current = animate(0, 1, {
      ...t,
      onUpdate: (u) => scrie({ k: dela.k + (spre.k - dela.k) * u, x: dela.x + (spre.x - dela.x) * u, y: dela.y + (spre.y - dela.y) * u }),
    });
  }, [scrie]);
  const [lx, ly, ll, lh] = limite;
  const potriveste = useCallback((c: Cadru): Pozitie | null => {
    const r = svg.current?.getBoundingClientRect();
    if (!r?.width || !r.height) return null;
    const k = Math.max(1e-6, Math.min((r.width - 2 * margine) / Math.max(c[2], 1e-6), (r.height - 2 * margine) / Math.max(c[3], 1e-6)));
    return { k, x: r.width / 2 - k * (c[0] + c[2] / 2), y: r.height / 2 - k * (c[1] + c[3] / 2) };
  }, [margine]);
  const incadreaza = useCallback((c?: Cadru, animat = true) => {
    const p = potriveste(c ?? [lx, ly, ll, lh]);
    if (!p) return;
    if (!c) {
      potrivita.current = p;
      mutata.current = false;
    } else mutata.current = true;
    muta(p, animat);
  }, [potriveste, muta, lx, ly, ll, lh]);
  const spre = useCallback((factor: number, cx: number, cy: number, animat: boolean) => {
    const p = pozitie.current;
    const k = Math.min(potrivita.current.k * maxim, Math.max(potrivita.current.k * 0.5, p.k * factor));
    const f = k / p.k;
    mutata.current = true;
    muta({ k, x: cx - (cx - p.x) * f, y: cy - (cy - p.y) * f }, animat);
  }, [muta, maxim]);
  const mareste = useCallback((factor: number) => {
    const r = svg.current?.getBoundingClientRect();
    if (r) spre(factor, r.width / 2, r.height / 2, true);
  }, [spre]);

  useEffect(() => {
    const nod = svg.current;
    if (!nod) return;
    incadreaza(undefined, false);
    const marime = new ResizeObserver(() => {
      if (!mutata.current) incadreaza(undefined, false);
    });
    marime.observe(nod);
    const rotita = (e: WheelEvent) => {
      e.preventDefault();
      const r = nod.getBoundingClientRect();
      spre(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0016)), e.clientX - r.left, e.clientY - r.top, false);
    };
    let start: { x: number; y: number; p: Pozitie } | null = null;
    const apasa = (e: PointerEvent) => {
      if (e.button > 1) return;
      tras.current = false;
      start = { x: e.clientX, y: e.clientY, p: pozitie.current };
    };
    const misca = (e: PointerEvent) => {
      if (!start) return;
      const dx = e.clientX - start.x, dy = e.clientY - start.y;
      if (!tras.current) {
        if (Math.hypot(dx, dy) < PRAG_TRAGERE) return;
        tras.current = true;
        miscare.current?.stop();
        nod.setPointerCapture(e.pointerId);
      }
      mutata.current = true;
      scrie({ ...start.p, x: start.p.x + dx, y: start.p.y + dy });
    };
    const lasa = () => {
      start = null;
    };
    nod.addEventListener('wheel', rotita, { passive: false });
    nod.addEventListener('pointerdown', apasa);
    nod.addEventListener('pointermove', misca);
    window.addEventListener('pointerup', lasa);
    window.addEventListener('pointercancel', lasa);
    return () => {
      marime.disconnect();
      miscare.current?.stop();
      nod.removeEventListener('wheel', rotita);
      nod.removeEventListener('pointerdown', apasa);
      nod.removeEventListener('pointermove', misca);
      window.removeEventListener('pointerup', lasa);
      window.removeEventListener('pointercancel', lasa);
    };
  }, [incadreaza, spre, scrie]);

  const aTras = useCallback(() => tras.current, []);
  return { svg, continut, incadreaza, mareste, aTras };
}
