/** Acțiunile proiectului, folosite din bara de sus, din Start și din paletă. */
import { apeleaza } from '@/api/punte';
import { cate } from '@/comune/formatare';
import { mergiLa } from '@/comune/navigare';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import { confirma } from '@/comune/confirmare';

async function poateInlocui() {
  const p = await apeleaza('proiect.stare', {});
  if (!p.modificat) return true;
  const raspuns = await confirma({
    titlu: 'Salvezi modificările?',
    text: `„${p.nume}” are modificări nesalvate.`,
    da: 'Salvează',
    alternativ: 'Nu salva',
  });
  if (raspuns === 'da') return salveaza();
  return raspuns === 'alternativ';
}

export async function salveaza(caNou = false): Promise<boolean> {
  try {
    const r = await apeleaza('proiect.salveaza', { ca_nou: caNou });
    if (r) anunta(`Salvat: ${r}`);
    return r !== null;
  } catch (e) {
    anuntaEroarea(e);
    return false;
  }
}
export async function deschide(cale: string | null = null) {
  try {
    if (!(await poateInlocui())) return;
    const p = await apeleaza('proiect.deschide', { cale });
    if (!p) return;
    anunta(`${p.nume}: ${cate(p.grinzi.length, 'grindă', 'grinzi')}`);
    mergiLa('etaj');
  } catch (e) {
    anuntaEroarea(e);
  }
}
export async function proiectNou() {
  try {
    if (!(await poateInlocui())) return;
    await apeleaza('proiect.nou', {});
    mergiLa('etaj');
  } catch (e) {
    anuntaEroarea(e);
  }
}
export async function anuleaza() {
  const ce = await apeleaza('proiect.anuleaza', {});
  if (ce) anunta(`Anulat: ${ce}`, { actiune: { text: 'Refă', f: () => void refa() } });
}
export async function refa() {
  const ce = await apeleaza('proiect.refa', {});
  if (ce) anunta(`Refăcut: ${ce}`);
}
