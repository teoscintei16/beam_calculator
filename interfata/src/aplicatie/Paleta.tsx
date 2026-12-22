import { useEffect, useMemo, useRef, useState } from 'react';
import { motion } from 'motion/react';
import { Search } from 'lucide-react';
import { faraDiacritice } from '@/comune/formatare';
import { tranzitie } from '@/comune/miscare';
import type { Comanda } from '@/comune/modul';

const MAXIM = 40;

/** Ctrl+K: orice grindă și orice comandă, dintr-un singur loc. */
export function Paleta({ comenzi, inchide }: { comenzi: readonly Comanda[]; inchide: () => void }) {
  const [text, setText] = useState('');
  const [ales, setAles] = useState(0);
  const lista = useRef<HTMLUListElement>(null);
  const gasite = useMemo(() => {
    const cuvinte = faraDiacritice(text).split(/\s+/).filter(Boolean);
    const potrivite = comenzi.filter((c) => {
      const t = faraDiacritice(`${c.titlu} ${c.detaliu ?? ''} ${c.grup}`);
      return cuvinte.every((x) => t.includes(x));
    });
    // întâi titlurile care încep cu textul: „b12” = grinda B12, nu raportul ei
    const incepe = (c: Comanda) => cuvinte.length > 0 && faraDiacritice(c.titlu).startsWith(cuvinte[0]);
    return [...potrivite.filter(incepe), ...potrivite.filter((c) => !incepe(c))].slice(0, MAXIM);
  }, [comenzi, text]);
  useEffect(() => {
    lista.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [ales]);
  const executa = (c: Comanda | undefined) => {
    if (!c) return;
    inchide();
    c.f();
  };
  return (
    <div className="paleta-fundal" onMouseDown={(e) => e.target === e.currentTarget && inchide()}>
      <motion.div className="paleta" role="dialog" aria-modal="true" aria-label="Caută grinzi și comenzi"
        initial={{ opacity: 0, y: -14, scale: 0.98 }} animate={{ opacity: 1, y: 0, scale: 1 }} transition={tranzitie(0.2)}>
        <label className="paleta-camp">
          <Search size={16} aria-hidden />
          <input autoFocus value={text} placeholder="Caută o grindă sau o comandă" aria-label="Caută" role="combobox" aria-expanded aria-controls="paleta-lista"
            aria-activedescendant={gasite[ales] ? `paleta-${gasite[ales].id}` : undefined}
            onChange={(e) => { setText(e.target.value); setAles(0); }}
            onKeyDown={(e) => {
              if (e.key === 'Escape' || (e.key === 'Tab')) { e.preventDefault(); inchide(); }
              else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                e.preventDefault();
                const n = gasite.length || 1;
                setAles((a) => (a + (e.key === 'ArrowDown' ? 1 : n - 1)) % n);
              } else if (e.key === 'Enter') executa(gasite[ales]);
            }} />
        </label>
        <ul id="paleta-lista" role="listbox" ref={lista}>
          {gasite.map((c, i) => (
            <li key={c.id} id={`paleta-${c.id}`} role="option" aria-selected={i === ales} onMouseMove={() => setAles(i)} onClick={() => executa(c)}>
              {i > 0 && gasite[i - 1].grup === c.grup ? <span /> : <small>{c.grup}</small>}
              <strong>{c.titlu}</strong>
              <em>{c.detaliu}</em>
              {c.tasta && <kbd>{c.tasta}</kbd>}
            </li>
          ))}
          {!gasite.length && <li className="nimic">Nimic pentru „{text}”.</li>}
        </ul>
      </motion.div>
    </div>
  );
}
