/** Bifele unei liste: implicit toate, cu excepția celor scoase. */
import { useState } from 'react';

export function useAlegere<T>(chei: readonly T[]) {
  const [fara, setFara] = useState<ReadonlySet<T>>(new Set());
  return {
    alese: chei.filter((c) => !fara.has(c)),
    este: (c: T) => !fara.has(c),
    comuta: (c: T) => {
      const nou = new Set(fara);
      if (!nou.delete(c)) nou.add(c);
      setFara(nou);
    },
    toate: () => setFara(new Set()),
    niciuna: () => setFara(new Set(chei)),
  };
}
