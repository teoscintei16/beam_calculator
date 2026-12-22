/** Redistribuirile care pornesc de la un reazem ales pe schiță: spre câmp (δ) sau spre alt reazem al grinzii. */
import { useCallback, useMemo } from 'react';
import type { DetaliiGrinda, FataGrinda } from '@/api/tipuri';
import { useOperatie } from '@/api/folosire';
import { apeleaza } from '@/api/punte';
import { anuntaEroarea } from '@/comune/notificari';
import { eReazem, rezultatul } from '../date';
import type { FataReazem } from '../schita/useTragere';
import type { Ecran } from '../useStareEcran';

const aceeasi = (a: FataGrinda, b: FataGrinda) => a.deschidere === b.deschidere && a.sectiune === b.sectiune;

/** Cele două fețe ale aceluiași reazem interior: între ele redistribuirea e automată. */
export const acelasiReazem = (a: FataGrinda, b: FataGrinda) =>
  (a.sectiune === 'dr' && b.sectiune === 'st' && b.deschidere === a.deschidere + 1) ||
  (a.sectiune === 'st' && b.sectiune === 'dr' && a.deschidere === b.deschidere + 1);

export function useRedistribuiri(detalii: DetaliiGrinda, ecran: Pick<Ecran, 'alege'>) {
  const module = useOperatie('aplicatie.stare', {}).data?.module;
  const spreCamp = module?.redistribuire_camp !== false, spreReazeme = module?.redistribuire_reazeme !== false;
  const id = detalii.rezumat.id;
  const { alege } = ecran;

  const admisa = useCallback((dela: FataReazem, spre: FataGrinda) => {
    if (spre.sectiune === 'jos') return spreCamp && spre.deschidere === dela.deschidere;
    return spreReazeme && !aceeasi(dela, spre) && !acelasiReazem(dela, spre);
  }, [spreCamp, spreReazeme]);

  const spreAltReazem = useCallback(async (cedeaza: FataReazem, preia: FataReazem | null) => {
    try {
      await apeleaza('redistribuiri.reazeme', { id, cedeaza, preia });
      alege(preia ? { rol: 'reazem', ...cedeaza } : null);
    } catch (e) {
      anuntaEroarea(e);
    }
  }, [id, alege]);

  const trage = useCallback(async (dela: FataReazem, spre: FataGrinda) => {
    if (eReazem(spre.sectiune)) return spreAltReazem(dela, { deschidere: spre.deschidere, sectiune: spre.sectiune });
    const { delta, necesar } = detalii.deschideri[dela.deschidere].delta[dela.sectiune];
    try {
      if (necesar > delta) await apeleaza('redistribuiri.camp', { id, deschidere: dela.deschidere, fata: dela.sectiune, delta: necesar });
      alege({ rol: 'delta', ...dela });
    } catch (e) {
      anuntaEroarea(e);
    }
  }, [detalii, id, alege, spreAltReazem]);

  /** Textul de lângă cursor: cât moment s-ar muta. */
  const eticheta = useCallback((dela: FataReazem, spre: FataGrinda | null) => {
    if (!spre) return 'Trage spre câmp sau spre alt reazem';
    const d = detalii.deschideri[dela.deschidere], r = rezultatul(d, dela.sectiune);
    if (spre.sectiune !== 'jos') {
      const deficit = r ? r.M_Ed - r.M_Rd : 0;
      return deficit > 0 ? `ΔM = ${deficit.toFixed(1)} kNm` : 'fără deficit acum';
    }
    const { delta, necesar } = d.delta[dela.sectiune], nou = Math.max(delta, necesar);
    if (nou === 0) return 'alege δ în panou';
    const moment = r && delta < 1 ? ((nou - delta) * r.M_Ed) / (1 - delta) : 0;
    return `δ = ${Math.round(nou * 100)} %${moment > 0 ? ` · ${moment.toFixed(1)} kNm` : ''}`;
  }, [detalii]);

  return useMemo(() => ({ active: spreCamp || spreReazeme, spreCamp, spreReazeme, admisa, trage, spreAltReazem, eticheta }),
    [spreCamp, spreReazeme, admisa, trage, spreAltReazem, eticheta]);
}
