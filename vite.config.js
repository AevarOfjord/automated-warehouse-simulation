import { defineConfig } from 'vite';
import { resolve } from 'path';

export default defineConfig({
  base: '/Automated-Warehouse/',
  esbuild: {
    jsx: 'automatic',
  },
  build: {
    chunkSizeWarningLimit: 700,
    rollupOptions: {
      input: {
        main: resolve(__dirname, 'index.html'),
      },
      output: {
        manualChunks: {
          react: ['react', 'react-dom'],
        },
      },
    },
  },
  test: {
    environment: 'node',
    maxWorkers: 1,
    minWorkers: 1,
  },
});
