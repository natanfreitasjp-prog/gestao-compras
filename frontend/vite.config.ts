import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const API = process.env.VITE_API_PROXY ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: true,
    port: 5173,
    // Em desenvolvimento, o front chama a API pelo mesmo endereço (cookies de sessão).
    proxy: { '/api': API, '/admin': API, '/static': API },
  },
})
