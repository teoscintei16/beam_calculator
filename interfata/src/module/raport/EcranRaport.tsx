/** Raportul de calcul: previzualizare izolată (fără scripturi), alegerea grinzii, export PDF sau HTML. */
import { motion } from 'motion/react';
import { Download, FileText } from 'lucide-react';
import { clase } from '@/comune/clase';
import { FormularAntet } from '@/comune/FormularAntet';
import { element } from '@/comune/miscare';
import { mergiLa, type Parametri } from '@/comune/navigare';
import { Buton, Card, Eroare, Gol, Incarcare } from '@/comune/ui';
import { useRaport } from './useRaport';
import './raport.css';

export function EcranRaport({ parametri }: { parametri: Parametri }) {
  const r = useRaport(parametri);
  if (r.proiect.error) return <Eroare mesaj={r.proiect.error.message} />;
  if (!r.proiect.data) return <Incarcare eticheta="Se încarcă proiectul" />;
  if (!r.grinzi.length)
    return (
      <Gol
        pictograma={<FileText size={32} aria-hidden />}
        titlu="Nu există grinzi pentru raport"
        actiune={
          <Buton fel="principal" onClick={() => mergiLa('etaj')}>
            Mergi la etaj
          </Buton>
        }
      >
        Adaugă sau importă o grindă, apoi revino aici.
      </Gol>
    );
  const { html, grinda } = r;
  return (
    <div className="raport">
      <aside>
        <Card titlu="Ce cuprinde">
          <label className="ui-field">
            <span>Grinda</span>
            <select value={grinda?.id ?? ''} onChange={(e) => r.alege(e.target.value)}>
              <option value="">Tot proiectul</option>
              {r.grinzi.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.titlu}
                  {g.etaj && ` · etaj ${g.etaj}`}
                </option>
              ))}
            </select>
          </label>
          {grinda && grinda.deschideri.length > 1 && (
            <fieldset className="ui-fieldset raport-deschideri">
              <legend>Deschiderile</legend>
              {grinda.deschideri.map((d, i) => (
                <label key={i} className="ui-check">
                  <input type="checkbox" checked={!r.fara.has(i)} onChange={() => r.comuta(i)} />D{i + 1} ·{' '}
                  {d.eticheta}
                </label>
              ))}
            </fieldset>
          )}
          <div className="raport-export">
            <Buton
              fel="principal"
              pictograma={<Download size={14} />}
              disabled={r.exportaAcum}
              onClick={() => void r.exporta('pdf')}
            >
              {r.exportaAcum ? 'Se exportă…' : 'Exportă PDF'}
            </Buton>
            <Buton disabled={r.exportaAcum} title="Exportă HTML" onClick={() => void r.exporta('html')}>
              HTML
            </Buton>
          </div>
        </Card>
        <FormularAntet titlu="Datele lucrării" detaliu="Apar în antet și în cartușul cu semnături." />
      </aside>
      <section className="raport-pagina" aria-busy={html.isFetching}>
        {html.error ? (
          <Eroare
            mesaj={html.error.message}
            actiune={<Buton onClick={() => void html.refetch()}>Reîncearcă</Buton>}
          />
        ) : !html.data ? (
          <Incarcare randuri={12} eticheta="Se compune raportul" />
        ) : (
          <>
            {!html.data.cu_schite && <p className="ui-note">Raportul este fără schițele armării.</p>}
            <motion.iframe
              key={html.data.titlu}
              className={clase(html.isFetching && 'vechi')}
              title={`Raport: ${html.data.titlu}`}
              // aceeași origine ca foaia să se deseneze; scripturile rămân blocate (fără allow-scripts)
              sandbox="allow-same-origin"
              srcDoc={html.data.html}
              variants={element}
              initial="intra"
              animate="aici"
            />
            {html.isFetching && (
              <p className="raport-reface" role="status">
                Se reface raportul…
              </p>
            )}
          </>
        )}
      </section>
    </div>
  );
}
