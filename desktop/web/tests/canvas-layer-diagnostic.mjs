// Optional CDP diagnostics. This module is never imported by production Web UI.
// The reported paint clip areas may overlap; they are not GPU time or VRAM.
const MAX_LAYERS = 4096
const MAX_PAINTS = 1000000
const MAX_REASON_SAMPLES = 48

function category(name, attrs) {
  const cls = new Set((attrs.class || '').split(/\s+/))
  if (cls.has('zgy-gnode')) return 'node-card'
  if (cls.has('node-anchor')) return 'node-anchor'
  if (name === 'svg' && cls.has('wires')) return 'wire-svg'
  if (cls.has('zgy-gedge')) return 'wire-edge'
  if (cls.has('workspace')) return 'workspace'
  if (cls.has('viewport')) return 'viewport'
  if (cls.has('topbar')) return 'toolbar'
  return 'other-dom'
}
export function mapSnapshot(snapshot) {
  const mapped = new Map()
  for (const document of snapshot.documents) {
    const nodes = document.nodes, strings = snapshot.strings
    nodes.backendNodeId.forEach((id, i) => {
      const name = strings[nodes.nodeName[i]]?.toLowerCase() || ''
      const attrs = {}
      const pairs = nodes.attributes?.[i] || []
      for (let at = 0; at + 1 < pairs.length; at += 2) {
        const key = strings[pairs[at]]
        if (key === 'class' || key === 'data-node-id') attrs[key] = strings[pairs[at + 1]]
      }
      mapped.set(id, { category: category(name, attrs), name, nodeId: attrs['data-node-id'] || null })
    })
  }
  return mapped
}
export async function createLayerDiagnostic(cdp) {
  let current = [], stage = null
  const stages = {}
  await cdp.send('DOM.enable')
  cdp.on('LayerTree.layerTreeDidChange', ({layers}) => {
    if (!Array.isArray(layers)) return
    current = layers
    if (!stage) return
    stage.treeEvents++
    for (const item of current) {
      if (stage.seen.size >= MAX_LAYERS && !stage.seen.has(item.layerId)) { stage.truncated = true; continue }
      stage.seen.set(item.layerId, item)
    }
  })
  cdp.on('LayerTree.layerPainted', ({layerId, clip}) => {
    if (!stage) return
    if (stage.paintEvents >= MAX_PAINTS) { stage.truncated = true; return }
    stage.paintEvents++
    if (!stage.paints.has(layerId) && stage.paints.size >= MAX_LAYERS) { stage.truncated = true; return }
    const prior = stage.paints.get(layerId) || {events: 0, clipAreaSum: 0}
    prior.events++
    prior.clipAreaSum += Math.max(0, clip.width || 0) * Math.max(0, clip.height || 0)
    stage.paints.set(layerId, prior)
  })
  await cdp.send('LayerTree.enable')
  const dom = async () => mapSnapshot(await cdp.send('DOMSnapshot.captureSnapshot',{computedStyles:[]}))
  function boundedTree() {
    if (current.length > MAX_LAYERS) throw Error('LayerTree exceeds diagnostic bound')
    return new Map(current.map(item => [item.layerId, item]))
  }
  return {
    async begin(name) {
      if (stage || stages[name]) throw Error('Repeated canvas diagnostic stage')
      const map = await dom(), before = boundedTree()
      stage = {name,map,before,seen:new Map(before),paints:new Map(),treeEvents:0,paintEvents:0,truncated:false}
    },
    async end(name) {
      if (!stage || stage.name !== name) throw Error('Canvas diagnostic stage mismatch')
      const s = stage
      stage = null
      const after = boundedTree(), latest = await dom()
      for (const [id, value] of latest) s.map.set(id, value)
      for (const [id, item] of after) {
        if (s.seen.size >= MAX_LAYERS && !s.seen.has(id)) {s.truncated=true; continue}
        s.seen.set(id, item)
      }
      const layers = []
      for (const [id, item] of s.seen) {
        const prior = s.before.get(id), end = after.get(id)
        const paint = s.paints.get(id)
        const owner = item.backendNodeId == null ? null : s.map.get(item.backendNodeId)
        layers.push({
          id,parentId:item.parentLayerId || null, backendNodeId:item.backendNodeId ?? null,
          owner:owner || null, category:owner?.category || 'anonymous-or-unmapped',
          drawsContent:item.drawsContent, invisible:item.invisible ?? null,
          width:item.width,height:item.height,offsetX:item.offsetX,offsetY:item.offsetY,
          transform:item.transform || null,
          presentBefore:!!prior,presentAfter:!!end,
          paintCountDelta:Number.isFinite(prior?.paintCount) && Number.isFinite(end?.paintCount) ? end.paintCount-prior.paintCount : null,
          paintEvents:paint?.events || 0, clipAreaSum:paint?.clipAreaSum || 0,
        })
      }
      const aggregates = new Map(), samples = []
      for (const layer of layers) {
        const key = layer.category
        const entry = aggregates.get(key) || {layers:0,drawsContentAtEnd:0,created:0,removed:0,paintEvents:0,clipAreaSum:0,knownPaintCountDelta:0,unknownPaintCountLayers:0,contentLayerAreaAtEnd:0}
        entry.layers++
        if(layer.presentAfter && layer.drawsContent){entry.drawsContentAtEnd++;entry.contentLayerAreaAtEnd+=layer.width*layer.height}
        if(!layer.presentBefore)entry.created++
        if(!layer.presentAfter)entry.removed++
        entry.paintEvents+=layer.paintEvents;entry.clipAreaSum+=layer.clipAreaSum
        if(layer.paintCountDelta == null || layer.paintCountDelta < 0)entry.unknownPaintCountLayers++
        else entry.knownPaintCountDelta+=layer.paintCountDelta
        aggregates.set(key,entry)
      }
      // Query representative content layers after stopping the measured stage.
      // CDP may retire a layer during the query; record absence explicitly.
      for (const key of aggregates.keys()) {
        const candidates = layers.filter(l=>l.category===key && l.presentAfter && l.drawsContent)
          .sort((a,b)=>b.clipAreaSum-a.clipAreaSum || b.paintEvents-a.paintEvents || b.width*b.height-a.width*a.height).slice(0,3)
        for(const l of candidates){
          if(samples.length>=MAX_REASON_SAMPLES)break
          try {
            const reasons=await cdp.send('LayerTree.compositingReasons',{layerId:l.id})
            samples.push({id:l.id,category:key,reasonIds:reasons.compositingReasonIds,reasons:reasons.compositingReasons})
          }catch{samples.push({id:l.id,category:key,unavailable:true})}
        }
      }
      const mappedPaintEvents=layers.reduce((sum,l)=>sum+l.paintEvents,0)
      stages[name]={treeEvents:s.treeEvents,paintEvents:s.paintEvents,mappedPaintEvents,unmappedPaintEventCount:s.paintEvents-mappedPaintEvents,
        truncated:s.truncated,categoryAggregates:Object.fromEntries(aggregates),reasonSamples:samples,layers}
    },
    async stop() {
      if(stage)throw Error('Canvas diagnostic still active')
      await cdp.send('LayerTree.disable')
      return {diagnosticOnly:true,interpretation:'Clip areas sum overlapping events. Compositing layer sizes are not VRAM. Anonymous owners not inferred.',stages}
    }
  }
}
