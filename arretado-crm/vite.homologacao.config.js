// Instância ISOLADA de homologação do iFood (ver AVALIACOES.md): porta 5174, proxy para o Django isolado na 8100.
// Dev server em memória — não escreve em dist/ nem toca o frontend de produção.
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: 5174,
    strictPort: true,
    proxy: { '/api': { target: 'http://127.0.0.1:8100', changeOrigin: true } },
  },
})
