// Builds an isolated CI-only App. Never run using the repository's normal dist
// or use this bundle as a signed/production resource.
import assert from 'node:assert/strict'
import {readFile,readdir,stat} from 'node:fs/promises'
import {resolve,join} from 'node:path'
import {fileURLToPath} from 'node:url'
import {build} from 'vite'
import config from '../vite.config.js'

const web=fileURLToPath(new URL('../',import.meta.url))
const root=resolve(web,'../..')
assert(['isolated-checkpoint','isolated-negative-checkpoint','isolated-successful-close'].includes(await readFile(join(root,'.p4-owner-window-fixture'),'utf8')))
const marker='__STUDIO_TEST_ONLY_OWNER_CHECKPOINT__'
const needle='function warnClose(e){'
// The fixture deliberately enqueues one synthetic fixed translate into the
// real actor, not a fake HTTP reply or a user pointer event. Pending is sampled
// synchronously before that actor's first await; exactly one operation drains.
const fixture=`
let ownerFixtureUsed=false,ownerFixtureChallenge=null,ownerFixtureDrained=false,ownerFixtureHeldQuery=null
let ownerFixtureVariant=null,ownerFixtureRevision=null,ownerFixtureConfirmed=false
const ownerFixtureClean=s=>s.workspace==='maya-fbx'&&s.mode==='memory'&&/^(stored|new):[a-f0-9]{64}$/.test(s.revision)&&
    !s.pending&&!s.undurable&&!s.active&&!s.busy&&!s.drafts&&!s.unknown&&!s.fault
Object.defineProperty(window,'${marker}',{value:async(challenge,variant='checkpoint')=>{
 if(!['checkpoint','negative'].includes(variant)||ownerFixtureUsed||window.top!==window||!/^[a-f0-9]{32}$/.test(challenge))return
 ownerFixtureUsed=true
 ownerFixtureChallenge=challenge
 ownerFixtureVariant=variant
 const until=performance.now()+5000
 while(!ownerFixtureClean(trustedCloseContext.readState())&&performance.now()<until)await new Promise(r=>setTimeout(r,20))
 const before=trustedCloseContext.readState()
 if(!ownerFixtureClean(before)||!gestures.enqueue(before.workspace,{kind:'translate',ids:['source'],dx:17,dy:9}))return
 const pending=trustedCloseContext.readState()
 trustedCloseContext.freeze(true)
 if(pending.pending!==1||pending.undurable!==1||!await trustedCloseContext.drain())return
 const after=trustedCloseContext.readState()
 if(!ownerFixtureClean(after)||after.revision===before.revision||!after.revision.startsWith('stored:'))return
 ownerFixtureDrained=true
 ownerFixtureRevision=after.revision
 const query=new URLSearchParams({workspace:after.workspace,old:before.revision,revision:after.revision})
 if(variant==='negative'){
  // Emit a real wrong-challenge navigation with the true drained checkpoint.
  // Hold the correctly bound receipt; native alone decides when to ask for
  // its deliberately late delivery. Never produce a fake clean checkpoint.
  ownerFixtureHeldQuery=query.toString()
  const wrong=(challenge[0]==='0'?'1':'0')+challenge.slice(1)
  location.assign('/__studio_fixture_checkpoint_'+wrong+'?'+query)
 }else location.assign('/__studio_fixture_checkpoint_'+challenge+'?'+query)
},configurable:false,writable:false})
Object.defineProperty(window,'${marker}_LATE',{value:(challenge)=>{
 if(!ownerFixtureDrained||challenge!==ownerFixtureChallenge||ownerFixtureHeldQuery===null||
    !authoringAdmission.snapshot().frozen)return
 const query=ownerFixtureHeldQuery;ownerFixtureHeldQuery=null
 location.assign('/__studio_fixture_checkpoint_'+challenge+'?'+query)
},configurable:false,writable:false})
Object.defineProperty(window,'${marker}_CONFIRM',{value:(challenge,confirmation)=>{
 // Re-read real App state only after native requests a second independent
 // challenge. Frozen/clean evidence is not an authorization to close.
 if(!ownerFixtureDrained||ownerFixtureVariant!=='checkpoint'||ownerFixtureConfirmed||
    challenge!==ownerFixtureChallenge||!/^[a-f0-9]{32}$/.test(confirmation)||confirmation===challenge||
    !authoringAdmission.snapshot().frozen)return
 const state=trustedCloseContext.readState()
 if(!ownerFixtureClean(state)||state.revision!==ownerFixtureRevision)return
 ownerFixtureConfirmed=true
 const query=new URLSearchParams({workspace:state.workspace,revision:state.revision})
 location.assign('/__studio_fixture_confirmed_'+challenge+'_'+confirmation+'?'+query)
},configurable:false,writable:false})
Object.defineProperty(window,'${marker}_RELEASE',{value:(challenge)=>{
 if(!ownerFixtureDrained||challenge!==ownerFixtureChallenge||!authoringAdmission.snapshot().frozen)return
 ownerFixtureDrained=false
 trustedCloseContext.freeze(false)
 if(!authoringAdmission.snapshot().frozen)location.assign('/__studio_fixture_released_'+challenge)
},configurable:false,writable:false})
`
assert(!(await readFile(join(web,'src/App.vue'),'utf8')).includes(marker))
const original=join(web,'dist')
for(const asset of (await readdir(join(original,'assets'))).filter(p=>p.endsWith('.js')))
 assert(!(await readFile(join(original,'assets',asset),'utf8')).includes(marker),'normal dist must exclude the test hook')
await build({...config,configFile:false,root:web,plugins:[{name:'isolated-owner-checkpoint',enforce:'pre',transform(code,id){
 if(id.endsWith('/App.vue')||id.endsWith('\\App.vue')){
  assert.equal(code.split(needle).length,2,'App fixture hook moved')
  return code.replace(needle,fixture+'\n'+needle)
 }
}},...config.plugins],build:{...config.build,outDir:join(web,'owner-checkpoint-test-dist'),emptyOutDir:true}})
const built=join(web,'owner-checkpoint-test-dist/assets')
assert((await Promise.all((await readdir(built)).filter(p=>p.endsWith('.js')).map(p=>readFile(join(built,p),'utf8')))).some(s=>s.includes(marker)))
assert((await stat(join(web,'owner-checkpoint-test-dist/index.html'))).isFile())
console.log('isolated test fixture built; regular dist unchanged')
