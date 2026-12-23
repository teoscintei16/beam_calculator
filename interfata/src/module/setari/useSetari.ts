/** Setările programului: citirea și modificările, cu efect imediat. */
import { useCallback } from 'react';
import { useActiune, useClient, useOperatie } from '@/api/folosire';
import type { Da } from '@/api/punte';
import { anunta, anuntaEroarea } from '@/comune/notificari';

export type Setarile = Da<'setari.toate'>;
export type Camp = Setarile['schema'][number];
export type Modul = Setarile['module'][number];

export function useSetari() {
  const toate = useOperatie('setari.toate', {});
  const client = useClient();
  const { mutateAsync: seteazaA } = useActiune('setari.seteaza');
  const { mutateAsync: modulA } = useActiune('setari.modul');
  const { mutateAsync: profilA } = useActiune('setari.profil');
  const { mutateAsync: reseteazaA } = useActiune('setari.reseteaza');
  const { mutateAsync: exportaA } = useActiune('setari.exporta');
  const { mutateAsync: importaA } = useActiune('setari.importa');

  /** Pune în memorie răspunsul unei modificări; întoarce `null` dacă a fost refuzată. */
  const aplica = useCallback(
    async (cerere: Promise<Setarile>): Promise<Setarile | null> => {
      try {
        const nou = await cerere;
        client.setQueryData(['setari.toate', {}], nou);
        return nou;
      } catch (e) {
        anuntaEroarea(e);
        return null;
      }
    },
    [client],
  );

  const seteaza = useCallback(
    async (cheie: string, valoare: unknown) => {
      const nou = await aplica(seteazaA({ cheie, valoare }));
      if (nou?.mesaj) anunta(nou.mesaj);
      return nou;
    },
    [aplica, seteazaA],
  );
  const profil = useCallback((nume: string) => aplica(profilA({ nume })), [aplica, profilA]);
  const reseteaza = useCallback(() => aplica(reseteazaA({})), [aplica, reseteazaA]);
  const modul = useCallback(
    async (cheie: string, activ: boolean) => {
      const vechi = toate.data?.module ?? [];
      const nou = await aplica(modulA({ cheie, activ }));
      const atrase = nou?.module.filter(
        (m) => m.cheie !== cheie && vechi.find((v) => v.cheie === m.cheie)?.activ !== m.activ,
      );
      if (atrase?.length)
        anunta(`${activ ? 'Pornite' : 'Oprite'} și: ${atrase.map((m) => m.nume).join(', ')}`);
    },
    [aplica, modulA, toate.data],
  );

  const exporta = useCallback(async () => {
    try {
      const cale = await exportaA({});
      if (cale) anunta(`Setările au fost salvate: ${cale}`);
    } catch (e) {
      anuntaEroarea(e);
    }
  }, [exportaA]);
  /** Problemele importului; `null` dacă s-a renunțat sau fișierul nu a putut fi citit. */
  const importa = useCallback(async () => {
    try {
      const probleme = await importaA({});
      if (probleme) await client.invalidateQueries({ queryKey: ['setari.toate'] });
      if (probleme && !probleme.length) anunta('Setările au fost importate.');
      return probleme;
    } catch (e) {
      anuntaEroarea(e);
      return null;
    }
  }, [importaA, client]);

  return { toate, seteaza, modul, profil, reseteaza, exporta, importa };
}
export type ActiuniSetari = ReturnType<typeof useSetari>;
