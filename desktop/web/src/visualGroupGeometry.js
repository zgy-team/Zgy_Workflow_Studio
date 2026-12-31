// Resolve group membership only when the graph/layout structure changes.
// Keep the actual reactive node objects so each individual group subscribes
// to its own member coordinates rather than an all-groups geometry pass.
export function visualGroupRows(groups,positions,previous=[]){
 const prior=new Map(previous.map(row=>[row.group.id,row]))
 const rows=[]
 for(const group of groups){
   const members=group.nodeIds.map(id=>positions.get(id)).filter(Boolean)
   if(!members.length)continue
   const old=prior.get(group.id)
   rows.push(old?.group===group&&old.members.length===members.length&&
     old.members.every((node,i)=>node===members[i])?old:{group,members})
 }
 if(previous.length===rows.length&&previous.every((row,i)=>row===rows[i]))return previous
 return rows
}

// Preserve the existing workspace-space visual formula and its fallbacks.
// Equal styles are stable even when a structural height snapshot is replaced.
export function visualGroupStyle(members,heightFor,previous){
 const x=Math.min(...members.map(n=>n.x))-14,y=Math.min(...members.map(n=>n.y))-38
 const right=Math.max(...members.map(n=>n.x))+248+14
 const bottom=Math.max(...members.map(n=>n.y+(heightFor(n.id)||130)))+14
 const style={transform:'translate3d('+x+'px,'+y+'px,0)',width:(right-x)+'px',height:(bottom-y)+'px'}
 if(previous?.transform===style.transform&&previous.width===style.width&&previous.height===style.height)return previous
 return style
}
