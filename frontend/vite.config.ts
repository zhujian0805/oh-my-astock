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
      '^/api/market/quote/((sh[056]|sz[039])[0-9]{5}|sz15[0-9]{4})$': {
        target: 'https://ifzq.gtimg.cn',
        changeOrigin: true,
        rewrite: path => `/appstock/app/fqkline/get?param=${path.split('/').pop()},day,,,250,qfq`,
      },
      '^/api/market/(industry-flow|flow/((0|7|8|9|10|11|13)(/[a-zA-Z0-9_]{1,32})?|trades/[1-5]))$': {
        target: 'https://vip.stock.finance.sina.com.cn',
        changeOrigin: true,
        headers: { Referer: 'https://finance.sina.com.cn/' },
        rewrite: path => {
          const base = '/quotes_service/api/json_v2.php/MoneyFlow.ssl_bkzj_'
          const [group, code] = (path.split('/flow/')[1] ?? '0').split('/')
          if (group === 'trades') return `${base}ssggzj?page=${code}&num=3000&sort=symbol&asc=1&bankuai=&shichang=`
          if (code) return `${base}zjlrqs?page=1&num=60&sort=opendate&asc=0&bankuai=${group}%2F${code}`
          return `${base}bk?page=1&num=3000&sort=netamount&asc=0&fenlei=${group}`
        },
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
