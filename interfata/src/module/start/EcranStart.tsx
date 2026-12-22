import { motion } from 'motion/react';
import { FilePlus2, FolderOpen } from 'lucide-react';
import { deschide, proiectNou } from '@/comune/actiuniProiect';
import { Semn } from '@/comune/Semn';
import { element } from '@/comune/miscare';
import type { Parametri } from '@/comune/navigare';
import { Buton } from '@/comune/ui';
import { Instante } from './Instante';
import { Recente } from './Recente';
import './start.css';

/** Pagina de start: proiectele recente și instanțele ETABS deschise. */
export function EcranStart({ parametri }: { parametri: Parametri }) {
  return (
    <div className="start">
      <motion.header variants={element} initial="intra" animate="aici" custom={0}>
        <Semn marime={64} animat />
        <h1>Grinzi</h1>
        <p>Din ETABS până la schița de armare și raportul de calcul.</p>
        <div className="ui-actions">
          <Buton fel="principal" pictograma={<FolderOpen size={15} />} onClick={() => void deschide()}>Deschide proiect</Buton>
          <Buton pictograma={<FilePlus2 size={15} />} onClick={() => void proiectNou()}>Proiect nou</Buton>
        </div>
      </motion.header>
      <div className="start-coloane">
        <motion.div variants={element} initial="intra" animate="aici" custom={4}><Recente /></motion.div>
        <motion.div variants={element} initial="intra" animate="aici" custom={7}><Instante evidentiata={!!parametri.etabs} /></motion.div>
      </div>
    </div>
  );
}
