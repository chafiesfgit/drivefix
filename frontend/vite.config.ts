import { fileURLToPath, URL } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// /s1 ... /s6 are forwarded to the Traefik gateway, so the browser only ever talks to this one site.
// That is what lets a single public link (Cloudflare tunnel) serve the app and the six services.
const gatewayProxy = {
  '^/s[1-6]/': { target: process.env.GATEWAY_URL || 'http://localhost:8080', changeOrigin: true },
}
// Hosts allowed to open the dev/preview server besides localhost: the free Cloudflare quick-tunnel links.
const publicHosts = ['.trycloudflare.com']

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
    dedupe: ['react', 'react-dom'],
  },
  // Pre-bundle everything lazily imported so Vite never re-optimizes mid-session (duplicate React)
  optimizeDeps: {
    include: [
      'react',
      'react-dom',
      'react-dom/client',
      'react-router-dom',
      '@tanstack/react-query',
      'react-hook-form',
      '@hookform/resolvers/zod',
      'zod',
      'gsap',
      'gsap/ScrollTrigger',
      'gsap/SplitText',
      '@gsap/react',
      'leaflet',
      'react-leaflet',
      'lucide-react',
      'msw',
      'msw/browser',
      'clsx',
    ],
  },
  server: { port: 5173, strictPort: true, proxy: gatewayProxy, allowedHosts: publicHosts },
  // `vite preview` serves the public site built by infra/go-public.ps1
  preview: { port: 4173, strictPort: true, proxy: gatewayProxy, allowedHosts: publicHosts },
  build: {
    target: 'es2020',
    rollupOptions: {
      output: {
        manualChunks: {
          react: ['react', 'react-dom', 'react-router-dom'],
          gsap: ['gsap', '@gsap/react'],
          leaflet: ['leaflet', 'react-leaflet'],
          query: ['@tanstack/react-query'],
        },
      },
    },
  },
})
