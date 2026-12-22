import { Component, type ReactNode } from 'react';
import { TriangleAlert } from 'lucide-react';
import { Buton, Gol } from '@/comune/ui';
import { ComenziFereastra } from './ComenziFereastra';

/**
 * Plasa de siguranță: o eroare de afișare nu golește fereastra. Proiectul stă în Python, deci reîncărcarea paginii nu
 * pierde nimic. Fiecare ecran are plasa lui (bara de titlu rămâne), iar `intreaga` o prinde pe cea a programului.
 */
export class Plasa extends Component<{ children: ReactNode; intreaga?: boolean }, { eroare: Error | null }> {
  state = { eroare: null as Error | null };

  static getDerivedStateFromError(eroare: unknown) {
    return { eroare: eroare instanceof Error ? eroare : new Error(String(eroare)) };
  }

  render() {
    const { eroare } = this.state;
    if (!eroare) return this.props.children;
    const mesaj = (
      <Gol pictograma={<TriangleAlert size={30} />} titlu="Ecranul nu s-a putut afișa" actiune={
        <div className="ui-actions">
          <Buton onClick={() => this.setState({ eroare: null })}>Încearcă din nou</Buton>
          <Buton fel="principal" onClick={() => window.location.reload()}>Reîncarcă interfața</Buton>
        </div>
      }>
        Proiectul nu este afectat. Eroarea: {eroare.message}
      </Gol>
    );
    return this.props.intreaga ? <div className="pornire" role="alert"><ComenziFereastra />{mesaj}</div> : <div role="alert">{mesaj}</div>;
  }
}
