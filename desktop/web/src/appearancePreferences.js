// Local per-project appearance is independent from graph revision/history.
// Authoring uses sidecar authority (stable across ports); offline preview may
// use this origin's localStorage only. Never mix the two persistence paths.
export const appearanceThemes=Object.freeze([
 Object.freeze({value:'liquid-dark',label:'液态玻璃'}),Object.freeze({value:'daiqing-dark',label:'黛青 · 扁平'}),Object.freeze({value:'heritage',label:'国风 · 扁平'})
])
export const appearanceQualities=Object.freeze([
 Object.freeze({value:'full',label:'完整效果'}),Object.freeze({value:'minimal',label:'流畅优先'})
])
export const defaultAppearance=Object.freeze({theme:'liquid-dark',quality:'full'})
export const appearanceStorageKey='studio.preview.appearance.v1'
const hasExact=(o,keys)=>!!o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k))
export function isAppearance(value){
 return hasExact(value,['theme','quality'])&&appearanceThemes.some(o=>o.value===value.theme)&&appearanceQualities.some(o=>o.value===value.quality)
}
export function isAppearanceReceipt(value){
 return hasExact(value,['api','appearance'])&&value.api===1&&isAppearance(value.appearance)
}
export function isAppearanceChange(extra){
 if(hasExact(extra,['theme']))return appearanceThemes.some(o=>o.value===extra.theme)
 if(hasExact(extra,['quality']))return appearanceQualities.some(o=>o.value===extra.quality)
 return false
}
export function readPreviewAppearance(storage){
 const raw=storage.getItem(appearanceStorageKey)
 if(raw===null)return {...defaultAppearance}
 if(raw.length>4096)throw Error('预览外观配置超过大小限制')
 const value=JSON.parse(raw)
 if(!isAppearanceReceipt(value))throw Error('预览外观配置格式不正确')
 return {...value.appearance}
}
export function writePreviewAppearance(storage,change){
 if(!isAppearanceChange(change))throw Error('外观设置无效')
 const next={...readPreviewAppearance(storage),...change},wire=JSON.stringify({api:1,appearance:next})
 storage.setItem(appearanceStorageKey,wire)
 if(storage.getItem(appearanceStorageKey)!==wire)throw Error('预览外观保存结果未确认')
 return {api:1,appearance:next}
}
