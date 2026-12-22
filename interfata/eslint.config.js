import js from '@eslint/js';
import hooks from 'eslint-plugin-react-hooks';
import ts from 'typescript-eslint';

export default ts.config(
  { ignores: ['node_modules', 'src/api/tipuri.ts'] },
  js.configs.recommended,
  ...ts.configs.recommended,
  {
    files: ['src/**/*.{ts,tsx}'],
    plugins: { 'react-hooks': hooks },
    rules: {
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'warn',
      'max-lines': ['warn', { max: 400, skipBlankLines: true, skipComments: true }],
    },
  },
  {
    // Straturile interfeței (docs/arhitectura.md): comune și api nu știu de ecrane.
    files: ['src/{api,comune}/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [{ group: ['@/module/*', '**/module/*'], message: 'comune/ și api/ nu importă din ecrane.' }] }],
    },
  },
  {
    files: ['src/module/**/*.{ts,tsx}'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [{ group: ['@/module/*'], message: 'Un ecran nu importă din alt ecran: mută în comune/.' }] }],
    },
  },
);
