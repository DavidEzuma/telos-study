import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// `npm run dev` proxies /api to the Telos backend (TELOS_TOKEN=dev uv run telos --dev).
// `npm run dev:mock` (mode "mock") answers /api from src/api/mock.ts instead.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { '/api': 'http://127.0.0.1:8765' } },
  build: { outDir: 'dist', chunkSizeWarningLimit: 1100 },
})
