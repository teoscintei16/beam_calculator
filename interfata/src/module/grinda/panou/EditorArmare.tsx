import { Plus, X } from 'lucide-react';
import type { GrupaBare } from '@/api/tipuri';
import { Buton } from '@/comune/ui';
import { arieBare, DIAMETRE, GRUPE_MAXIM, RANDURI_MAXIM } from '../date';
import { Diametru, Pas } from './Pas';

/** Rândurile și grupele de bare: n × Ø, cel mult 2 rânduri și 3 grupe pe rând. Rândul 1 e cel de la margine. */
export function EditorArmare({ randuri, schimba, focus }: {
  randuri: GrupaBare[][];
  schimba: (r: GrupaBare[][]) => void;
  focus?: boolean;
}) {
  const inRand = (i: number, r: GrupaBare[]) => schimba(randuri.map((x, j) => (j === i ? r : x)));
  const scoate = (i: number, k: number) => {
    const r = randuri[i].filter((_, j) => j !== k);
    if (r.length) inRand(i, r);
    else schimba(randuri.filter((_, j) => j !== i));
  };
  const total = randuri.reduce((s, r) => s + r.length, 0);
  return (
    <div className="editor-armare">
      {randuri.map((rand, i) => (
        <fieldset key={i}>
          <legend>Rândul {i + 1}{i === 0 ? ' (margine)' : ''}</legend>
          {rand.map((g, k) => {
            const nume = `Rândul ${i + 1}, grupa ${k + 1}`;
            const pune = (x: Partial<GrupaBare>) => inRand(i, rand.map((y, j) => (j === k ? { ...y, ...x } : y)));
            return (
              <div key={k} className="grupa">
                <Pas valoare={g.n} minim={1} maxim={12} eticheta={`${nume}, numărul de bare`} schimba={(n) => pune({ n })} focus={focus && i === 0 && k === 0} />
                <Diametru valoare={g.d} variante={DIAMETRE} eticheta={`${nume}, diametrul`} schimba={(d) => pune({ d })} />
                <span className="arie num">{Math.round(arieBare([[g]]))} mm²</span>
                {total > 1 && <Buton fel="discret" mic pictograma={<X size={13} />} aria-label={`${nume}: scoate`} onClick={() => scoate(i, k)} />}
              </div>
            );
          })}
          {rand.length < GRUPE_MAXIM && (
            <Buton fel="discret" mic pictograma={<Plus size={13} />} onClick={() => inRand(i, [...rand, { n: 2, d: rand[rand.length - 1].d }])}>Grupă</Buton>
          )}
        </fieldset>
      ))}
      {randuri.length < RANDURI_MAXIM && (
        <Buton mic pictograma={<Plus size={13} />} onClick={() => schimba([...randuri, [{ n: 2, d: randuri[0]?.[0]?.d ?? 20 }]])}>
          {randuri.length === 0 ? 'Rândul 1' : 'Rândul 2'}
        </Buton>
      )}
    </div>
  );
}
