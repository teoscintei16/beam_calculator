/** Controlul unei setări, construit din schemă: un tip nou de câmp se adaugă numai aici. */
import { Comutator, Segmente } from '@/comune/ui';
import { CampCuloare, CampText } from './Ciorna';
import { RandSetare } from './RandSetare';
import type { Camp } from './useSetari';

const SEGMENTE_MAXIM = 3;

export function CampSetare({
  camp,
  valoare,
  schimba,
}: {
  camp: Camp;
  valoare: unknown;
  schimba: (valoare: unknown) => Promise<unknown>;
}) {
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

function Control({ camp, valoare, schimba }: Parameters<typeof CampSetare>[0]) {
  const { eticheta } = camp;
  switch (camp.tip) {
    case 'comutator':
      return <Comutator eticheta={eticheta} activ={!!valoare} schimba={(v) => void schimba(v)} />;
    case 'alegere':
      return camp.variante.length <= SEGMENTE_MAXIM ? (
        <Segmente
          eticheta={eticheta}
          valoare={String(valoare)}
          schimba={(v) => void schimba(v)}
          variante={camp.variante.map((v) => [v.valoare, v.eticheta] as const)}
        />
      ) : (
        <select
          className="ui-select"
          aria-label={eticheta}
          value={String(valoare)}
          onChange={(e) => void schimba(e.target.value)}
        >
          {camp.variante.map((v) => (
            <option key={v.valoare} value={v.valoare}>
              {v.eticheta}
            </option>
          ))}
        </select>
      );
    case 'culoare':
      return <CampCuloare eticheta={eticheta} valoare={String(valoare)} trimite={(v) => void schimba(v)} />;
    case 'numar':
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
    case 'lista':
      return (
        <CampText
          eticheta={eticheta}
          text={(valoare as string[]).join(', ')}
          trimite={(t) =>
            schimba(
              t
                .split(/[,;]/)
                .map((x) => x.trim())
                .filter(Boolean),
            )
          }
        />
      );
    default:
      return <CampText eticheta={eticheta} text={String(valoare)} trimite={schimba} />;
  }
}
