/** Importul: alegi fișierul, vezi grinzile lui lângă cele existente, alegi ce iei. */
import { CopyCheck, FolderOpen, Plus } from 'lucide-react';
import { cate } from '@/comune/formatare';
import { Buton, Card, Eroare, Gol, Incarcare } from '@/comune/ui';
import { useAlegere } from './alegere';
import { type Dubluri, type Fisier, useFisier, useImport } from './useImport';

const DUBLURI: readonly (readonly [Dubluri, string])[] = [
  ['redenumeste', 'se adaugă cu nume nou, „… (2)”'],
  ['sari', 'se sar'],
  ['inlocuieste', 'se înlocuiesc'],
];

export function Import() {
  const { fisier, alege } = useFisier();
  const alegeAlt = (
    <Buton
      fel={fisier.data ? 'normal' : 'principal'}
      pictograma={<FolderOpen size={14} />}
      onClick={() => void alege()}
    >
      {fisier.data ? 'Alt fișier…' : 'Alege proiectul…'}
    </Buton>
  );
  if (fisier.error) return <Eroare mesaj={fisier.error.message} actiune={alegeAlt} />;
  if (fisier.data) return <DinFisier key={fisier.data.amprenta} fisier={fisier.data} alegeAlt={alegeAlt} />;
  if (fisier.isFetching) return <Incarcare eticheta="Se citește proiectul" />;
  return (
    <Gol
      pictograma={<FolderOpen size={32} aria-hidden />}
      titlu="Alege proiectul din care iei grinzi"
      actiune={alegeAlt}
    >
      Grinzile se copiază cu materialele, eforturile, armarea și regulile de lanț ale lor.
    </Gol>
  );
}

function DinFisier({ fisier, alegeAlt }: { fisier: Fisier; alegeAlt: React.ReactNode }) {
  const bife = useAlegere(fisier.grinzi.map((g) => g.indice));
  const imp = useImport(fisier, bife.alese);
  const plan = bife.alese.length ? imp.plan.data : undefined;
  const cuDubluri = fisier.grinzi.some((g) => g.existenta && bife.este(g.indice));
  return (
    <>
      <Card
        titlu={fisier.nume}
        detaliu={cate(fisier.grinzi.length, 'grindă', 'grinzi')}
        actiune={alegeAlt}
        faraSpatiu
      >
        <div className="comparare-bife">
          <Buton mic fel="discret" onClick={bife.toate}>
            Toate
          </Buton>
          <Buton mic fel="discret" onClick={bife.niciuna}>
            Niciuna
          </Buton>
        </div>
        <ul>
          {fisier.grinzi.map((g) => (
            <li key={g.indice} className="comparare-rand" data-ales={bife.este(g.indice)}>
              <label className="ui-check">
                <input type="checkbox" checked={bife.este(g.indice)} onChange={() => bife.comuta(g.indice)} />
                <strong>{g.titlu}</strong>
              </label>
              <span className="comparare-date num">
                {g.etaj && `etaj ${g.etaj} · `}
                {cate(g.deschideri, 'deschidere', 'deschideri')} · {g.sectiune}
              </span>
              {g.existenta ? (
                <span className="comparare-semn exista">
                  <CopyCheck size={13} aria-hidden /> există deja: {g.existenta}
                </span>
              ) : (
                <span className="comparare-semn noua">
                  <Plus size={13} aria-hidden /> nouă
                </span>
              )}
              {g.existenta &&
                (g.diferente.length ? (
                  <details>
                    <summary>
                      {cate(g.diferente.length, 'diferență', 'diferențe')} față de cea din proiect
                    </summary>
                    <ul>
                      {g.diferente.map((d) => (
                        <li key={d}>{d}</li>
                      ))}
                    </ul>
                  </details>
                ) : (
                  <p className="ui-note">identică cu cea din proiect</p>
                ))}
            </li>
          ))}
        </ul>
      </Card>
      <Card titlu="Ce se întâmplă">
        {cuDubluri && (
          <label className="ui-field">
            <span>Grinzile care există deja</span>
            <select value={imp.dubluri} onChange={(e) => imp.setDubluri(e.target.value as Dubluri)}>
              {DUBLURI.map(([v, text]) => (
                <option key={v} value={v}>
                  {text}
                </option>
              ))}
            </select>
          </label>
        )}
        <div aria-live="polite" className="comparare-plan">
          {!bife.alese.length && <p>Alege cel puțin o grindă.</p>}
          {bife.alese.length > 0 && imp.plan.error && <p role="alert">{imp.plan.error.message}</p>}
          {plan && (
            <>
              <Rand titlu="Se adaugă" nume={plan.adaugate} />
              <Rand titlu="Se înlocuiesc" nume={plan.inlocuite} />
              <Rand titlu="Se sar" nume={plan.sarite} />
              {plan.avertizari.map((a) => (
                <p key={a} className="ui-note">
                  {a}
                </p>
              ))}
            </>
          )}
        </div>
        <Buton
          fel="principal"
          disabled={!plan || imp.importaAcum || !(plan.adaugate.length + plan.inlocuite.length)}
          onClick={() => void imp.importa()}
        >
          {imp.importaAcum ? 'Se importă…' : 'Importă în proiect'}
        </Buton>
      </Card>
    </>
  );
}

function Rand({ titlu, nume }: { titlu: string; nume: string[] }) {
  if (!nume.length) return null;
  return (
    <p>
      <strong>
        {titlu} ({nume.length}):
      </strong>{' '}
      {nume.join(', ')}
    </p>
  );
}
