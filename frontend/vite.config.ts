import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
export default defineConfig({
  plugins: [vue()],
  base: './',
  server: { port: 5173, proxy: { '/api/v1': { target: 'http://127.0.0.1:8000', changeOrigin: true } } },
  build: { rollupOptions: { output: { manualChunks(id) {
    if (id.includes('node_modules/maplibre-gl')) return 'map'
    if (id.includes('node_modules/three')) return 'terrain'
  } } } },
})
