// Explicit developer-only trusted local build; ordinary dist is untouched.
import assert from 'node:assert/strict'
import {readFile,readdir,copyFile} from 'node:fs/promises'
import {resolve,join} from 'node:path'
import {existsSync} from 'node:fs'
import {fileURLToPath} from 'node:url'
import {build} from 'vite'
import config from '../vite.config.js'
const web=fileURLToPath(new URL('../',import.meta.url)),root=resolve(web,'../..')
assert.equal(await readFile(join(root,'.p4-owner-dev'),'utf8'),'developer-safe-close')
const args=process.argv.slice(2)
assert(args.length===0||(args.length===1&&args[0]==='--staged'),'only --staged is supported')
const staged=args.length===1,output=join(web,staged?'owner-dev-dist.stage':'owner-dev-dist')
if(staged)assert(!existsSync(output),'Existing staging folder: preserve it and resolve the previous build first')
const marker='__STUDIO_DEV_OWNER_CLOSE__',needle='function warnClose(e){'
const source=await readFile(new URL('./owner-dev-page.js',import.meta.url),'utf8')
assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker))
for(const asset of (await readdir(join(web,'dist/assets'))).filter(p=>p.endsWith('.js')))
 assert(!(await readFile(join(web,'dist/assets',asset),'utf8')).includes(marker))
await build({...config,configFile:false,root:web,plugins:[{name:'explicit-owner-dev',enforce:'pre',transform(code,id){
 if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){
  assert.equal(code.split(needle).length,2)
  return code.replace(needle,source+'\n'+needle)
 }
},transformIndexHtml(){return [{tag:'meta',attrs:{name:'studio-owner-dev',content:'enabled'},injectTo:'head'}]}},...config.plugins],build:{...config.build,outDir:output,emptyOutDir:true}})
const kit=join(root,'.ui-kit-web-cache')
await copyFile(join(kit,'LICENSE'),join(output,'UI-KIT-LICENSE.txt'))
await copyFile(join(web,'node_modules/vue/LICENSE'),join(output,'VUE-LICENSE.txt'))
if(existsSync(join(kit,'NOTICE')))await copyFile(join(kit,'NOTICE'),join(output,'UI-KIT-NOTICE.txt'))
console.log('Developer-only bundle: '+(staged?'owner-dev-dist.stage':'owner-dev-dist')+' (ordinary dist unchanged)')
