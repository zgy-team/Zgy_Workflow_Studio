import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'
import { resolve } from 'node:path'
import { readFileSync } from 'node:fs'
import { verifyKitBuild } from './build/kit-identity.mjs'
const lock = JSON.parse(readFileSync(new URL('./kit-lock.json', import.meta.url), 'utf8'))
verifyKitBuild(fileURLToPath(new URL('../../.ui-kit-web-cache/', import.meta.url)), lock)
const { productVersion } = JSON.parse(readFileSync(new URL('./src/snapshot.json', import.meta.url), 'utf8'))
const resourceVersion = process.env.STUDIO_WEB_RESOURCE_VERSION
if (resourceVersion !== undefined && (!/^web-[1-9][0-9]{0,8}$/.test(resourceVersion) || resourceVersion !== resourceVersion.trim())) {
  throw new Error('STUDIO_WEB_RESOURCE_VERSION must be an independent web-N version')
}

const kit = fileURLToPath(new URL('../../.ui-kit-web-cache/web/packages/', import.meta.url))
export default defineConfig({
  base: './', plugins: [vue(), {
    name: 'studio-build-identity',
    transformIndexHtml() {
      return [
        ['studio-product-version', productVersion],
        ['studio-ui-kit-version', lock.version],
        ['studio-ui-kit-commit', lock.commit],
        ...(resourceVersion === undefined ? [] : [['studio-resource-version', resourceVersion]])
      ].map(([name, content]) => ({ tag: 'meta', attrs: { name, content }, injectTo: 'head' }))
    }
  }],
  resolve: { dedupe: ['vue'], alias: [
    {find: '@zgy-ui/vue/styles.css', replacement: resolve(kit, 'vue/dist/zgy-ui.css')},
    {find: '@zgy-ui/vue', replacement: resolve(kit, 'vue/dist/index.js')},
    {find: '@zgy-ui/tokens', replacement: resolve(kit, 'tokens/dist/index.js')}
  ] },
  build: { outDir: 'dist', emptyOutDir: true }
})
