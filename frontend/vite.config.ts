import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const backend = `http://127.0.0.1:${process.env.BACKEND_PORT ?? 8000}`

export default defineConfig({
  plugins: [vue()],
  build: { chunkSizeWarningLimit: 700 }, // Three.js, loaded only for the 3D view
  server: {
    port: 5173,
    proxy: {
      '/convert': backend,
      '/docs': backend,
      '/openapi.json': backend,
    },
  },
})
