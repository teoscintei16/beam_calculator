/** Ce apare peste ecran: confirmări, notificări și lucrările în curs. */
import { AnimatePresence, motion } from 'motion/react';
import { Loader, Square, X } from 'lucide-react';
import { useLucrari } from '@/api/lucrari';
import { apeleaza } from '@/api/punte';
import { useIntrebare } from '@/comune/confirmare';
import { tranzitie } from '@/comune/miscare';
import { inchideNotificarea, useNotificari } from '@/comune/notificari';
import { Buton, Dialog } from '@/comune/ui';

export function Confirmare() {
  const i = useIntrebare();
  if (!i) return null;
  return (
    <Dialog
      titlu={i.titlu}
      inchide={() => i.raspunde(null)}
      subsol={
        <>
          <Buton fel="discret" onClick={() => i.raspunde(null)}>Renunță</Buton>
          {i.alternativ && <Buton onClick={() => i.raspunde('alternativ')}>{i.alternativ}</Buton>}
          <Buton fel="principal" data-focus onClick={() => i.raspunde('da')}>{i.da}</Buton>
        </>
      }
    >
      <p>{i.text}</p>
      {i.lista && <ul>{i.lista.slice(0, 12).map((x) => <li key={x}>{x}</li>)}{i.lista.length > 12 && <li>și încă {i.lista.length - 12}</li>}</ul>}
    </Dialog>
  );
}

export function Notificari() {
  const lista = useNotificari();
  return (
    <div className="notificari" aria-live="polite">
      <AnimatePresence>
        {lista.map((n) => (
          <motion.div key={n.id} layout className={`notificare ${n.fel}`} role={n.fel === 'eroare' ? 'alert' : undefined}
            initial={{ opacity: 0, y: 16, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, scale: 0.97 }} transition={tranzitie(0.24)}>
            <span>{n.text}</span>
            {n.actiune && <Buton mic onClick={() => { n.actiune!.f(); inchideNotificarea(n.id); }}>{n.actiune.text}</Buton>}
            <Buton mic fel="discret" pictograma={<X size={13} />} aria-label="Închide mesajul" onClick={() => inchideNotificarea(n.id)} />
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}

/** Lucrările din fundal: progres real, oprire. Programul rămâne folosibil între timp. */
export function LucrariActive() {
  const active = [...useLucrari().values()].filter((l) => l.stare === 'ruleaza');
  return (
    <AnimatePresence>
      {active.map((l) => (
        <motion.div key={l.id} className="lucrare" initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={tranzitie(0.22)}>
          <Loader size={14} className="se-invarte" aria-hidden />
          <span className="lucrare-text">{l.text || 'Se lucrează'}</span>
          <progress max={l.n || 1} value={l.n ? l.k : undefined} aria-label={l.text || 'Progres'} />
          {l.n > 1 && <span className="num">{l.k} / {l.n}</span>}
          <Buton mic fel="discret" pictograma={<Square size={11} />} onClick={() => void apeleaza('lucrari.opreste', { id: l.id })}>Oprește</Buton>
        </motion.div>
      ))}
    </AnimatePresence>
  );
}
