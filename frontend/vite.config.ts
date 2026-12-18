/// <reference types="vitest/config" />
import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// One .env at the repo root serves both apps; Vite only exposes VITE_* names to the browser.
const envDir = path.resolve(import.meta.dirname, '..')

export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, envDir, 'VITE_'), ...process.env }
  const apiTarget = env.VITE_API_PROXY_TARGET || 'http://localhost:8000'
  return {
    envDir,
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: { '@': path.resolve(import.meta.dirname, './src') },
    },
    server: {
      host: true,
      port: 5173,
      // Same-origin API in development, so the refresh cookie stays SameSite=Strict.
      proxy: {
        '/api': { target: apiTarget, changeOrigin: false },
        // Live notifications. The socket authenticates with a short-lived ticket.
        '/ws': { target: apiTarget.replace(/^http/, 'ws'), ws: true, changeOrigin: false },
      },
    },
    build: {
      rolldownOptions: {
        output: {
          // Libraries change less often than app code, so keep them in their own
          // chunks: a deploy then re-downloads only the app code that changed.
          codeSplitting: {
            groups: [
              { name: 'vendor-react', test: /node_modules[\\/](react|react-dom|react-router|scheduler)[\\/]/ },
              { name: 'vendor-data', test: /node_modules[\\/](@tanstack|zod|react-hook-form|@hookform|zustand)[\\/]/ },
              { name: 'vendor-ui', test: /node_modules[\\/](radix-ui|@radix-ui|framer-motion|motion-dom|motion-utils|sonner|cmdk|lucide-react|tailwind-merge|clsx|class-variance-authority)[\\/]/ },
            ],
          },
        },
      },
    },
    test: {
      globals: true,
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      include: ['src/**/*.test.{ts,tsx}'],
      css: false,
    },
  }
})
