export const clase = (...x: (string | false | null | undefined)[]) => x.filter(Boolean).join(' ');
