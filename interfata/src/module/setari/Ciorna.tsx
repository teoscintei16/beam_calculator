/** Câmpuri care se trimit la Enter sau la ieșire, nu la fiecare tastă. */
import { useEffect, useRef, useState } from 'react';

interface Proprietati {
  text: string;
  /** Întoarce un mesaj dacă textul nu poate fi trimis. */
  trimite: (text: string) => string | null | void | Promise<unknown>;
  eticheta: string;
  numeric?: { minim?: number | null; maxim?: number | null; pas?: number | null };
}

export function CampText({ text, trimite, eticheta, numeric }: Proprietati) {
  const [ciorna, setCiorna] = useState(text);
  const [eroare, setEroare] = useState<string | null>(null);
  const atins = useRef(false);
  useEffect(() => {
    setCiorna(text);
    atins.current = false;
  }, [text]);
  const gata = async () => {
    if (!atins.current || ciorna === text) return;
    atins.current = false;
    const rezultat = trimite(ciorna);
    if (typeof rezultat === 'string') {
      setEroare(rezultat);
      return;
    }
    // o valoare refuzată de program nu rămâne în câmp ca și cum ar fi salvată
    if ((await rezultat) === null) setCiorna(text);
  };
  return (
    <span className="setari-camp-text">
      <input
        className="ui-input"
        type={numeric ? 'number' : 'text'}
        min={numeric?.minim ?? undefined}
        max={numeric?.maxim ?? undefined}
        step={numeric?.pas ?? (numeric ? 'any' : undefined)}
        value={ciorna}
        aria-label={eticheta}
        aria-invalid={!!eroare}
        onChange={(e) => {
          atins.current = true;
          setEroare(null);
          setCiorna(e.target.value);
        }}
        onBlur={() => void gata()}
        onKeyDown={(e) => {
          if (e.key === 'Enter') void gata();
          if (e.key === 'Escape') {
            atins.current = false;
            setEroare(null);
            setCiorna(text);
          }
        }}
      />
      {eroare && <small role="alert">{eroare}</small>}
    </span>
  );
}

/** Selectorul de culoare trimite o singură dată, când se închide (evenimentul nativ `change`). */
export function CampCuloare({
  valoare,
  trimite,
  eticheta,
}: {
  valoare: string;
  trimite: (v: string) => void;
  eticheta: string;
}) {
  const nod = useRef<HTMLInputElement>(null);
  const laSchimbare = useRef(trimite);
  useEffect(() => {
    laSchimbare.current = trimite;
  });
  useEffect(() => {
    const camp = nod.current!;
    camp.value = valoare;
    const schimbat = () => laSchimbare.current(camp.value);
    camp.addEventListener('change', schimbat);
    return () => camp.removeEventListener('change', schimbat);
  }, [valoare]);
  return (
    <input ref={nod} type="color" className="setari-culoare" defaultValue={valoare} aria-label={eticheta} />
  );
}
