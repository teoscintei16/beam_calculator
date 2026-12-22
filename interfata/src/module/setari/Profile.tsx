/** Profilele de relaxare: tabelul se editează local și se salvează dintr-un buton. */
import { useEffect, useState } from 'react';
import { ArrowUp, Plus, Trash2 } from 'lucide-react';
import { Buton, Card } from '@/comune/ui';

export interface Profil {
  nume: string;
  max_randuri: number;
  max_diametru: number;
  max_bare_rand1: string;
  max_bare_rand2: number;
  max_bare_rand3: number;
  permite_mix: boolean;
  rezerva: boolean;
  descriere: string;
  modele_randuri: number[][];
}
const COLOANE = [
  ['nume', 'Nume', 'text'],
  ['max_randuri', 'Rânduri max', 'numar'],
  ['max_diametru', 'Φ max', 'numar'],
  ['max_bare_rand1', 'Bare rând 1', 'text'],
  ['max_bare_rand2', 'Bare rând 2', 'numar'],
  ['max_bare_rand3', 'Bare rând 3', 'numar'],
  ['permite_mix', 'Rând mixt', 'bifa'],
  ['rezerva', 'Rezervă', 'bifa'],
  ['descriere', 'Descriere', 'text'],
] as const;
const nou = (n: number): Profil => ({
  nume: `${n} – nou`,
  max_randuri: 2,
  max_diametru: 25,
  max_bare_rand1: 'auto',
  max_bare_rand2: 2,
  max_bare_rand3: 0,
  permite_mix: true,
  rezerva: false,
  descriere: '',
  modele_randuri: [],
});

export function Profile({
  profile,
  salveaza,
}: {
  profile: Profil[];
  salveaza: (p: Profil[]) => Promise<unknown>;
}) {
  const [randuri, setRanduri] = useState(profile);
  const sursa = JSON.stringify(profile);
  useEffect(() => setRanduri(JSON.parse(sursa) as Profil[]), [sursa]);
  const schimbat = JSON.stringify(randuri) !== sursa;
  const schimba = (i: number, cheie: string, v: unknown) =>
    setRanduri(randuri.map((p, j) => (j === i ? { ...p, [cheie]: v } : p)));
  return (
    <Card
      titlu="Profile de relaxare"
      detaliu="Se încearcă în ordine; cele de rezervă numai dacă celelalte nu dau nicio soluție. „Bare rând 1”: auto, un număr sau gol."
    >
      <div className="ui-table-scroll">
        <table className="ui-table setari-profile">
          <thead>
            <tr>
              {COLOANE.map(([k, t]) => (
                <th key={k}>{t}</th>
              ))}
              <th>
                <span className="visually-hidden">Acțiuni</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {randuri.map((p, i) => (
              <tr key={i}>
                {COLOANE.map(([k, t, tip]) => (
                  <td key={k} data-coloana={k}>
                    {tip === 'bifa' ? (
                      <input
                        type="checkbox"
                        aria-label={`${t}, profilul ${i + 1}`}
                        checked={!!p[k]}
                        onChange={(e) => schimba(i, k, e.target.checked)}
                      />
                    ) : (
                      <input
                        className="ui-input"
                        type={tip === 'numar' ? 'number' : 'text'}
                        aria-label={`${t}, profilul ${i + 1}`}
                        value={String(p[k])}
                        onChange={(e) =>
                          schimba(i, k, tip === 'numar' ? Number(e.target.value) : e.target.value)
                        }
                      />
                    )}
                  </td>
                ))}
                <td>
                  <Buton
                    mic
                    fel="discret"
                    pictograma={<ArrowUp size={13} />}
                    aria-label={`Mută mai sus profilul ${i + 1}`}
                    disabled={i === 0}
                    onClick={() =>
                      setRanduri(randuri.map((x, j) => (j === i - 1 ? p : j === i ? randuri[i - 1] : x)))
                    }
                  />
                  <Buton
                    mic
                    fel="discret"
                    pictograma={<Trash2 size={13} />}
                    aria-label={`Șterge profilul ${i + 1}`}
                    disabled={randuri.length === 1}
                    onClick={() => setRanduri(randuri.filter((_, j) => j !== i))}
                  />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="ui-actions">
        <Buton
          mic
          pictograma={<Plus size={13} />}
          onClick={() => setRanduri([...randuri, nou(randuri.length)])}
        >
          Adaugă profil
        </Buton>
        {schimbat && (
          <>
            <Buton mic fel="principal" onClick={() => void salveaza(randuri)}>
              Salvează profilele
            </Buton>
            <Buton mic fel="discret" onClick={() => setRanduri(profile)}>
              Renunță
            </Buton>
          </>
        )}
      </div>
    </Card>
  );
}
