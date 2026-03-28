import { defineConfig } from 'vite';

export default defineConfig({
  base: '/Automated-Warehouse/',
  esbuild: {
    jsx: 'automatic',
  },
  build: {
    chunkSizeWarningLimit: 700,
    rollupOptions: {
      output: {
        manualChunks: {
          react: ['react', 'react-dom'],
          charts: ['recharts'],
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
