/** O regulă de armare, cu controlul ales după tipul din schemă. */
import { Comutator } from '@/comune/ui';
import { CampText } from './Ciorna';
import { RandSetare } from './RandSetare';
import { scrieLista, scrieTabel, citesteLista, citesteTabel } from './liste';
import type { CampRegula as Camp } from './useReguli';

type Schimba = (valoare: unknown) => Promise<unknown>;

export function CampRegula({ camp, valoare, schimba }: { camp: Camp; valoare: unknown; schimba: Schimba }) {
  const modificat = JSON.stringify(valoare) !== JSON.stringify(camp.implicit);
  return (
    <RandSetare
      eticheta={camp.eticheta}
      ajutor={camp.ajutor}
      revino={modificat ? () => void schimba(camp.implicit) : undefined}
    >
      <Control camp={camp} valoare={valoare} schimba={schimba} />
    </RandSetare>
  );
}

function Control({ camp, valoare, schimba }: { camp: Camp; valoare: unknown; schimba: Schimba }) {
  const { eticheta } = camp;
  switch (camp.tip) {
    case 'comutator':
      return <Comutator eticheta={eticheta} activ={!!valoare} schimba={(v) => void schimba(v)} />;
    case 'alegere':
      return (
        <select
          className="ui-select"
          aria-label={eticheta}
          value={String(valoare)}
          onChange={(e) => void schimba(e.target.value)}
        >
          {camp.variante.map((v) => (
            <option key={v} value={v}>
              {v}
            </option>
          ))}
        </select>
      );
    case 'numar':
    case 'intreg':
      return (
        <CampText
          eticheta={eticheta}
          text={String(valoare)}
          numeric={camp}
          trimite={(t) =>
            t.trim() === '' || !Number.isFinite(Number(t)) ? 'Introdu un număr.' : schimba(Number(t))
          }
        />
      );
    case 'lista_numere':
      return (
        <CampText
          eticheta={eticheta}
          text={scrieLista(valoare)}
          trimite={(t) => {
            const lista = citesteLista(t);
            return lista ? schimba(lista) : 'Scrie numerele separate prin virgulă, de exemplu 14, 16, 20.';
          }}
        />
      );
    case 'tabel_latime':
      return (
        <CampText
          eticheta={eticheta}
          text={scrieTabel(valoare)}
          trimite={(t) => {
            const tabel = citesteTabel(t);
            return tabel ? schimba(tabel) : 'Scrie perechi lățime:bare, de exemplu 250:3, 350:4.';
          }}
        />
      );
    default:
      return <CampText eticheta={eticheta} text={String(valoare)} trimite={schimba} />;
  }
}
