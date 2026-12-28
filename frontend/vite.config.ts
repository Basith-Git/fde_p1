import path from 'node:path';
import { fileURLToPath } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig, loadEnv } from 'vite';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig(({ mode }) => {
  // Node-only: reads API_KEY from root F:\FDE\p1\.env without exposing it to browser JS
  const rootEnv = loadEnv(mode, path.resolve(__dirname, '..'), '');
  const apiKey = (rootEnv.API_KEY || rootEnv.FNOL_API_KEY || '').trim();
  const apiTarget = (rootEnv.VITE_API_TARGET || 'http://localhost:8000').trim();

  if (!apiKey) {
    console.warn(
      '[vite proxy] WARNING: API_KEY / FNOL_API_KEY not found in F:\\FDE\\p1\\.env. /api calls will return 401.'
    );
  }

  return {
    plugins: [react(), tailwindcss()],
    server: {
      proxy: {
        '/api': {
          target: apiTarget,
          changeOrigin: true,
          timeout: 0,      // keep idle SSE stream open
          proxyTimeout: 0,
          configure: (proxy) => {
            proxy.on('proxyReq', (proxyReq) => {
              if (apiKey) {
                proxyReq.setHeader('X-API-Key', apiKey);
              }
            });
          },
        },
      },
    },
  };
});