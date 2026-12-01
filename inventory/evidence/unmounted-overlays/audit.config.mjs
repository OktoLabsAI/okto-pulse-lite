import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';

export default defineConfig({
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  plugins: [react()],
  define: { __AUTH_MODE__: '"local"', __APP_VERSION__: '"0.4.3"' },
  build: { chunkSizeWarningLimit: 2000 },
});
