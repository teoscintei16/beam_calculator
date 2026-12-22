/** Conturul conținutului cât timp se încarcă; apare numai dacă durează, ca să nu clipească. */
export function Incarcare({ randuri = 4, eticheta = 'Se încarcă' }: { randuri?: number; eticheta?: string }) {
  return (
    <div className="ui-incarcare" role="status" aria-label={eticheta}>
      {Array.from({ length: randuri }, (_, i) => <i key={i} style={{ width: `${92 - ((i * 17) % 40)}%` }} />)}
    </div>
  );
}
