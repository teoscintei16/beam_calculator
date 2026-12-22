/** Acțiunile ecranului: importul (cu confirmarea înlocuirilor), recitirea, ștergerea, calculul și legarea barelor. */
import { useCallback, useState } from 'react';
import { useLucrare } from '@/api/folosire';
import { apeleaza, EroarePunte } from '@/api/punte';
import { anuleaza } from '@/comune/actiuniProiect';
import { confirma } from '@/comune/confirmare';
import { cate } from '@/comune/formatare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import type { CerereImport } from './Import';
import { type GrindaPlan, grinziSchimbate, type RezumatRecitire } from './date';

export function useImport(etaj: string) {
  const { porneste, ruleaza } = useLucrare('etabs.importa');
  const importa = useCallback(async (grinzi: GrindaPlan[], c: CerereImport) => {
    const lanturi = grinzi.map((g) => ({ id: g.lant.id, etaj }));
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

export function useRecitire() {
  const { porneste, ruleaza } = useLucrare('etabs.reciteste');
  const [rezumat, setRezumat] = useState<RezumatRecitire | null>(null);
  /** Fără `ids`: toate grinzile din ETABS ale proiectului. */
  const reciteste = async (ids?: string[]) => {
    try {
      const inainte = (await apeleaza('proiect.stare', {})).grinzi;
      const alese = ids ?? inainte.filter((g) => g.sursa === 'etabs').map((g) => g.id);
      if (!alese.length) return anunta('Proiectul nu are grinzi citite din ETABS.');
      const r = await porneste({ ids: alese });
      if (!r) return;
      const dupa = (await apeleaza('proiect.stare', {})).grinzi;
      setRezumat({
        citite: r.inlocuite,
        manuale: r.sarite,
        erori: r.erori,
        schimbate: grinziSchimbate(inainte, dupa),
      });
    } catch (e) {
      anuntaEroarea(e);
    }
  };
  return { reciteste, ruleaza, rezumat, inchide: () => setRezumat(null) };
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
