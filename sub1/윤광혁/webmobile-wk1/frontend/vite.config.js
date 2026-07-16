import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  plugins: [vue()],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: {
    port: 8083,
    proxy: { '/api/v1': { target: 'http://localhost:8080', changeOrigin: true } }
  },
  build: { outDir: '../backend/src/main/resources/dist', emptyOutDir: true, sourcemap: false }
})
