"""Real Maya graph -> Qt process -> mayapy -> ABC, CSV and Hair FBX readback."""
from host_fixtures import *
import json
from workflow_studio import Registry,compile_workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.graph import GraphNode,GraphWorkflow
from workflow_studio.process import WorkflowProcess

MAKE=r"""
import maya.standalone,sys,json
from pathlib import Path
maya.standalone.initialize(name='python')
try:
 import maya.cmds as c
 from workflow_studio.runtime.adapters.maya.engine import reference_swap
 d=Path(sys.argv[1]);anim=d/'anim rig.ma';render=d/'render rig.ma';bad=d/'bad rig.ma';shot=d/'shot.ma'
 def rig(path,full=False,compatible=True):
  c.file(new=True,force=True)
  if compatible:
   ctrl=c.createNode('transform',name='ctrl')
   c.polyCube(name='baseGeo');c.parent('baseGeo',ctrl)
   if full:
    for n in ('renderGeo','renderSibling'):c.polyCube(name=n);c.parent(n,ctrl)
   c.createNode('transform',name='head');c.createNode('transform',name='pose')
   a=c.createNode('transform',name='attr');c.addAttr(a,longName='value',attributeType='double',keyable=True)
  else:c.polyCube(name='wrong')
  if full:c.playbackOptions(minTime=-80,maxTime=70,animationStartTime=-80,animationEndTime=70)
  c.file(rename=str(path));c.file(save=True,type='mayaAscii')
 rig(anim);rig(render,True);rig(bad,False,False)
 c.file(new=True,force=True);c.currentUnit(time='ntsc')
 c.file(str(anim),reference=True,namespace='actor');c.file(str(anim),reference=True,namespace='other');c.currentUnit(time='ntsc')
 for frame,val in ((1,1),(3,5)):
  c.setKeyframe('actor:ctrl',attribute='translateX',time=frame,value=val,inTangentType='linear',outTangentType='linear')
  c.setKeyframe('actor:head',attribute='translateX',time=frame,value=val)
  c.setKeyframe('actor:attr',attribute='value',time=frame,value=val,inTangentType='linear',outTangentType='linear')
 c.playbackOptions(minTime=1,maxTime=3,animationStartTime=1,animationEndTime=3);c.file(rename=str(shot));c.file(save=True,type='mayaAscii')
 c.select('actor:ctrl',replace=True)
 req=dict(reference_swap.pick(c),path=str(render));(d/'params.json').write_text(json.dumps(req),encoding='utf8')
finally:maya.standalone.uninitialize()
"""
CHECK=r"""
import maya.standalone,sys
from pathlib import Path
maya.standalone.initialize(name='python')
try:
 import maya.cmds as c
 d=Path(sys.argv[1]);c.loadPlugin('AbcImport',quiet=True)
 for file,expected in (('render.abc','renderGeo'),('original.abc','baseGeo')):
  c.file(new=True,force=True);c.currentUnit(time='ntsc');c.AbcImport(str(d/file),mode='import')
  mesh=[x for x in c.ls(type='mesh',long=True) or []]
  names={x.split('|')[-2].split(':')[-1] for x in mesh}
  assert names=={expected},names
  parent=mesh[0].rsplit('|',1)[0]
  samples=[]
  for frame in (1,2,3):
   c.currentTime(frame);samples.append(c.xform(parent,q=True,ws=True,t=True)[0])
  assert max(abs(a-b) for a,b in zip(samples,(1,3,5)))<1e-4,samples
 c.file(new=True,force=True);c.currentUnit(time='ntsc');c.loadPlugin('fbxmaya',quiet=True)
 c.file(str(d/'hair_hair_contrl.fbx'),i=True,type='FBX',ignoreVersion=True)
 nodes=c.ls('HairBakeFixture',long=True) or [];assert len(nodes)==1,nodes
 times=c.keyframe(nodes[0],q=True,tc=True) or [];assert abs(min(times)-1)<1e-5 and abs(max(times)-3)<1e-5,times
 print('ABC SOURCE/RENDER exact meshes and keyed values; Hair FBX verified',flush=True)
finally:maya.standalone.uninitialize()
"""
def main():
 with tempfile.TemporaryDirectory(prefix="zgy_ref_graph_") as td:
  d=Path(td);out=d/"output";out.mkdir()
  env=os.environ.copy();env["MAYA_APP_DIR"]=str(d/"maya_app");env["PYTHONPATH"]=str(ROOT);env["PYTHONUTF8"]="1"
  def maya(code,folder):
   p=d/"script.py";p.write_text(code,encoding="utf8")
   subprocess.run([sys.executable,str(p),str(folder)],cwd=str(d),env=env,timeout=160,check=True)
  maya(MAKE,d)
  tracked=list(d.glob("*.ma"));before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in tracked}
  params=json.loads((d/"params.json").read_text(encoding="utf8"))
  reg=Registry();nodes=[];edges=[]
  def add(id,kind,version="1.0.0",**kw):
   nodes.append(GraphNode(reg.normalize(ModuleInstance(id,"builtin."+kind+"@"+version,kw)),0,0).document());return id
  def link(a,b,i="scene",o="scene"):edges.append(dict(source=a,output=o,target=b,input=i))
  src=add("source","maya.scene.source",source=str(d/"shot.ma"))
  swap=add("swap","maya.scene.reference-swap","1.1.0",**params);link(src,swap)
  for id,origin,fmt,target,opts in [
   ("render",swap,"abc","|actor:ctrl|actor:renderGeo",{}),
   ("original",src,"abc","|actor:ctrl|actor:baseGeo",{}),
   ("csv",swap,"csv","|actor:ctrl|actor:renderGeo",dict(csv_node="actor:attr",csv_step=1)),
   ("hair",swap,"hair-fbx","|actor:ctrl|actor:renderGeo",dict(hair_target="actor:head",hair_ctrl_name="HairBakeFixture",controllers=["actor:pose"]))]:
   sel=add(id+"_sel","maya.context.selection",targets=[target])
   frames=add(id+"_frames","maya.context.frames",frames=None if id in ("csv","original") else [1,3])
   dest=add(id+"_dest","context.output",directory=str(out),name=id)
   export=add(id,"maya.export."+fmt,name=id,options=opts)
   for n in (sel,frames,dest,export):link(origin,n)
   link(sel,export,"selection","selection");link(frames,export,"timeline","timeline");link(dest,export,"destination","destination")
  graph=GraphWorkflow.parse(dict(schema=2,name="Reference branches",nodes=nodes,edges=edges,composites=[]))
  proc=WorkflowProcess(directory=d/"runs");logs=[];proc.logReceived.connect(logs.append)
  def run(g):
   logs.clear();proc.start(g,{"maya":sys.executable})
   until=time.monotonic()+240
   while proc.busy and time.monotonic()<until:APP.processEvents();time.sleep(.03)
   assert not proc.busy
   return proc.state
  assert run(graph)=="succeeded","\n".join(logs)
  assert before=={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in tracked}
  with (out/"csv.csv").open(encoding="utf-8-sig",newline="") as f:
   rows=list(csv.reader(f));assert [x[:2] for x in rows]==[["frame","value"],["1","1.0"],["2","3.0"],["3","5.0"]],rows
  maya(CHECK,out)
  # Wrong Rig, wrong selection: fail before any final output is published.
  import copy
  for case in ("bad_rig","missing_geo","wrong_ref"):
   target=d/case;target.mkdir()
   g=graph.document();g["nodes"]=[n for n in g["nodes"] if n["id"] in ("source","swap","render_sel","render_frames","render_dest","render")]
   ids={n["id"] for n in g["nodes"]};g["edges"]=[e for e in g["edges"] if e["source"] in ids and e["target"] in ids]
   for n in g["nodes"]:
    if n["id"]=="render_dest":n["params"]["directory"]=str(target)
    if case=="bad_rig" and n["id"]=="swap":n["params"]["path"]=str(d/"bad rig.ma")
    if case=="missing_geo" and n["id"]=="render_sel":n["params"]["targets"]=["|actor:ctrl|actor:missing"]
    if case=="wrong_ref" and n["id"]=="swap":n["params"]["namespace"]=":not_actor"
   assert run(GraphWorkflow.parse(g))=="failed",(case,logs)
   assert not list(target.iterdir()),(case,list(target.iterdir()))
  # Cancel after actual replacement begins. No incomplete final output is published;
  # a downstream task must never run. The source files remain identical.
  target=d/"cancelled";target.mkdir()
  g=graph.document();g["nodes"]=[n for n in g["nodes"] if n["id"] in ("source","swap","render_sel","render_frames","render_dest","render")]
  ids={n["id"] for n in g["nodes"]};g["edges"]=[e for e in g["edges"] if e["source"] in ids and e["target"] in ids]
  for n in g["nodes"]:
   if n["id"]=="render_dest":n["params"]["directory"]=str(target)
   if n["id"]=="render_frames":n["params"]["frames"]=[1,100000]
  next_export=copy.deepcopy(next(n for n in g["nodes"] if n["id"]=="render"))
  next_export["id"]="z_after";next_export["params"]["name"]="after";g["nodes"].append(next_export)
  g["edges"] += [dict(e,target="z_after") for e in g["edges"] if e["target"]=="render"]
  from zgy_ui.qt import QtCore as qc
  cancelled=[]
  def on_log(text):
   if "[REF]" in text and not cancelled:
    cancelled.append(proc.child.process.state()==qc.QProcess.Running);proc.cancel()
  proc.logReceived.connect(on_log)
  assert run(GraphWorkflow.parse(g))=="cancelled",logs
  proc.logReceived.disconnect(on_log)
  assert cancelled and cancelled[0],(cancelled,proc.ledger)
  current=next(n for n in proc.ledger["nodes"] if n["path"]==["render"])
  if current["state"]=="cancelled":
   assert not any(target.glob("*.abc")) and not any(target.glob("*.txt")),list(target.iterdir())
  else:
   # If a verified receipt won the race, keep its complete outputs; never erase them.
   assert current["state"]=="succeeded" and all(Path(path).is_file() for path in current["outputs"]),current
  assert not (target/"after.abc").exists() and not (target/"after_info.txt").exists()
  print("Cancellation terminal:",current["state"],flush=True)
  assert next(n for n in proc.ledger["nodes"] if n["path"]==["z_after"])["state"]=="skipped",proc.ledger
  assert before=={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in tracked}
  print("MAYA REAL reference graph: 4 successful exports, 3 failure paths, cancellation, all 4 scene/Rig hashes unchanged",flush=True)
if __name__=="__main__":main()
