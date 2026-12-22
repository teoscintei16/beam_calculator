import type { ModulInterfata } from '@/comune/modul';

const gasite = import.meta.glob<{ default: ModulInterfata }>('../module/*/modul.tsx', { eager: true });

/** Toate ecranele, în ordinea din bara de sus. */
export const MODULE: readonly ModulInterfata[] = Object.values(gasite)
  .map((x) => x.default)
  .sort((a, b) => a.ordine - b.ordine);

export const moduleActive = (stare: Record<string, boolean>) => MODULE.filter((m) => !m.modul || stare[m.modul] !== false);
