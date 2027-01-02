// Read-only view input only: never turn framing into a selection or edit.
// Bind DOM targets to the exact current canvas and current graph layer.
const nodeSelector='article[data-node-id]'
const controls='input,textarea,button,select,label,a,[contenteditable=true],[role=button],[data-port-id],[role=dialog],dialog,[role=menu]'
const plain=e=>e?.isTrusted===true&&!e.defaultPrevented&&!e.isComposing&&e.keyCode!==229&&!e.ctrlKey&&!e.metaKey&&!e.altKey&&!e.shiftKey
function currentRoot(s){
  return Boolean(s?.root?.isConnected&&s.viewport?.isConnected&&s.root.parentElement===s.viewport&&Array.isArray(s.nodes))
}
function currentArticle(target,s){
  if(!currentRoot(s)||!target?.closest||target.closest(controls))return null
  const article=target.closest(nodeSelector),anchor=article?.parentElement
  return article?.isConnected&&anchor?.matches('.node-anchor[data-node-id]')&&anchor.parentElement===s.root&&
    anchor.dataset.nodeId===article.dataset.nodeId&&s.nodes.some(n=>n.id===article.dataset.nodeId)?article:null
}
export function isReadonlyFocusKey(e,s,focused){
  if(!plain(e)||e.type!=='keydown'||e.key?.toLowerCase()!=='f'||!currentRoot(s)||e.target!==focused)return false
  if(focused===s.viewport)return true
  const article=currentArticle(focused,s)
  return Boolean(article&&article===focused&&article.dataset.nodeId===s.selected)
}
export function isReadonlyFocusClick(e,s){
  return Boolean(plain(e)&&e.type==='click'&&e.button===0&&e.detail>0&&currentArticle(e.target,s))
}
