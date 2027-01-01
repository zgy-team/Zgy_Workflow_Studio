// Read only the already admitted saved definition and its exact normalized
// instance in the immediate parent layer. Never consult drafts or infer
// current values from the children (several targets can share one formal).
import {sameJson} from './edgeSelection.js'
const sha=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v)
const refOf=m=>m.module_id+'@'+m.version
const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v)
const owns=(o,k)=>Object.hasOwn(o,k)
const text=v=>typeof v==='string'&&!/[\0\r\n]/.test(v)
// Python str.strip() whitespace, including the C0 separators and NEL;
// U+FEFF is NOT whitespace in Python. Preserve original text exactly.
const nonPythonWhitespace=/[^\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]/
const integer=v=>Number.isInteger(v)&&Math.abs(v)<=1000000
function validValue(kind,v){
 switch(kind){
 case 'host':return v==='maya'||v==='blender'
 case 'source':case 'directory':case 'string':return text(v)
 case 'strings':return Array.isArray(v)&&v.every(s=>text(s)&&nonPythonWhitespace.test(s))
 case 'frames':return v===null||Array.isArray(v)&&v.length===2&&v.every(integer)
 case 'boolean':return typeof v==='boolean'
 case 'options':return object(v)
 case 'integer':return integer(v)
 case 'number':return typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=1000000
 default:return false
 }
}
const unique=(rows,key)=>new Set(rows.map(row=>row[key])).size===rows.length
const key=v=>typeof v==='string'&&/^[a-z][a-z0-9_]{0,63}$/.test(v)
const id=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(v)
export const COMPOSITE_DEFINITION_PAGE_SIZE=16
function pinned(root,ref){
 const matches=root.composites.filter(m=>m&&refOf(m)===ref)
 if(matches.length!==1)return null
 const raw=matches[0]
 if(raw.schema!==2||!sha(raw.sha256)||!Array.isArray(raw.steps)||!raw.steps.length||raw.steps.length>128||
    !raw.steps.every(s=>s&&id(s.id))||!unique(raw.steps,'id')||!Array.isArray(raw.parameters)||
    raw.parameters.length>128||!raw.parameters.every(p=>p&&key(p.key))||!unique(raw.parameters,'key'))return null
 return raw
}
function matchesDetail(raw,detail,revision,path){
 if(!detail||detail.api!==1||detail.revision!==revision||!sameJson(detail.path,path)||
    detail.ref!==refOf(raw)||detail.sha256!==raw.sha256||
    !['inputs','outputs','bindings'].every(k=>Array.isArray(raw[k])&&sameJson(raw[k],detail[k]))||
    !Array.isArray(detail.graph?.nodes)||detail.graph.nodes.length!==raw.steps.length||!detail.graph.nodes.every(n=>n&&id(n.id))||
    !unique(detail.graph.nodes,'id')||!Array.isArray(detail.modules)||!detail.modules.every(m=>m&&typeof m.ref==='string')||
    detail.modules.length!==new Set(raw.steps.map(s=>s.ref)).size||!unique(detail.modules,'ref'))return false
 return raw.steps.every(s=>detail.graph.nodes.some(n=>n.id===s.id&&n.ref===s.ref)&&detail.modules.some(m=>m.ref===s.ref))
}
function verifiedBindings(raw,receipt){
 const formals=new Map(raw.parameters.map(p=>[p.key,p]))
 const steps=new Map(raw.steps.map(s=>[s.id,s])),seen=new Set(),covered=new Set(),bindings=[]
 const modules=new Map(receipt.modules.map(m=>[m.ref,m]))
 for(const b of raw.bindings){
   if(!b||!formals.has(b.parameter)||!steps.has(b.step_id)||!key(b.field))return null
   const marker=b.step_id+'.'+b.field
   const ref=steps.get(b.step_id).ref,spec=modules.get(ref),fields=spec?.parameters
   if(!Array.isArray(fields)||seen.has(marker))return null
   const target=fields.filter(p=>p&&p.key===b.field)
   if(target.length!==1||target[0].kind!==formals.get(b.parameter).kind)return null
   seen.add(marker);covered.add(b.parameter)
   bindings.push({parameter:b.parameter,stepId:b.step_id,field:b.field,ref})
 }
 if(covered.size!==formals.size)return null
 return bindings
}
export function compositeDefinition(root,layers,detail,revision){
 if(!root||!detail||!Array.isArray(root.composites)||!Array.isArray(root.nodes)||!Array.isArray(layers)||
    !Array.isArray(detail.path)||detail.path.length<1||detail.path.length>8||!detail.path.every(id)||
    layers.length!==detail.path.length||layers[0]?.graph!==root||layers[0].detail)return null
 // Follow the admitted path through the real stack rather than trusting a
 // detached parent projection. Each hop must identify the same pinned raw
 // definition, instance, and API receipt; no alternate sibling or stale layer.
 let raw=null,owner=null,bindings=null
 for(let i=0;i<detail.path.length;i++){
   const layer=layers[i],entered=i+1<layers.length?layers[i+1]?.detail:detail
   if(!Array.isArray(layer?.graph?.nodes))return null
   if(i){
     if(!layer.detail||!sameJson(layer.detail.graph,layer.graph))return null
     const expectedStep=raw.steps.filter(s=>s.id===detail.path[i])
     if(expectedStep.length!==1||expectedStep[0].ref!==entered?.ref)return null
     const deps=raw.dependencies?.filter(d=>d.ref===entered.ref)
     if(deps?.length!==1||deps[0].sha256!==entered.sha256)return null
   }
   const owners=layer.graph.nodes.filter(node=>node&&node.id===detail.path[i])
   if(owners.length!==1||owners[0].ref!==entered?.ref||!object(owners[0].params))return null
   owner=owners[0];raw=pinned(root,owner.ref)
   if(!raw||!matchesDetail(raw,entered,revision,detail.path.slice(0,i+1)))return null
   bindings=verifiedBindings(raw,entered)
   if(!bindings)return null
 }
 const values=owner.params
 // Don't substitute defaults for missing owner fields: normalized saved
 // values must be present even when the value itself is false/null/empty.
 if(Object.keys(values).length!==raw.parameters.length)return null
 const rows=[]
 for(const p of raw.parameters){
   if(!owns(p,'default')||!owns(values,p.key)||typeof p.label!=='string'||
      !validValue(p.kind,p.default)||!validValue(p.kind,values[p.key]))return null
   rows.push({key:p.key,label:p.label,kind:p.kind,description:p.description,defaultValue:p.default,currentValue:values[p.key]})
 }
 return {ref:detail.ref,sha256:detail.sha256,path:[...detail.path],rows,bindings}
}
