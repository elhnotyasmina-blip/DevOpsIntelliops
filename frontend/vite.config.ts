import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// En dev, /api et /sanctum sont relayés vers le backend Laravel
// (même origine qu'en prod avec Nginx) :
// - dans Docker : API_PROXY_TARGET=http://backend:8080 (défini par Compose)
// - hors Docker (npm run dev) : http://localhost:8080
const apiTarget = process.env.API_PROXY_TARGET ?? 'http://localhost:8080';

// Code monté depuis Windows : les événements fichiers ne traversent pas le montage,
// d'où le polling (VITE_USE_POLLING=true, défini par Compose).
const usePolling = process.env.VITE_USE_POLLING === 'true';

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': { target: apiTarget, changeOrigin: true },
      '/sanctum': { target: apiTarget, changeOrigin: true },
    },
    watch: usePolling ? { usePolling: true, interval: 300 } : undefined,
  },
});
