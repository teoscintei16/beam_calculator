import { motion } from 'motion/react';
import { ARC, useNivelAnimatii } from '../miscare';

/** Pornit / oprit. `eticheta` e numele citit de cititoarele de ecran. */
export function Comutator({ activ, schimba, eticheta, dezactivat }: {
  activ: boolean;
  schimba: (activ: boolean) => void;
  eticheta: string;
  dezactivat?: boolean;
}) {
  const nivel = useNivelAnimatii();
  return (
    <button type="button" role="switch" aria-checked={activ} aria-label={eticheta} disabled={dezactivat} className="ui-switch" onClick={() => schimba(!activ)}>
      <motion.i layout transition={nivel === 'complete' ? ARC : { duration: 0 }} />
    </button>
  );
}
