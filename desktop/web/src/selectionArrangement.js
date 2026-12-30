// 仅计算目标位置；调用方负责用一个带 revision 的事务保存所有变化。
export const arrangements = [
  ['left','左对齐'],['right','右对齐'],['top','顶对齐'],['bottom','底对齐'],
  ['horizontal','水平等间距'],['vertical','垂直等间距']
]
export function arrangeNodes(rows,mode) {
  const spread=mode==='horizontal'||mode==='vertical'
  if(!arrangements.some(([key])=>key===mode)||rows.length<(spread?3:2))return []
  if(rows.some(r=>![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.width<=0||r.height<=0))
    throw Error('节点尺寸尚未就绪，请稍后重试')
  const horizontal=['left','right','horizontal'].includes(mode)
  const axis=horizontal?'x':'y',size=horizontal?'width':'height'
  const ops=[]
  function move(row,value){
    if(Math.abs(row[axis]-value)<0.0001)return
    ops.push({kind:'move',id:row.id,x:row.x,y:row.y,[axis]:value})
  }
  if(spread){
    // 坐标相同按持久 ID 排序，不依赖点选先后。首尾外框固定。
    const sorted=[...rows].sort((a,b)=>a[axis]-b[axis]||(a.id<b.id?-1:a.id>b.id?1:0))
    const first=sorted[0],last=sorted.at(-1)
    const gap=(last[axis]-first[axis]-sorted.slice(0,-1).reduce((s,r)=>s+r[size],0))/(sorted.length-1)
    if(gap < -0.0001)throw Error('选区空间不足，无法保持首尾节点并避免重叠。请先拉开首尾节点')
    let cursor=first[axis]+first[size]+gap
    for(const r of sorted.slice(1,-1)){move(r,cursor);cursor+=r[size]+gap}
  }else{
    const end=mode==='right'||mode==='bottom'
    const boundary=end?Math.max(...rows.map(r=>r[axis]+r[size])):Math.min(...rows.map(r=>r[axis]))
    for(const row of rows)move(row,boundary-(end?row[size]:0))
  }
  if(ops.length>64)throw Error('单次最多移动 64 个节点，请缩小选区后重试')
  return ops
}
export function measureSelection(workspace,nodes,ids,zoom){
  const wanted=new Set(ids),boxes=new Map()
  for(const el of workspace.querySelectorAll('article[data-node-id]')){
    if(!wanted.has(el.dataset.nodeId))continue
    const rect=el.getBoundingClientRect()
    // DOMRect 含画布缩放，恢复 CSS 布局单位，消除浮点变换噪声。
    const logical=n=>Math.round(n/zoom*64)/64
    boxes.set(el.dataset.nodeId,{width:logical(rect.width),height:logical(rect.height)})
  }
  const rows=nodes.filter(n=>wanted.has(n.id)).map(n=>({...n,...boxes.get(n.id)}))
  if(rows.length!==wanted.size)throw Error('选区已改变，请重新选择节点')
  return rows
}
