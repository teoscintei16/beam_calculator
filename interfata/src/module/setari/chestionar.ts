/** Chestionarul rămâne programul existent, în fereastra lui. */
import { apeleaza } from '@/api/punte';
import { anunta, anuntaEroarea } from '@/comune/notificari';

export async function pornesteChestionarul(continua: boolean) {
  try {
    await apeleaza('chestionar.porneste', { continua });
    anunta('Chestionarul se deschide în fereastra lui.');
  } catch (e) {
    anuntaEroarea(e);
  }
}
