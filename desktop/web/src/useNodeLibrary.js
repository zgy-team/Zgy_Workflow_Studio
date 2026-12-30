import { computed, ref, watch } from 'vue'

const KEY = 'zgy.workflow-studio.node-favorites.v1'
const LIMIT = 1000
const validPin = ([host, source, ref, sha]) =>
  ['maya','blender'].includes(host) && typeof ref === 'string' &&
  /^[^@\s]{1,160}@[^@\s]{1,48}$/.test(ref) &&
  (source === 'builtin' ? sha === '' : ['installed','embedded'].includes(source) && typeof sha === 'string' && /^[a-f0-9]{64}$/.test(sha))
const categoryOf = m => m.category || '未分类'
// Allow a third-party category literally named "all" without shadowing the reset option.
const categoryValue = name => name === 'all' || name.startsWith(':') ? ':'+name : name
function readFavorites() {
  const raw = window.localStorage.getItem(KEY)
  if (!raw) return new Set()
  if (raw.length > 512000) throw Error()
  const entries = JSON.parse(raw)
  if (!Array.isArray(entries) || entries.length > LIMIT) throw Error()
  return new Set(entries.filter(p => Array.isArray(p) && p.length === 4 && validPin(p)).map(p => JSON.stringify(p)))
}

export function useNodeLibrary({host,search,builtins,installed,embedded,requestPreferences}) {
  const category = ref('all'), onlyFavorites = ref(false), storageNotice = ref('')
  let initial
  try {initial=requestPreferences?new Set():readFavorites()} catch {initial=new Set(); storageNotice.value='无法读取本机收藏，暂时显示为空。'}
  const pins=ref(initial), favoriteBusy=ref(false)
  function accept(pinsDocument) {
    if (!Array.isArray(pinsDocument) || pinsDocument.length>LIMIT ||
      !pinsDocument.every(p=>Array.isArray(p)&&p.length===4&&validPin(p))) throw Error('本机收藏响应格式不正确')
    pins.value=new Set(pinsDocument.map(p=>JSON.stringify(p)))
  }
  if(requestPreferences) {
    favoriteBusy.value=true
    requestPreferences('favorites-list').then(result=>accept(result.pins))
      .catch(e=>{storageNotice.value='无法读取本机收藏：'+e.message})
      .finally(()=>{favoriteBusy.value=false})
  }
  const identity=(m,source)=>{
    const pin=[host.value,source,m.ref,source==='builtin'?'':m.sha256]
    return validPin(pin)?JSON.stringify(pin):null
  }
  const isFavorite=(m,source)=>pins.value.has(identity(m,source))
  async function toggleFavorite(m,source){
    const key=identity(m,source)
    if(!key||favoriteBusy.value)return
    if(requestPreferences){
      favoriteBusy.value=true
      try{
        const value=await requestPreferences('favorite-set',undefined,{pin:JSON.parse(key),selected:!pins.value.has(key)})
        accept(value.pins);storageNotice.value=''
      }catch(e){storageNotice.value='未确认收藏变更：'+e.message}
      finally{favoriteBusy.value=false}
      return
    }
    const next=new Set(pins.value)
    if(next.has(key))next.delete(key)
    else if(next.size<LIMIT)next.add(key)
    else {storageNotice.value='已达到收藏上限，请先取消部分收藏。';return}
    pins.value=next
    try {
      window.localStorage.setItem(KEY,JSON.stringify([...next].map(k=>JSON.parse(k))))
      storageNotice.value=''
    } catch {storageNotice.value='无法保存到本机，本次收藏仅在当前页面有效。'}
  }
  const allowed=computed(()=>builtins.filter(m=>m.enabled&&m.visible&&(!m.hosts.length||m.hosts.includes(host.value))))
  // Dynamic catalogs are already filtered by the authoring service for the active DCC.
  const categories=computed(()=>[...new Set([...allowed.value,...installed.value,...embedded.value].map(categoryOf))].sort((a,b)=>a.localeCompare(b,'zh-CN')))
  watch(host,()=>{category.value='all'})
  watch(categories,list=>{if(category.value!=='all'&&!list.some(c=>categoryValue(c)===category.value))category.value='all'})
  const matches=(m,source)=>(category.value==='all'||categoryValue(categoryOf(m))===category.value)&&(!onlyFavorites.value||isFavorite(m,source))&&
    [m.label,m.ref,m.category,m.dcc].join(' ').toLowerCase().includes(search.value.trim().toLowerCase())
  return {favoriteBusy,categoryValue,category,onlyFavorites,categories,storageNotice,isFavorite,toggleFavorite,
    filtered:computed(()=>allowed.value.filter(m=>matches(m,'builtin'))),
    filteredInstalled:computed(()=>installed.value.filter(m=>matches(m,'installed'))),
    filteredEmbedded:computed(()=>embedded.value.filter(m=>matches(m,'embedded')))}
}
