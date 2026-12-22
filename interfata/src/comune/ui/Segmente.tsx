/** Alegere între puține variante, toate vizibile. */
export function Segmente<T extends string>({ valoare, variante, schimba, eticheta }: {
  valoare: T;
  variante: readonly (readonly [T, string])[];
  schimba: (v: T) => void;
  eticheta: string;
}) {
  return (
    <div className="ui-segmented" role="group" aria-label={eticheta}>
      {variante.map(([v, text]) => (
        <button key={v} type="button" aria-pressed={v === valoare} onClick={() => schimba(v)}>
          {text}
        </button>
      ))}
    </div>
  );
}
