import { useState } from 'react';
import { ArrowLeftRight, Calculator, ChevronDown, ChevronUp, Download, Sparkles } from 'lucide-react';
import type { DetaliiGrinda } from '@/api/tipuri';
import { useActiune, useOperatie } from '@/api/folosire';
import { FORMATE, type FormatSchita, tineMinteFormatul, ultimulFormat } from '@/comune/export';
import { anunta, anuntaEroarea } from '@/comune/notificari';
import { Buton, Insigna, Meniu, Segmente } from '@/comune/ui';
import { useCereri } from './cereri';
import { ListaGrinzi } from './ListaGrinzi';
import type { Propunere } from './propunere/usePropunere';
import { Redenumire } from './Redenumire';
import { type Ecran, vedereaDe } from './useStareEcran';
import { useVecine } from './useVecine';

const STRATURI = [['armare', 'Armare'], ['eforturi', 'Eforturi']] as const;

export function Antet({ detalii, ecran, propunere }: { detalii: DetaliiGrinda; ecran: Ecran; propunere: Propunere }) {
  const { rezumat } = detalii;
  const aplicatie = useOperatie('aplicatie.stare', {}).data, module = aplicatie?.module ?? {};
  const calculeaza = useActiune('grinda.calculeaza'), exporta = useActiune('grinda.exporta_desen');
  const { loc, total, precedenta, urmatoarea } = useVecine(rezumat.id);
  const [lista, setLista] = useState(false), [redenumire, setRedenumire] = useState(false);
  const redenumeste = () => {
    setLista(false);
    setRedenumire(true);
  };
  const propune = () => {
    if (module.propunere === false || propunere.ruleaza) return;
    ecran.deschidePanoul('propunere');
    void propunere.cauta();
  };
  const calcul = () => calculeaza.mutate({ ids: [rezumat.id] }, { onError: anuntaEroarea });
  const redistribuiri = ['camp', 'reazeme', 'plan', 'verticala'].some((k) => module[`redistribuire_${k}`] !== false);
  const exportaSchita = (format: FormatSchita) => {
    if (exporta.isPending) return;
    tineMinteFormatul(format);
    exporta.mutate({ id: rezumat.id, vedere: vedereaDe(ecran), deschidere: ecran.deschidere, format },
      { onSuccess: (nume) => nume && anunta(`Schiță exportată: ${nume}`), onError: anuntaEroarea });
  };
  useCereri({ propune, calculeaza: calcul, urmatoarea, precedenta, exporta: () => exportaSchita(ultimulFormat()), lista: () => setLista(true), redenumeste });
  return (
    <header className="antet-grinda">
      <div className="vecine">
        <Buton fel="discret" mic pictograma={<ChevronUp size={14} />} aria-label="Grinda precedentă" title="Alt+↑" disabled={total < 2} onClick={precedenta} />
        <Buton fel="discret" mic pictograma={<ChevronDown size={14} />} aria-label="Grinda următoare" title="Alt+↓" disabled={total < 2} onClick={urmatoarea} />
      </div>
      <ListaGrinzi curenta={rezumat} deschisa={lista} setDeschisa={setLista} redenumeste={redenumeste} />
      {redenumire && <Redenumire g={rezumat} inchide={() => setRedenumire(false)} />}
      <span className="detaliu">{rezumat.etichete && `${rezumat.etichete} · `}{rezumat.etaj && `${rezumat.etaj} · `}{rezumat.sectiune}{total > 1 && ` · ${loc} din ${total}`}</span>
      <Insigna stare={rezumat.stare} />
      <span className="umplere" />
      {module.diagrame !== false && <Segmente eticheta="Pe schiță" variante={STRATURI} valoare={ecran.strat} schimba={ecran.arataStratul} />}
      {(rezumat.stare === 'necalculata' || aplicatie?.setari['calcul.automat'] === false) && (
        <Buton pictograma={<Calculator size={14} />} title="F9" disabled={calculeaza.isPending} onClick={calcul}>Calculează</Buton>
      )}
      <Meniu eticheta={<><Download size={14} aria-hidden /><span title="Exportă schița (Ctrl+E: ultimul format)">Exportă</span></>} dezactivat={exporta.isPending}>
        {FORMATE.map(([format, nume]) => <Buton key={format} fel="discret" onClick={() => exportaSchita(format)}>{nume}</Buton>)}
      </Meniu>
      {redistribuiri && (
        <Buton pictograma={<ArrowLeftRight size={14} />} aria-pressed={ecran.panou === 'redistribuiri'}
          onClick={() => ecran.deschidePanoul(ecran.panou === 'redistribuiri' ? 'context' : 'redistribuiri')}>Redistribuiri</Buton>
      )}
      {module.propunere !== false && (
        <Buton fel="principal" pictograma={<Sparkles size={14} />} title="Ctrl+Enter" disabled={propunere.ruleaza} onClick={propune}>{propunere.ruleaza ? 'Se caută' : 'Propune armarea'}</Buton>
      )}
    </header>
  );
}
