import {computed,ref} from 'vue'
import {defaultAppearance,isAppearanceReceipt,isAppearanceChange,readPreviewAppearance,writePreviewAppearance} from './appearancePreferences.js'
// A single in-flight operation, no optimistic UI or auto replay. A failed or
// ambiguous write remains visibly unconfirmed; only explicit readback can
// restore controls. This does not clear admission's sticky write uncertainty.
export function useAppearance({request,isFrozen=()=>false,storage=()=>window.localStorage}={}){
 const state=ref({...defaultAppearance}),loading=ref(false),loaded=ref(false),notice=ref('')
 let disposed=false
 const disabled=computed(()=>loading.value||!loaded.value||isFrozen())
 function accept(value,change={}){
  if(!isAppearanceReceipt(value)||Object.keys(change).some(k=>value.appearance[k]!==change[k]))throw Error('外观设置结果未确认')
  state.value={...value.appearance};loaded.value=true;notice.value=''
 }
 async function load(){
  if(disposed||loading.value||isFrozen())return false
  loading.value=true;loaded.value=false
  try{
   const value=request?await request('appearance-get'):{api:1,appearance:readPreviewAppearance(storage())}
   if(disposed)return false
   accept(value);return true
  }catch(e){if(!disposed)notice.value='外观设置读取失败，保留当前效果。'+(e?.message?' '+e.message:'');return false}
  finally{if(!disposed)loading.value=false}
 }
 async function change(field,value){
  if(disposed||disabled.value)return false
  const extra={[field]:value}
  if(!isAppearanceChange(extra)||state.value[field]===value)return false
  loading.value=true
  try{
   const result=request?await request('appearance-set',undefined,extra):writePreviewAppearance(storage(),extra)
   if(disposed)return false
   accept(result,extra);return true
  }catch(e){if(!disposed){loaded.value=false;notice.value='外观保存未确认，保留当前效果；请重新读取。'+(e?.message?' '+e.message:'')}return false}
  finally{if(!disposed)loading.value=false}
 }
 return {state,theme:computed(()=>state.value.theme),quality:computed(()=>state.value.quality),loading,loaded,notice,disabled,load,change,dispose(){disposed=true}}
}
