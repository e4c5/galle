import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

const backend = 'http://127.0.0.1:8000';

// The bundle is served by Django from /static/dist/ with fixed file names so
// that pair/templates/index.html can reference it without a manifest.
export default defineConfig({
  plugins: [react()],
  base: '/static/dist/',
  build: {
    outDir: 'pair/static/dist',
    emptyOutDir: true,
    cssCodeSplit: false,
    rollupOptions: {
      input: 'frontend/main.jsx',
      output: {
        entryFileNames: 'app.js',
        chunkFileNames: 'chunk-[name].js',
        assetFileNames: (asset) =>
          asset.names?.some((n) => n.endsWith('.css')) ? 'app.css' : 'assets/[name][extname]',
      },
    },
  },
  server: {
    proxy: {
      '/api': backend,
      '/accounts': backend,
      '/admin': backend,
    },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['frontend/test/setup.js'],
    include: ['frontend/**/*.test.{js,jsx}'],
  },
});
