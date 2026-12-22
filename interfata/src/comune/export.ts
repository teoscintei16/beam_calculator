/** Formatele schițelor exportate și ultimul ales, pe care îl reia Ctrl+E cât e programul deschis. */
export const FORMATE = [['pdf', 'PDF'], ['png', 'PNG (imagine)'], ['svg', 'SVG (vectorial)']] as const;
export type FormatSchita = (typeof FORMATE)[number][0];

let ultimul: FormatSchita = 'pdf';
export const ultimulFormat = () => ultimul;
export const tineMinteFormatul = (f: FormatSchita) => void (ultimul = f);
