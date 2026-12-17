import js from '@eslint/js';
import tseslint from 'typescript-eslint';
import globals from 'globals';
export default tseslint.config(
  {ignores: ['dist/**', 'node_modules/**', 'test-results/**', '.tmp-playwright/**']},
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {files:['src/**/*.{ts,tsx}'], languageOptions:{globals:globals.browser}},
  {files:['*.{js,ts}', 'e2e/**/*.ts'], languageOptions:{globals:globals.node}},
);

