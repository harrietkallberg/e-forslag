/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',  // bind to loopback explicitly
    port: 5174,         // pick a port
    strictPort: true,   // fail if taken (don’t silently change)
    open: true          // auto-open browser
  },
  preview: {
    port: 4173,
    strictPort: true
  },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
  },
})

