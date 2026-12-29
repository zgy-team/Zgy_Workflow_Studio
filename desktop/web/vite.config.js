import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'
import { resolve } from 'node:path'
const kit = fileURLToPath(new URL('../../.ui-kit-web-cache/web/packages/', import.meta.url))
export default defineConfig({
  base: './', plugins: [vue()],
  resolve: { dedupe: ['vue'], alias: [
    {find: '@zgy-ui/vue/styles.css', replacement: resolve(kit, 'vue/dist/zgy-ui.css')},
    {find: '@zgy-ui/vue', replacement: resolve(kit, 'vue/dist/index.js')},
    {find: '@zgy-ui/tokens', replacement: resolve(kit, 'tokens/dist/index.js')}
  ] },
  build: { outDir: 'dist', emptyOutDir: true }
})
