import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { clase } from '../clase';

type Proprietati = ButtonHTMLAttributes<HTMLButtonElement> & {
  fel?: 'normal' | 'principal' | 'discret' | 'atentie';
  mic?: boolean;
  pictograma?: ReactNode;
};
const FELURI = { normal: '', principal: 'primary', discret: 'ghost', atentie: 'danger' };

/** Un buton numai cu pictogramă are nevoie de `aria-label`. */
export function Buton({ fel = 'normal', mic, pictograma, children, className, type = 'button', ...rest }: Proprietati) {
  return (
    <button
      type={type}
      className={clase('ui-button', FELURI[fel], mic && 'sm', !children && !!pictograma && 'icon', className)}
      {...rest}
    >
      {pictograma}
      {children}
    </button>
  );
}
