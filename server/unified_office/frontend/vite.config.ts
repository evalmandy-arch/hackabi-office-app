import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import frappeui from 'frappe-ui/vite'
import { fileURLToPath } from 'node:url'
import path from 'node:path'

const here = path.dirname(fileURLToPath(import.meta.url))
const frappeBuild = process.env.BUILD_TARGET !== 'native'

export default defineConfig({
  plugins: [frappeui(), vue()],
  base: frappeBuild ? '/assets/unified_office/frontend/' : './',
  resolve: { alias: { '@': path.resolve(here, 'src') } },
  build: {
    outDir: frappeBuild ? path.resolve(here, '../unified_office/public/frontend') : path.resolve(here, 'dist'),
    emptyOutDir: true,
    manifest: true,
    rollupOptions: { output: { entryFileNames: 'assets/[name].js', chunkFileNames: 'assets/[name]-[hash].js', assetFileNames: 'assets/[name][extname]' } }
  },
  server: { port: 5173, strictPort: true }
})
