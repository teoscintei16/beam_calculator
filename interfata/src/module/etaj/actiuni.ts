/** Acțiunile ecranului: importul (cu confirmarea înlocuirilor), recitirea, ștergerea, calculul și legarea barelor. */
import { useCallback, useState } from 'react';
import { ruleazaLucrarea, useLucrare } from '@/api/folosire';
import { apeleaza, type Cere, EroarePunte } from '@/api/punte';
import { anuleaza } from '@/comune/actiuniProiect';
import { confirma } from '@/comune/confirmare';
import { type FormatSchita } from '@/comune/export';
import { cate, raport } from '@/comune/formatare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import type { CerereImport } from './Import';
import { type GrindaPlan, grinziSchimbate, type RezumatRecitire } from './date';

export function useImport(etaj: string) {
  const { porneste, ruleaza } = useLucrare('etabs.importa');
  const importa = useCallback(async (grinzi: GrindaPlan[], c: CerereImport) => {
    const lanturi = c.toate ? null : grinzi.map((g) => ({ id: g.lant.id, etaj }));
    const citeste = async (inlocuieste: boolean) => porneste({ lanturi, ductilitate: c.ductilitate, inlocuieste });
    try {
      await apeleaza('etabs.combinatii', { seismica: c.seismica, gravitationala: c.gravitationala });
      let r;
      try {
        r = await citeste(false);
      } catch (e) {
        if (!(e instanceof EroarePunte) || e.cod !== 'inlocuire') throw e;
        const lista = Object.values(e.detalii).find(Array.isArray)?.map(String) ?? [];
        const da = await confirma({ titlu: 'Înlocuiești grinzile existente?', text: 'Armarea introdusă în ele se pierde. Poți reveni cu Ctrl+Z.', lista, da: 'Înlocuiește' });
        if (da !== 'da') return;
        r = await citeste(true);
      }
      if (!r) return;
      anunta(`${cate(r.adaugate, 'grindă importată', 'grinzi importate')}${r.sarite ? `, ${r.sarite} erau deja în proiect` : ''}`);
      if (r.erori.length) anunta(`${cate(r.erori.length, 'grindă nu s-a citit', 'grinzi nu s-au citit')}: ${r.erori[0]}`, { fel: 'eroare' });
    } catch (e) {
      anuntaEroarea(e);
    }
  }, [etaj, porneste]);
  return { importa, ruleaza };
}

export async function leaga(bare: string[]) {
  try {
    const lant = await apeleaza('etaj.compune', { bare });
    if (lant.fortat) {
      const da = await confirma({ titlu: 'Legi bare care nu sunt continue?', text: 'Verificările tratează barele ca pe o singură grindă.', lista: lant.avertizari, da: 'Leagă totuși' });
      if (da !== 'da') return false;
    }
    await apeleaza('etaj.leaga', { bare });
    anunta(`${lant.titlu}: legate pe toate etajele cu aceste bare`);
    return true;
  } catch (e) {
    anuntaEroarea(e);
    return false;
  }
}
export async function dezleaga(titlu: string) {
  try {
    await apeleaza('etaj.dezleaga', { etichete: titlu.split(' + ') });
  } catch (e) {
    anuntaEroarea(e);
  }
}

/** Recitește grinzile date (fără listă: toate cele din ETABS) și spune ce s-a schimbat; `null` = oprită. */
async function reciteste(porneste: typeof pornesteRecitirea, ids?: string[]): Promise<RezumatRecitire | null> {
  const inainte = (await apeleaza('proiect.stare', {})).grinzi;
  const r = await porneste({ ids: ids ?? inainte.filter((g) => g.sursa === 'etabs').map((g) => g.id) });
  if (!r) return null;
  const dupa = (await apeleaza('proiect.stare', {})).grinzi;
  return { citite: r.inlocuite, manuale: r.sarite, erori: r.erori, schimbate: grinziSchimbate(inainte, dupa) };
}
const pornesteRecitirea = (date: Cere<'etabs.reciteste'>) => ruleazaLucrarea('etabs.reciteste', date);

export function useRecitire() {
  const { porneste, ruleaza } = useLucrare('etabs.reciteste');
  const [rezumat, setRezumat] = useState<RezumatRecitire | null>(null);
  const recitesteGrinzi = async (ids?: string[]) => {
    try {
      setRezumat(await reciteste(porneste, ids));
    } catch (e) {
      anuntaEroarea(e);
    }
  };
  return { reciteste: recitesteGrinzi, ruleaza, rezumat, inchide: () => setRezumat(null) };
}

/** Recitirea unei singure grinzi, din ecranul ei: rezultatul încape într-o notificare. */
export async function recitesteGrinda(id: string, titlu: string) {
  try {
    const r = await reciteste(pornesteRecitirea, [id]);
    if (!r) return;
    if (r.erori.length) return anunta(r.erori[0], { fel: 'eroare' });
    const s = r.schimbate.find((g) => g.id === id);
    const ce = !s ? 'aceleași rezultate' : [`raport ${raport(s.inainte.raport)} → ${raport(s.dupa.raport)}`, s.geometrie && 'geometria s-a schimbat'].filter(Boolean).join(', ');
    anunta(`${titlu}: recitită din ETABS, ${ce}`);
  } catch (e) {
    anuntaEroarea(e);
  }
}

export async function sterge(id: string, titlu: string) {
  try {
    await apeleaza('grinda.sterge', { ids: [id] });
    anunta(`${titlu}: ștearsă din proiect`, { actiune: { text: 'Anulează', f: () => void anuleaza() } });
  } catch (e) {
    anuntaEroarea(e);
  }
}

export async function calculeazaTot() {
  try {
    const grinzi = await apeleaza('grinda.calculeaza', {});
    const nu = grinzi.filter((g) => g.stare === 'nu').length;
    anunta(`Calculate: ${cate(grinzi.length, 'grindă', 'grinzi')}${nu ? `, ${nu} nu trec` : ''}`);
  } catch (e) {
    anuntaEroarea(e);
  }
}

/** Schițele etajului (`etaj`) sau ale tot proiectului (`null`): un PDF cu o pagină pe grindă, ori un folder. */
export function useExportSchite() {
  const { porneste } = useLucrare('grinda.exporta_desene');
  return useCallback(async (format: FormatSchita, etaj: string | null) => {
    try {
      const r = await porneste({ format, etaj });
      if (!r) return;
      anunta(`Schițe exportate (${cate(r.grinzi, 'grindă', 'grinzi')}): ${r.cale.split(/[\\/]/).pop()}`);
      if (r.nedesenate.length) anunta(`Fără schiță: ${r.nedesenate.join(', ')}`, { fel: 'eroare' });
    } catch (e) {
      anuntaEroarea(e);
    }
  }, [porneste]);
}
