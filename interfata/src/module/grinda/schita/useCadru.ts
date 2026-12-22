/** Limitele încadrate rămân fixe cât timp se editează, ca schița să nu sară la fiecare schimbare a unei etichete. */
import { useState } from 'react';
import type { Desen } from '@/api/tipuri';
import type { Cadru } from '@/comune/vedere';

const TOLERANTA = 0.03;

export function useCadru(desen: Desen, vederea: string): Cadru {
  const l = desen.limite;
  const nou: Cadru = [l.x, l.y, l.latime, l.inaltime];
  const [cadru, setCadru] = useState({ vederea, limite: nou });
  if (cadru.vederea !== vederea || iese(nou, cadru.limite)) {
    setCadru({ vederea, limite: nou });
    return nou;
  }
  return cadru.limite;
}

function iese([x, y, l, h]: Cadru, [cx, cy, cl, ch]: Cadru) {
  const [tx, ty] = [cl * TOLERANTA, ch * TOLERANTA];
  return x < cx - tx || y < cy - ty || x + l > cx + cl + tx || y + h > cy + ch + ty;
}
