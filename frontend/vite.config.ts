import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    // Recommended by react-apexcharts when using its tree-shakeable /core
    // entry, so only one ApexCharts instance is bundled.
    dedupe: ['apexcharts'],
  },
})
