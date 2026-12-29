
"""Run the four bundled composite nodes through real Maya/Blender workers."""
from host_fixtures import *
import json
from workflow_studio.sample_composites import authoring_registry
from workflow_studio.graph import GraphWorkflow,GraphNode,Edge
from workflow_studio.graph_composite import compose_graph
from workflow_studio.model import ModuleInstance
from workflow_studio.compiler import compile_workflow
from workflow_studio.process import WorkflowProcess

MAYA_READ=r"""
import maya.standalone,sys
maya.standalone.initialize(name="python")
try:
 import maya.cmds as cmds
 cmds.loadPlugin("AbcImport",quiet=True);cmds.loadPlugin("fbxmaya",quiet=True)
 cmds.file(new=True,force=True);cmds.AbcImport(sys.argv[1],mode="import")
 names=cmds.ls(type="transform") or []
 assert "RequiredBody" in names and "ExcludedMesh" not in names,names
 cmds.file(new=True,force=True);cmds.file(sys.argv[2],i=True,type="FBX",ignoreVersion=True)
 names=cmds.ls(type="transform") or []
 assert "RequiredBody" in names and "ExcludedMesh" in names,names
 cmds.file(new=True,force=True);cmds.file(sys.argv[3],i=True,type="FBX",ignoreVersion=True)
 nodes=cmds.ls("HairBakeFixture",long=True) or []
 assert len(nodes)==1,nodes
 times=cmds.keyframe(nodes[0],q=True,tc=True) or []
 assert min(times)<=1001 and max(times)>=1003,times
 print("Maya sample ABC selection, scene FBX, Hair animation reimport PASS")
finally:maya.standalone.uninitialize()
"""
BLENDER_READ=r"""
import bpy,sys
paths=sys.argv[sys.argv.index("--")+1:]
for path in paths:
 bpy.ops.wm.read_factory_settings(use_empty=True)
 if path.endswith(".abc"):bpy.ops.wm.alembic_import(filepath=path)
 else:bpy.ops.import_scene.fbx(filepath=path,anim_offset=0)
 names=[o.name for o in bpy.context.scene.objects if o.type=="MESH"]
 assert "RequiredBody" in names and "ExcludedMesh" not in names,names
print("Blender exact ABC + FBX reimport PASS")
"""
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--blender",required=True);args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="studio_samples_") as td:
        d=Path(td);ma=d/"sample.ma";bl=d/"sample.blend";out=d/"output";out.mkdir()
        ms=d/"make_ma.py";ms.write_text(MAYA_FIXTURE,encoding="utf8")
        bs=d/"make_bl.py";bs.write_text(BLENDER_FIXTURE,encoding="utf8")
        env=os.environ.copy();env["MAYA_APP_DIR"]=str(d/"maya_app");env["BLENDER_USER_CONFIG"]=str(d/"blender_config")
        def maya(script,*paths):subprocess.run([sys.executable,str(script),*map(str,paths)],cwd=str(d),env=env,timeout=180,check=True)
        def blender(script,*paths):subprocess.run([args.blender,"--background","--factory-startup","--disable-autoexec","--python-exit-code","17","--python",str(script),"--",*map(str,paths)],cwd=str(d),env=env,timeout=150,check=True)
        maya(ms,ma);blender(bs,bl)
        before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ma,bl)}
        reg=authoring_registry();nodes=[];edges=[];instances=[]
        for host,path in (("maya",ma),("blender",bl)):
            src=reg.normalize(ModuleInstance(host+"_source","builtin."+host+".scene.source@1.0.0",dict(host=host,source=str(path))))
            nodes.append(GraphNode(src,0,0).document())
        for ref in reg.composites:
            spec=reg.get(ref);host=reg.dcc_label(ref).lower();slug=ref.split("@")[0].split(".")[-1]
            params=dict(directory=str(out),basename=slug,frames=[1001,1003] if host=="maya" else [101,103])
            if "targets" in spec.defaults():params["targets"]=["|RequiredBody" if host=="maya" else "RequiredBody"]
            if "hair_options" in spec.defaults():
                params.update(hair_options=dict(hair_target="HairHeadFixture",controllers=["HairPoseFixture"],hair_ctrl_name="HairBakeFixture"),
                              csv_options=dict(csv_node="AttributeFixture",csv_step=1))
            inst=reg.normalize(ModuleInstance(host+"_"+slug,ref,params));instances.append(inst)
            nodes.append(GraphNode(inst,350,0).document());edges.append(Edge(host+"_source","scene",inst.id,"scene").document())
        graph=GraphWorkflow.parse(dict(schema=2,name="Four examples",nodes=nodes,edges=edges,composites=reg.manifests_for(instances)))
        # Reuse a shipped example one level deeper, preserving its exact plan.
        plan=compile_workflow(graph);_,nested=compose_graph(graph,{"maya_exact-cache"},"Nested cache")
        plan2=compile_workflow(nested);assert {a.path for a in plan.outputs}=={a.path for a in plan2.outputs}
        assert len(plan2.tasks)==8 and any(len(t.path)>=3 for t in plan2.tasks)
        proc=WorkflowProcess(directory=d/"runs");logs=[];proc.logReceived.connect(logs.append)
        proc.start(nested,{"maya":sys.executable,"blender":args.blender})
        until=time.monotonic()+480
        while proc.busy and time.monotonic()<until:APP.processEvents();time.sleep(.03)
        assert proc.state=="succeeded",str(proc.ledger)+"\n"+"".join(logs)
        assert all(a.path.is_file() and a.path.stat().st_size>0 for a in plan2.outputs)
        assert before=={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in before}
        ms.write_text(MAYA_READ,encoding="utf8");bs.write_text(BLENDER_READ,encoding="utf8")
        maya(ms,out/"exact-cache_abc.abc",out/"animation-delivery_fbx.fbx",out/"hair-data_hair_hair_contrl.fbx")
        blender(bs,out/"geometry-delivery_abc.abc",out/"geometry-delivery_fbx.fbx")
        timing=json.loads((out/"animation-delivery_timing.json").read_text(encoding="utf8"))
        assert timing["playback_range"]==[1001,1003] and timing["requested_range"]==[1001,1003],timing
        scene=json.loads((out/"exact-cache_scene_report.json").read_text(encoding="utf8"));assert isinstance(scene,dict) and scene
        with (out/"hair-data_csv.csv").open(encoding="utf-8-sig",newline="") as f:rows=list(csv.reader(f))
        print("CSV rows",rows,flush=True)
        assert [r[:2] for r in rows]==[["frame","value"],["1001","1.0"],["1002","3.0"],["1003","5.0"]],rows
        try:proc.start(nested,{"maya":sys.executable,"blender":args.blender})
        except FileExistsError:pass
        else:raise AssertionError("Existing output overwritten")
        print("SAMPLES: 4 bundled nodes, 8 real tasks, nested plan, exact output recovery and source SHA PASS",flush=True)
if __name__=="__main__":main()
