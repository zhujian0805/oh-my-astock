import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'path'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    host: '0.0.0.0',
    port: 4142,
    proxy: {
      '^/flow/(sh6[0-9]{5}|sz[03][0-9]{5})$': {
        target: 'https://vip.stock.finance.sina.com.cn',
        changeOrigin: true,
        rewrite: path => `/quotes_service/api/json_v2.php/MoneyFlow.ssi_ssfx_flzjtj?daima=${path.slice(6)}`,
      },
      '/api': {
        target: process.env.VITE_API_URL || 'http://localhost:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, '/api')
      }
    }
  },
  build: {
    rollupOptions: { input: ['index.html', 'strategy.html'] },
    outDir: 'dist',
    sourcemap: false,
    chunkSizeWarningLimit: 500
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: [],
    include: ['tests/**/*.{test,spec}.{ts,tsx}'],
    exclude: ['node_modules'],
  }
})
