/** Acțiunile din paletă ale setărilor. */
import { apeleaza } from '@/api/punte';
import type { Loc } from '@/comune/navigare';
import { anunta, anuntaEroarea } from '@/comune/notificari';

export async function comutaTema() {
  const valoare = document.documentElement.dataset.tema === 'deschisa' ? 'inchisa' : 'deschisa';
  try {
    await apeleaza('setari.seteaza', { cheie: 'aspect.tema', valoare });
  } catch (e) {
    anuntaEroarea(e);
  }
}

/** Grinda de pe ecranul Grinda (fără `id` în adresă, prima din proiect). */
export async function materialeImplicite({ ecran, parametri }: Loc, grinzi: { id: string; titlu: string }[]) {
  const g = ecran !== 'grinda' ? undefined : grinzi.find((x) => x.id === (parametri.id ?? grinzi[0]?.id));
  if (!g) return anunta('Deschide întâi grinda ale cărei materiale le vrei.');
  try {
    const ce = await apeleaza('setari.materiale_implicite', { id: g.id });
    anunta(`Materiale implicite pentru grinzile noi, după ${g.titlu}: ${ce}`);
  } catch (e) {
    anuntaEroarea(e);
  }
}
