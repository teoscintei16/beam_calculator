import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import type { Plugin } from 'vite';
import { defineConfig } from 'vitest/config';

/** Totul într-un singur index.html: fereastra îl deschide direct de pe disc, fără server. */
function unSingurFisier(): Plugin {
  return {
    name: 'un-singur-fisier',
    enforce: 'post',
    generateBundle(_optiuni, pachet) {
      const pagina = pachet['index.html'];
      if (pagina?.type !== 'asset') return;
      let html = String(pagina.source);
      for (const [nume, f] of Object.entries(pachet)) {
        if (f.type === 'chunk') {
          // Importurile la cerere (biblioteca de animații le folosește) sunt deja în fișier: nu e nimic de preîncărcat.
          // Vite ar înlocui marcajul abia după acest plugin.
          const cod = f.code.replaceAll('__VITE_PRELOAD__', 'void 0').replaceAll('</script', '<\\/script').replaceAll('<!--', '<\\!--');
          html = html.replace(new RegExp(`<script[^>]*src="[^"]*${nume}"[^>]*></script>`), '');
          html = html.replace('</body>', () => `<script type="module">${cod}</script></body>`);
          delete pachet[nume];
        } else if (nume.endsWith('.css')) {
          html = html.replace(new RegExp(`<link[^>]*href="[^"]*${nume}"[^>]*>`), () => `<style>${f.source}</style>`);
          delete pachet[nume];
        }
      }
      pagina.source = html;
    },
  };
}

// Dezvoltare: `python -m beam_calculator.desktop.dezvoltare --port 5199`, apoi `npm run dev`.
// Alte porturi: PUNTE_PORT (puntea Python) și PORT (pagina).
export default defineConfig({
  base: './',
  plugins: [react(), unSingurFisier()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  build: {
    outDir: '../beam_calculator/desktop/pagina',
    emptyOutDir: true,
    assetsInlineLimit: 100_000_000,
    cssCodeSplit: false,
    chunkSizeWarningLimit: 2000,
    rollupOptions: { output: { inlineDynamicImports: true } },
  },
  server: {
    host: '127.0.0.1',
    port: Number(process.env.PORT ?? 5173),
    strictPort: true,
    proxy: { '/api': { target: `http://127.0.0.1:${process.env.PUNTE_PORT ?? 5199}` } },
  },
  test: { environment: 'jsdom', globals: true, setupFiles: ['./src/teste/pregatire.ts'], css: false },
});
