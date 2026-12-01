import { resolve } from 'node:path';
import react from '@vitejs/plugin-react';

const frontend = process.env.R5_RENDERER_PROBE_FRONTEND;
export default {
  plugins: [react()],
  resolve: { alias: { '@': resolve(frontend, 'src') } },
  server: { fs: { allow: [process.cwd(), frontend] } },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: [resolve(frontend, 'src/test/setup.ts')],
    include: ['src/**/*.test.tsx'],
  },
};
