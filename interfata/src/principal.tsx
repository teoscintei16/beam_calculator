import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { leagaEvenimentele } from './api/folosire';
import { Aplicatie } from './aplicatie/Aplicatie';
import { Plasa } from './aplicatie/Plasa';
import './stil/jetoane.css';
import './stil/baza.css';
import './stil/ui.css';
import './stil/cadru.css';

// Datele stau în același calculator și se reîmprospătează la evenimente, nu la focus sau după timp.
const client = new QueryClient({
  defaultOptions: { queries: { staleTime: Infinity, retry: false, refetchOnWindowFocus: false } },
});
leagaEvenimentele(client);

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={client}>
      <Plasa intreaga><Aplicatie /></Plasa>
    </QueryClientProvider>
  </StrictMode>,
);
