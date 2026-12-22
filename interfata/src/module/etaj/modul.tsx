import { Building2 } from 'lucide-react';
import { definesteModul } from '@/comune/modul';
import { locCurent, mergiLa } from '@/comune/navigare';
import { anunta } from '@/comune/notificari';
import { calculeazaTot, recitesteGrinda, sterge } from './actiuni';
import { cereEtaj } from './cereri';
import { EcranEtaj } from './EcranEtaj';

export default definesteModul({
  cheie: 'etaj', titlu: 'Etaj', pictograma: Building2, ordine: 20, Ecran: EcranEtaj,
  comenzi: ({ proiect, aplicatie }) => {
    const grinzi = proiect.grinzi.length > 0;
    const comanda = (id: string, titlu: string, f: () => void, tasta?: string) => ({ id, titlu, grup: 'Grinzi și etaje', f, tasta });
    return [
      ...proiect.etaje.map((e) => ({ id: `etaj-${e}`, titlu: `Etajul ${e}`, grup: 'Etaje', f: () => mergiLa('etaj', { etaj: e }) })),
      comanda('grinda-noua', 'Grindă nouă, introdusă manual', () => cereEtaj('grinda-noua'), 'Ctrl+M'),
      comanda('bare-ignorate', 'Bare ignorate', () => cereEtaj('ignorate')),
      ...(grinzi ? [
        comanda('schite-etaj', 'Exportă schițele etajului (PDF)', () => cereEtaj('exporta-etaj')),
        comanda('schite-tot', 'Exportă schițele proiectului (PDF)', () => cereEtaj('exporta-tot')),
        comanda('calculeaza-tot', 'Calculează toate grinzile', () => void calculeazaTot(), 'Shift+F5'),
        comanda('sterge-grinda', 'Șterge din proiect grinda deschisă', () => cuDeschisa(proiect.grinzi, (g) => {
          mergiLa('grinda');
          void sterge(g.id, g.titlu);
        })),
      ] : []),
      ...(grinzi && aplicatie.module.propunere_tot ? [comanda('propune-tot', 'Propune și calculează tot proiectul', () => cereEtaj('propune-tot'))] : []),
      ...(aplicatie.etabs.conectat && proiect.grinzi.some((g) => g.sursa === 'etabs')
        ? [
          comanda('reciteste', 'Recitește din ETABS grinzile proiectului', () => cereEtaj('reciteste-tot')),
          comanda('reciteste-grinda', 'Recitește din ETABS grinda deschisă', () => cuDeschisa(proiect.grinzi, (g) => void recitesteGrinda(g.id, g.titlu))),
        ] : []),
    ];
  },
});

type Deschisa = { id: string; titlu: string };

/** Cheamă `f` cu grinda de pe ecranul Grinda (fără `id` în adresă, prima din proiect). */
function cuDeschisa(grinzi: Deschisa[], f: (g: Deschisa) => void) {
  const { ecran, parametri } = locCurent();
  const g = ecran !== 'grinda' ? undefined : grinzi.find((x) => x.id === (parametri.id ?? grinzi[0].id));
  if (!g) return anunta('Deschide întâi grinda.');
  f(g);
}
