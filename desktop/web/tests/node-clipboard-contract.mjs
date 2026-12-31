import assert from 'node:assert/strict'
import {createAuthoringAdmission} from '../src/authoringAdmission.js'
import {validClipboardCopy,validClipboardPaste,validClipboardCopyReceipt,validClipboardPasteReceipt,clipboardWorldAnchor,clipboardNewIds} from '../src/nodeClipboard.js'
const rev='stored:'+'1'.repeat(64),next='stored:'+'2'.repeat(64),token='a'.repeat(64),copy={revision:rev,ids:['source','output']},paste={revision:rev,clipboardToken:token,newIds:['a','b'],x:12,y:-5}
const cr={api:1,workspace:'maya-fbx',revision:rev,host:'maya',clipboardToken:token,count:2}
assert(validClipboardCopy(copy));assert(!validClipboardCopy({...copy,ids:['source','source']}));assert(!validClipboardCopy({...copy,foo:1}))
assert(validClipboardPaste(paste));assert(!validClipboardPaste({...paste,x:100001}));assert(!validClipboardPaste({...paste,newIds:['a','a']}))
assert(validClipboardCopyReceipt(cr,'maya-fbx',copy));assert(!validClipboardCopyReceipt({...cr,count:1},'maya-fbx',copy));assert(!validClipboardCopyReceipt(cr,'maya-blank',copy))
const state={api:1,workspace:'maya-blank',clipboardToken:token,revision:next,host:'maya',graph:{schema:2,nodes:[{id:'a'},{id:'b'}],edges:[],composites:[]},layout:{groups:[],notes:[]},canUndo:true,canRedo:false,modules:[],embedded:[],moduleLibraryConfigured:false,pastedIds:['a','b']}
assert(validClipboardPasteReceipt(state,paste,'maya-blank'));assert(!validClipboardPasteReceipt({...state,pastedIds:['b','a']},paste,'maya-blank'));assert(!validClipboardPasteReceipt(state,paste,'blender-blank'));assert(!validClipboardPasteReceipt({...state,workspace:'maya-fbx'},paste,'maya-blank'));assert(!validClipboardPasteReceipt({...state,clipboardToken:'b'.repeat(64)},paste,'maya-blank'));assert(!validClipboardPasteReceipt({...state,revision:rev},paste,'maya-blank'))
const basis={viewport:{left:20,top:40,width:100,height:80},pan:{x:5,y:-8},zoom:.5}
assert.deepEqual(clipboardWorldAnchor({...basis,pointer:{x:50,y:60}}),{x:50,y:56})
assert.deepEqual(clipboardWorldAnchor({...basis,pointer:{x:500,y:60}}),{x:90,y:96})
assert.equal(clipboardWorldAnchor({...basis,zoom:0}),null)
let i=0;const fresh=clipboardNewIds(2,[],()=>String(++i).padStart(32,'0'));assert.equal(new Set(fresh).size,2);assert.equal(clipboardNewIds(2,[fresh[0]],()=>String(1).padStart(32,'0')),null)
let calls=[],bad=false
const admission=createAuthoringAdmission(async(action,workspace,extra)=>{calls.push([action,workspace,extra]);return action==='clipboard-copy'?cr:bad?{...state,pastedIds:['b','a']}:state})
await admission.ordinary('clipboard-copy','maya-fbx',copy);assert.equal(admission.snapshot().ordinaryWrites,0)
await admission.ordinary('clipboard-paste','maya-blank',paste);assert(!admission.snapshot().ordinaryUnknown)
bad=true;await assert.rejects(admission.ordinary('clipboard-paste','maya-blank',paste),/未确认/);assert(admission.snapshot().ordinaryUnknown)
const count=calls.length;await assert.rejects(admission.ordinary('clipboard-paste','maya-blank',{...paste,newIds:['a','a']}));assert.equal(calls.length,count)
admission.freeze(true);await assert.rejects(admission.ordinary('clipboard-copy','maya-fbx',copy),/关闭检查/);await assert.rejects(admission.ordinary('clipboard-paste','maya-blank',paste),/关闭检查/)
console.log('clipboard exact requests/receipt/anchor/new ID/ordinary admission and freeze contract pass')

const false400=createAuthoringAdmission(async()=>{throw Object.assign(Error('proxy false 400'),{status:400})});await assert.rejects(false400.ordinary('clipboard-paste','maya-blank',paste),/false 400/);assert(false400.snapshot().ordinaryUnknown)
