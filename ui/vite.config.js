import { fileURLToPath, URL } from 'node:url';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import svgr from 'vite-plugin-svgr';

export default defineConfig({
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://localhost:8080',
        ws: true,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: '../src/ai_fashion_house/web/static',
    emptyOutDir: true,
  },
  plugins: [
    react(),
    tailwindcss(),
    svgr({
      exportAsDefault: true,
      svgrOptions: { icon: true },
    }),
  ],
});
