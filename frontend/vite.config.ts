import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src'),
    },
  },
  server: {
    port: 3000,
    host: '127.0.0.1',
    proxy: {
      '^/api/.*': {
        target: 'http://127.0.0.1:8090',
        changeOrigin: true,
        secure: false,
        rewrite: (path) => path
      },
      '^/ws(?:/.*)?$': {
        target: 'http://127.0.0.1:8090',
        ws: true,
        changeOrigin: true
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    rollupOptions: {
      output: {
        manualChunks: {
          vue: ['vue', 'vue-router', 'pinia'],
          element: ['element-plus'],
          vendor: ['axios', 'dayjs']
        }
      }
    }
  },
})
