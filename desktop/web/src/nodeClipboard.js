// Studio-local clipboard token/authority validation. No OS clipboard,
// localStorage, executable loading, or graph mutation.
const exact=(o,k)=>!!o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===k.length&&k.every(x=>Object.hasOwn(o,x))
const revision=x=>typeof x==='string'&&/^(?:stored|new):[a-f0-9]{64}$/.test(x)
const token=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x)
const host=x=>x==='maya'||x==='blender'
const id=x=>typeof x==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(x)
const ids=v=>Array.isArray(v)&&v.length>=1&&v.length<=128&&v.every(id)&&new Set(v).size===v.length
const coordinate=x=>Number.isInteger(x)&&x>=-100000&&x<=100000
export const clipboardTTL=30*60*1000
export const validClipboardCopy=v=>exact(v,['revision','ids'])&&revision(v.revision)&&ids(v.ids)
export const validClipboardPaste=v=>exact(v,['revision','clipboardToken','newIds','x','y'])&&revision(v.revision)&&token(v.clipboardToken)&&ids(v.newIds)&&coordinate(v.x)&&coordinate(v.y)
export function validClipboardCopyReceipt(value,workspace,extra){
 return validClipboardCopy(extra)&&exact(value,['api','workspace','revision','host','clipboardToken','count'])&&value.api===1&&value.workspace===workspace&&value.revision===extra.revision&&host(value.host)&&token(value.clipboardToken)&&value.count===extra.ids.length
}
export function validClipboardPasteReceipt(value,extra,workspace){
 if(!validClipboardPaste(extra)||typeof workspace!=='string'||!host(value?.host)||!workspace.startsWith(value.host+'-')||value.workspace!==workspace||value.clipboardToken!==extra.clipboardToken||!revision(value?.revision)||value.revision===extra.revision||!ids(value.pastedIds)||value.pastedIds.length!==extra.newIds.length||!value.pastedIds.every((v,i)=>v===extra.newIds[i])||!Array.isArray(value.graph?.nodes))return false
 const actual=value.graph.nodes.map(n=>n.id)
 return value.pastedIds.every(id=>actual.filter(v=>v===id).length===1)
}
// The anchor is interpreted at the time of the real keyboard action, in
// current viewport coordinates. Never clamp a bad placement to a different spot.
export function clipboardWorldAnchor({pointer,viewport,pan,zoom}){
 if(!viewport||![viewport.left,viewport.top,viewport.width,viewport.height,pan?.x,pan?.y,zoom].every(Number.isFinite)||viewport.width<=0||viewport.height<=0||zoom<=0)return null
 const within=pointer&&Number.isFinite(pointer.x)&&Number.isFinite(pointer.y)&&pointer.x>=viewport.left&&pointer.x<=viewport.left+viewport.width&&pointer.y>=viewport.top&&pointer.y<=viewport.top+viewport.height
 const local=within?{x:pointer.x-viewport.left,y:pointer.y-viewport.top}:{x:viewport.width/2,y:viewport.height/2}
 const x=Math.round((local.x-pan.x)/zoom),y=Math.round((local.y-pan.y)/zoom)
 return coordinate(x)&&coordinate(y)?{x,y}:null
}
export function clipboardNewIds(count,existing,uuid=()=>crypto.randomUUID()){
 if(!Number.isInteger(count)||count<1||count>128)return null
 const occupied=new Set(existing),out=[]
 for(let i=0;i<count;i++){const id='n_'+uuid().replaceAll('-','');if(!/^n_[a-f0-9]{32}$/.test(id)||occupied.has(id))return null;occupied.add(id);out.push(id)}
 return out
}
