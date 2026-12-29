"""True DAG branches using isolated Maya and Blender fixture files."""
from editor_host_smoke import *
from workflow_studio import Registry,compile_workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.graph import GraphNode,GraphWorkflow
from workflow_studio.process import WorkflowProcess

MAYA_CHECK=r"""
import maya.standalone,sys
maya.standalone.initialize(name='python')
try:
 import maya.cmds as cmds
 cmds.loadPlugin('AbcImport',quiet=True)
 for path,wanted,excluded in [(sys.argv[1],'RequiredBody','ExcludedMesh'),(sys.argv[2],'ExcludedMesh','RequiredBody')]:
  cmds.file(new=True,force=True)
  cmds.AbcImport(path,mode='import')
  names=cmds.ls(type='transform') or []
  assert wanted in names and excluded not in names,names
finally:maya.standalone.uninitialize()
"""
BLENDER_CHECK=r"""
import bpy,sys
paths=sys.argv[sys.argv.index('--')+1:]
for path,wanted,excluded in [(paths[0],'RequiredBody','ExcludedMesh'),(paths[1],'ExcludedMesh','RequiredBody')]:
 bpy.ops.wm.read_factory_settings(use_empty=True)
 if path.endswith('.abc'):bpy.ops.wm.alembic_import(filepath=path)
 else:bpy.ops.import_scene.fbx(filepath=path,anim_offset=0)
 names=[o.name for o in bpy.context.scene.objects if o.type=='MESH']
 assert wanted in names and excluded not in names,names
"""
def main():
    p=argparse.ArgumentParser();p.add_argument("--blender",required=True);args=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="zgy_dag_hosts_") as td:
        d=Path(td);ma=d/"sample.ma";bl=d/"sample.blend";out=d/"output";out.mkdir()
        ms=d/"make_ma.py";ms.write_text(MAYA_FIXTURE,encoding="utf8")
        bs=d/"make_bl.py";bs.write_text(BLENDER_FIXTURE,encoding="utf8")
        env=os.environ.copy();env["MAYA_APP_DIR"]=str(d/"maya_app");env["BLENDER_USER_CONFIG"]=str(d/"blender_config")
        def maya(script,*paths):subprocess.run([sys.executable,str(script),*map(str,paths)],cwd=str(d),env=env,timeout=180,check=True)
        def blender(script,*paths):subprocess.run([args.blender,"--background","--factory-startup","--disable-autoexec","--python-exit-code","17","--python",str(script),"--",*map(str,paths)],cwd=str(d),env=env,timeout=150,check=True)
        maya(ms,ma);blender(bs,bl)
        before={x:hashlib.sha256(x.read_bytes()).hexdigest() for x in (ma,bl)}
        reg=Registry();nodes=[];edges=[]
        def add(ident,kind,**params):
            inst=reg.normalize(ModuleInstance(ident,"builtin."+kind+"@1.0.0",params));nodes.append(GraphNode(inst,0,0).document());return ident
        def link(source,output,target,input):edges.append(dict(source=source,output=output,target=target,input=input))
        for host,scene in (("maya",ma),("blender",bl)):
            src=add(host+"_source",host+".scene.source",source=str(scene),host=host)
            destination=add(host+"_out","context.output",directory=str(out),name=host)
            link(src,"scene",destination,"scene")
            for index,target,fmt in [(1,"RequiredBody","abc"),(2,"ExcludedMesh","abc" if host=="maya" else "fbx")]:
                suffix=str(index);sel=add(host+"_sel"+suffix,host+".context.selection",targets=[("|" if host=="maya" else "")+target])
                frame=add(host+"_frames"+suffix,host+".context.frames",frames=[1001,1003] if host=="maya" else [101,103])
                task=add(host+"_export"+suffix,host+".export."+fmt,name=host+suffix)
                for node in (sel,frame,task):link(src,"scene",node,"scene")
                link(destination,"destination",task,"destination");link(sel,"selection",task,"selection");link(frame,"timeline",task,"timeline")
        graph=GraphWorkflow.parse(dict(schema=2,name="Branch",nodes=nodes,edges=edges,composites=[]))
        from workflow_studio.graph_composite import compose_graph
        for host in ("maya","blender"):
            manifest,graph=compose_graph(graph,{host+"_source",host+"_out",host+"_sel1",host+"_frames1",host+"_export1"},host+" template")
            assert str(d) not in str(manifest)
        plan=compile_workflow(graph);assert len(plan.tasks)==4 and any(len(n.path)>1 for n in plan.tasks)
        proc=WorkflowProcess(directory=d/"runs");logs=[];proc.logReceived.connect(logs.append)
        proc.start(graph,{"maya":sys.executable,"blender":args.blender})
        until=time.monotonic()+300
        while proc.busy and time.monotonic()<until:APP.processEvents();time.sleep(.03)
        assert proc.state=="succeeded",str(proc.ledger)+"\n"+"".join(logs)
        assert before=={x:hashlib.sha256(x.read_bytes()).hexdigest() for x in before}
        ms.write_text(MAYA_CHECK,encoding="utf8");bs.write_text(BLENDER_CHECK,encoding="utf8")
        maya(ms,out/"maya1.abc",out/"maya2.abc");blender(bs,out/"blender1.abc",out/"blender2.fbx")
        try:proc.start(graph,{"maya":sys.executable,"blender":args.blender})
        except FileExistsError:pass
        else:raise AssertionError("Graph must refuse overwrite")
        print("GRAPH COMPOSITE: 4 independent real host exports, exact branch selection reimport, source SHA unchanged, no overwrite",flush=True)
if __name__=="__main__":main()
