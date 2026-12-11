import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Where /api requests are forwarded when the frontend is served by Vite
// (`npm run dev` and `npm run preview`) instead of by Nginx. The default is
// the backend port published by `docker compose up`.
const apiProxyTarget = process.env.VITE_API_PROXY_TARGET ?? 'http://127.0.0.1:8000'
const apiProxy = { '/api': { target: apiProxyTarget, changeOrigin: false } }

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    // Recommended by react-apexcharts when using its tree-shakeable /core
    // entry, so only one ApexCharts instance is bundled.
    dedupe: ['apexcharts'],
  },
  // Same-origin API in development too: the browser calls /api on the Vite
  // server, which forwards it, exactly as Nginx does in Docker.
  server: { proxy: apiProxy },
  preview: { proxy: apiProxy },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['src/test/setup.ts'],
    restoreMocks: true,
  },
})
