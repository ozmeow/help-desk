import { defineConfig } from 'vite'
import { demoApi } from './dev/demo-api.mjs'

export default defineConfig(({ mode }) => {
  const demo = mode === 'demo'
  const proxy = { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } }
  return {
    plugins: demo ? [demoApi()] : [],
    server: { host: '127.0.0.1', port: demo ? 5174 : 5173, strictPort: true, proxy: demo ? undefined : proxy },
    preview: { host: '127.0.0.1', port: 5173, strictPort: true, proxy },
  }
})
