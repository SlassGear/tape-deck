import { defineConfig } from 'vite';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { fileURLToPath, URL } from 'node:url';
import tailwindcss from '@tailwindcss/vite';

// The main process loads this file from dist, because packages leave node_modules out.
const updateClient = {
  name: 'update-client',
  generateBundle() {
    const source = readFileSync(createRequire(import.meta.url).resolve('@slassgear/libkakunouko-electron'));
    this.emitFile({ type: 'asset', fileName: 'libkakunouko-electron.cjs', source });
  },
};

export default defineConfig({
  base: './',
  plugins: [tailwindcss(), updateClient],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./ui', import.meta.url)),
    },
  },
});
