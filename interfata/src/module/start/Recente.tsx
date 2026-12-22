import { FileText, X } from 'lucide-react';
import { deschide } from '@/comune/actiuniProiect';
import { useActiune, useClient, useOperatie } from '@/api/folosire';
import { folder } from '@/comune/formatare';
import { Buton, Card, Eroare, Gol, Incarcare } from '@/comune/ui';

const data = (iso: string) =>
  new Date(iso).toLocaleString('ro-RO', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

export function Recente() {
  const recente = useOperatie('aplicatie.recente', {});
  const uita = useActiune('aplicatie.uita_recent');
  const client = useClient();
  return (
    <Card titlu="Proiecte recente" faraSpatiu>
      {recente.isPending && <Incarcare randuri={3} />}
      {recente.error && <Eroare mesaj={recente.error.message} />}
      {recente.data?.length === 0 && <Gol pictograma={<FileText size={22} />} titlu="Încă niciun proiect">Proiectele deschise sau salvate apar aici.</Gol>}
      <ul className="start-lista">
        {recente.data?.map((p) => (
          <li key={p.cale}>
            <button type="button" disabled={!p.exista} onClick={() => void deschide(p.cale)}>
              <FileText size={16} aria-hidden />
              <span><strong>{p.nume}</strong><small title={p.cale}>{p.exista ? folder(p.cale) : 'Fișierul nu mai există'}</small></span>
              {p.modificat && <time dateTime={p.modificat}>{data(p.modificat)}</time>}
            </button>
            <Buton mic fel="discret" pictograma={<X size={13} />} aria-label={`Scoate ${p.nume} din listă`}
              onClick={() => uita.mutate({ cale: p.cale }, { onSuccess: (r) => client.setQueryData(['aplicatie.recente', {}], r) })} />
          </li>
        ))}
      </ul>
    </Card>
  );
}
