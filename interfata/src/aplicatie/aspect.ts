/** Aplică pe pagină setările de aspect. Desenul citește culorile din variabilele CSS. */
import { useEffect } from 'react';
import { type NivelAnimatii, seteazaNivelul } from '@/comune/miscare';

export function useAspect(valori: Record<string, unknown> | undefined) {
  useEffect(() => {
    if (!valori) return;
    const radacina = document.documentElement;
    const intunecat = window.matchMedia('(prefers-color-scheme: dark)');
    const tema = () => {
      const t = valori['aspect.tema'];
      radacina.dataset.tema = t === 'sistem' ? (intunecat.matches ? 'inchisa' : 'deschisa') : String(t);
    };
    tema();
    radacina.dataset.densitate = String(valori['aspect.densitate']);
    radacina.dataset.desen = valori['desen.color'] ? 'color' : 'gri';
    seteazaNivelul(valori['aspect.animatii'] as NivelAnimatii);
    for (const [cheie, variabila] of CULORI) {
      const c = String(valori[cheie] ?? '');
      // culorile implicite sunt alese pentru tema închisă; pe cea deschisă rămân cele din jetoane.css
      if (valori['desen.color'] && c && c !== IMPLICITE[cheie]) radacina.style.setProperty(variabila, c);
      else radacina.style.removeProperty(variabila);
    }
    intunecat.addEventListener('change', tema);
    return () => intunecat.removeEventListener('change', tema);
  }, [valori]);
}
const CULORI = [
  ['desen.culoare_armare', '--desen-armare'],
  ['desen.culoare_etrieri', '--desen-etrieri'],
] as const;
const IMPLICITE: Record<string, string> = { 'desen.culoare_armare': '#f09595', 'desen.culoare_etrieri': '#85b7eb' };
