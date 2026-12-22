/**
 * Așază etichetele grinzilor pe plan fără să se calce: încearcă locuri de-a lungul grinzii, de o parte și de alta,
 * întâi cu nume și raport, apoi numai cu raportul. Mărimile sunt în pixeli de pe ecran, deci depind de scară.
 */
import type { PlanEtaj } from '@/api/tipuri';
import { raport } from '@/comune/formatare';
import { type GrindaPlan, dupaUrgenta, inDesen, segmente, stareGrinda } from './date';

export interface Eticheta {
  cheie: string;
  /** Centrul textului, în unitățile planului; `parte` spune de ce parte a grinzii stă. */
  x: number;
  y: number;
  parte: 1 | -1;
  vertical: boolean;
  nume: string | null;
  raport: string | null;
}
type Cutie = readonly [number, number, number, number]; // x0, y0, x1, y1 în px

export const DEPARTARE = 9; // px, de la axa grinzii la centrul textului
const INALTIME = 13, LITERA = 6.1, GRINDA = 5;
const LOCURI = [0.5, 0.36, 0.64, 0.24, 0.76, 0.14, 0.86];

const semn = (g: GrindaPlan) => ({ nu: '✕ ', atentie: '△ ' })[stareGrinda(g) as string] ?? '';
const comun = (a: Cutie, b: Cutie) => Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));

export function asazaEtichete(grinzi: readonly GrindaPlan[], plan: PlanEtaj, k: number): Eticheta[] {
  const linii = grinzi.map((g) => ({ cheie: g.cheie, cutii: segmente(g, plan).map((s): Cutie => [
    Math.min(s.x1, s.x2) * k - GRINDA / 2, Math.min(s.y1, s.y2) * k - GRINDA / 2, Math.max(s.x1, s.x2) * k + GRINDA / 2, Math.max(s.y1, s.y2) * k + GRINDA / 2,
  ]) }));
  const puse: Cutie[] = [];
  // cele care cer atenție își aleg locul primele
  return [...grinzi].sort(dupaUrgenta).map((g) => {
    const [ax, ay] = inDesen(g.lant.a), [bx, by] = inDesen(g.lant.b);
    const vertical = Math.abs(by - ay) > Math.abs(bx - ax);
    const alte = linii.filter((x) => x.cheie !== g.cheie).flatMap((x) => x.cutii);
    const text = g.grinda?.raport != null ? semn(g) + raport(g.grinda.raport) : null;
    let ales: { e: Eticheta; cutie: Cutie; calcat: number } | null = null;
    for (const nume of text ? [g.lant.titlu, null] : [g.lant.titlu]) {
      const lung = ((nume?.length ?? 0) + (text?.length ?? 0) + (nume && text ? 1 : 0)) * LITERA;
      for (const parte of [1, -1] as const)
        for (const t of LOCURI) {
          const x = ax + (bx - ax) * t, y = ay + (by - ay) * t;
          const cx = x * k - (vertical ? parte * DEPARTARE : 0), cy = y * k - (vertical ? 0 : parte * DEPARTARE);
          const [dx, dy] = vertical ? [INALTIME / 2, lung / 2] : [lung / 2, INALTIME / 2];
          const cutie: Cutie = [cx - dx, cy - dy, cx + dx, cy + dy];
          const calcat = [...alte, ...puse].reduce((s, c) => s + comun(c, cutie), 0);
          if (!ales || calcat < ales.calcat - 1) ales = { e: { cheie: g.cheie, x, y, parte, vertical, nume, raport: text }, cutie, calcat };
          if (!calcat) break;
        }
      if (ales && !ales.calcat) break;
    }
    puse.push(ales!.cutie);
    return ales!.e;
  });
}
