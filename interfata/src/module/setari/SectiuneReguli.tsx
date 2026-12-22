/** Regulile de armare: grupurile din schemă, profilele de relaxare și ordinea criteriilor. */
import { Card, Buton, Eroare, Incarcare } from '@/comune/ui';
import { CampRegula } from './CampRegula';
import { potriveste } from './cautare';
import { Criterii } from './Criterii';
import { Profile, type Profil } from './Profile';
import { useReguli } from './useReguli';
import type { Criteriu } from './Criterii';

const SURSE = {
  proiect: 'Regulile salvate în proiect.',
  implicite: 'Regulile tale implicite; prima modificare le salvează în proiect.',
  documente: 'Regulile din documente; prima modificare le salvează în proiect.',
};

export function SectiuneReguli({ cautat }: { cautat: string }) {
  const r = useReguli();
  const { schema, valori, seteaza } = r;
  const eroare = schema.error ?? valori.error;
  if (eroare) return <Eroare mesaj={eroare.message} />;
  if (!schema.data || !valori.data) return <Incarcare eticheta="Se încarcă regulile" />;
  const v = valori.data.valori;
  const grupuri = schema.data.grupuri
    .map((g) => ({
      ...g,
      campuri: g.campuri.filter((c) => potriveste(cautat, c.eticheta, c.ajutor, g.nume)),
    }))
    .filter((g) => g.campuri.length);
  const arata = (...texte: string[]) => !cautat || potriveste(cautat, ...texte);
  return (
    <>
      {!cautat && (
        <div className="setari-bara">
          <p className="ui-note">{SURSE[valori.data.sursa]}</p>
          <Buton onClick={() => void r.incarca()}>Încarcă…</Buton>
          <Buton onClick={() => void r.salveaza()}>Salvează în fișier…</Buton>
          <Buton onClick={() => void r.caImplicite()}>Folosește ca implicite</Buton>
          <Buton fel="discret" onClick={() => void r.laImplicite()}>
            Revino la implicite
          </Buton>
          <Buton fel="discret" onClick={() => void r.dinDocumente()}>
            Din documente
          </Buton>
        </div>
      )}
      {r.areGrinzi && (!cautat || r.schimbate) && (
        <div className="setari-recalcul" data-schimbate={r.schimbate} role="status">
          <p>{r.schimbate ? 'Regulile s-au schimbat. ' : ''}Atenționările se actualizează la recalculare.</p>
          <Buton
            mic
            fel={r.schimbate ? 'principal' : 'normal'}
            disabled={r.seCalculeaza}
            onClick={() => void r.recalculeaza()}
          >
            {r.seCalculeaza ? 'Se calculează…' : 'Recalculează toate grinzile'}
          </Buton>
        </div>
      )}
      {grupuri.map((g) => (
        <Card key={g.nume} titlu={g.nume}>
          {g.campuri.map((c) => (
            <CampRegula
              key={c.cheie}
              camp={c}
              valoare={v[c.cheie]}
              schimba={(x) => seteaza({ [c.cheie]: x })}
            />
          ))}
        </Card>
      ))}
      {arata('Profile de relaxare', 'profil') && (
        <Profile profile={v.profile as Profil[]} salveaza={(profile) => seteaza({ profile })} />
      )}
      {arata('Ordinea criteriilor', 'criteriu') &&
        (
          [
            ['criterii_simpla', 'grinzi cu o deschidere'],
            ['criterii_continua', 'grinzi continue'],
          ] as const
        ).map(([cheie, ce]) => (
          <Criterii
            key={cheie}
            titlu={`Ordinea criteriilor: ${ce}`}
            disponibile={schema.data.criterii}
            criterii={v[cheie] as Criteriu[]}
            salveaza={(c) => seteaza({ [cheie]: c })}
          />
        ))}
    </>
  );
}
