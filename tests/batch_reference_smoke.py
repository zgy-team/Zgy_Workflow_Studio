"""Real mixed MA/MB batch with isolated render Rig substitution, exact ABC readback."""
from host_fixtures import *
import json
from reference_graph_host_smoke import MAKE
from workflow_studio import Registry,Workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.batch.store import QueueStore
from workflow_studio.batch.runner import BatchRunner
from workflow_studio.runtime.durable import verify_full

BINARY=r"""
import maya.standalone,sys
from pathlib import Path
maya.standalone.initialize(name='python')
try:
 import maya.cmds as cmds
 d=Path(sys.argv[1]);cmds.file(str(d/'shot.ma'),open=True,force=True,prompt=False)
 cmds.file(rename=str(d/'shot2.mb'));cmds.file(save=True,type='mayaBinary')
finally:maya.standalone.uninitialize()
"""
CHECK=r"""
import maya.standalone,sys
maya.standalone.initialize(name='python')
try:
 import maya.cmds as c
 c.loadPlugin('AbcImport',quiet=True)
 for path in sys.argv[1:]:
  c.file(new=True,force=True);c.currentUnit(time='ntsc');c.AbcImport(path,mode='import')
  meshes=c.ls(type='mesh',long=True) or []
  assert {x.split('|')[-2].split(':')[-1] for x in meshes}=={'renderGeo'},meshes
  parent=meshes[0].rsplit('|',1)[0]
  values=[]
  for frame in (1,2,3):
   c.currentTime(frame);values.append(c.xform(parent,q=True,ws=True,t=True)[0])
  assert max(abs(a-b) for a,b in zip(values,(1,3,5)))<1e-4,values
finally:maya.standalone.uninitialize()
"""
def main():
    with tempfile.TemporaryDirectory(prefix="zgy_batch_rig_") as td:
        d=Path(td);out=d/"out";out.mkdir();script=d/"fixture.py"
        env=os.environ.copy();env["MAYA_APP_DIR"]=str(d/"maya_app");env["PYTHONPATH"]=str(ROOT);env["PYTHONUTF8"]="1"
        def maya(code,*args):
            script.write_text(code,encoding="utf8")
            subprocess.run([sys.executable,str(script),*map(str,args)],cwd=str(d),env=env,timeout=150,check=True)
        maya(MAKE,d);maya(BINARY,d)
        tracked=list(d.glob("*.ma"))+list(d.glob("*.mb"))
        before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in tracked}
        params=json.loads((d/"params.json").read_text(encoding="utf8"))
        reg=Registry()
        def step(id,kind,version="1.0.0",**kw):return reg.normalize(ModuleInstance(id,"builtin."+kind+"@"+version,kw)).document()
        wf=Workflow.parse(dict(schema=1,name="Render batch",steps=[
            step("source","maya.scene.source",source=str(d/"shot.ma")),
            step("replace","maya.scene.reference-swap","1.1.0",**params),
            step("out","context.output",directory=str(out),name="render"),
            step("selection","maya.context.selection",targets=["|actor:ctrl|actor:renderGeo"]),
            step("frames","maya.context.frames",frames=None),
            step("export","maya.export.abc")],composites=[]))
        store=QueueStore(d/"config","maya");ids,_=store.add_scenes(wf,[d/"shot.ma",d/"shot2.mb"]);assert len(ids)==2
        runner=BatchRunner(store);runner.start({"maya":sys.executable});until=time.monotonic()+150
        while runner.busy and time.monotonic()<until:runner.poll();time.sleep(.03)
        assert runner.state=="succeeded",(runner.state,runner.message,runner.log_tail)
        rows=store.rows()
        for row in rows:verify_full(row["attempt"],store.attempt_path(row["attempt"])/"receipt.json",row["expected"])
        abc=list(out.rglob("*.abc"));assert len(abc)==2
        maya(CHECK,*abc)
        assert all(hashlib.sha256(p.read_bytes()).hexdigest()==h for p,h in before.items())
        print("BATCH REFERENCE: real MA + MB, reference replacement, exact render-only ABC and source frame values, all originals unchanged",flush=True)
if __name__=="__main__":main()
