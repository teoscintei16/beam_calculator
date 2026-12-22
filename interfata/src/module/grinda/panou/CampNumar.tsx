import { type ReactNode, useEffect, useState } from 'react';
import { clase } from '@/comune/clase';

/** Citește un număr scris cu punct sau virgulă; null = nu e număr. */
export function citesteNumar(text: string): number | null {
  const t = text.trim().replace(',', '.');
  return t !== '' && Number.isFinite(Number(t)) ? Number(t) : null;
}

/**
 * Câmp numeric cu unitate. Se aplică la Enter sau la părăsirea câmpului; Escape revine la valoarea veche.
 * `sursa`: valoarea e citită din ETABS (textul spune de unde); după ce o scrii, e „introdusă”.
 */
export function CampNumar({ eticheta, unitate, valoare, gol, sursa, scrie, ajutor }: {
  eticheta: ReactNode;
  unitate?: string;
  valoare: number | null;
  /** Textul câmpului gol, dacă golirea are sens („automat”); fără el, golul se refuză. */
  gol?: string;
  sursa?: string;
  ajutor?: string;
  scrie: (v: number | null) => void;
}) {
  const arata = valoare === null ? '' : String(Math.round(valoare * 1000) / 1000);
  const [text, setText] = useState(arata);
  useEffect(() => setText(arata), [arata]);
  const v = citesteNumar(text);
  const gresit = v === null && !(text.trim() === '' && gol !== undefined);
  const aplica = () => {
    if (text === arata) return;
    if (gresit) setText(arata);
    else scrie(v);
  };
  return (
    <label className="camp-numar" title={sursa ?? ajutor}>
      <span>{eticheta}</span>
      <span className={clase('valoare', gresit && 'gresit')}>
        <input inputMode="decimal" value={text} placeholder={gol} aria-invalid={gresit || undefined}
          onChange={(e) => setText(e.target.value)} onBlur={aplica} onFocus={(e) => e.target.select()}
          onKeyDown={(e) => {
            if (e.key === 'Enter') aplica();
            else if (e.key === 'Escape') { e.stopPropagation(); setText(arata); }
          }} />
        {unitate && <em>{unitate}</em>}
      </span>
      {sursa !== undefined && <small className="sursa">{sursa ? 'ETABS' : 'introdus'}</small>}
    </label>
  );
}
