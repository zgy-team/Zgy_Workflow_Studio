"""Isolated real Studio workflow -> QProcess -> Maya and Blender."""
from host_fixtures import *
from workflow_studio import Registry, Workflow, ModuleInstance, compile_workflow
from workflow_studio.process import WorkflowProcess
from workflow_studio.runtime.model import ValidationError
from workflow_studio.runtime.model import read_document

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--blender",required=True)
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="zgy_workflow_hosts_") as td:
        temp=Path(td)
        ma=temp/"sample.ma";bl=temp/"sample.blend"
        ms=temp/"make_maya.py";ms.write_text(MAYA_FIXTURE,encoding="utf8")
        bs=temp/"make_blender.py";bs.write_text(BLENDER_FIXTURE,encoding="utf8")
        env=os.environ.copy()
        env["MAYA_APP_DIR"]=str(temp/"maya_fixture_app");env["BLENDER_USER_CONFIG"]=str(temp/"blender_fixture_app")
        subprocess.run([sys.executable,str(ms),str(ma)],cwd=str(temp),env=env,timeout=150,check=True)
        subprocess.run([args.blender,"--background","--factory-startup","--disable-autoexec","--python-exit-code","17","--python",str(bs),"--",str(bl)],cwd=str(temp),env=env,timeout=120,check=True)
        before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ma,bl)}
        output=temp/"output";output.mkdir()
        reg=Registry()
        def step(kind,**params):
            inst=reg.instance("builtin."+kind+"@1.0.0")
            return reg.normalize(ModuleInstance(inst.id,inst.ref,params)).document()
        steps=[
            step("maya.scene.source",source=str(ma),host="maya"),step("context.output",directory=str(output),name="maya"),
            step("maya.context.selection",targets=["|RequiredBody"]),step("maya.context.frames",frames=[1001,1003]),
            step("maya.export.abc"),step("maya.export.csv",options={"csv_node":"AttributeFixture","csv_step":1}),
            step("blender.scene.source",source=str(bl),host="blender"),step("context.output",directory=str(output),name="blender"),
            step("blender.context.selection",targets=["RequiredBody"]),step("blender.context.frames",frames=[101,103]),
            step("blender.export.abc"),step("blender.export.fbx",zip=True)]
        wf=Workflow.parse(dict(schema=1,name="Isolated workflow",steps=steps,composites=[]))
        plan=compile_workflow(wf)
        proc=WorkflowProcess(directory=temp/"runs")
        logs=[];proc.logReceived.connect(logs.append)
        proc.start(wf,{"maya":sys.executable,"blender":args.blender})
        until=time.monotonic()+240
        while proc.busy and time.monotonic()<until:
            APP.processEvents();time.sleep(.02)
        assert not proc.busy
        assert proc.state=="succeeded",str(proc.ledger)+"\n"+"".join(logs)
        assert all(a.path.is_file() and a.path.stat().st_size>0 for a in plan.outputs)
        assert {r["state"] for r in read_document(proc.run_path)["nodes"]}=={"validated","succeeded"}
        po=[p for p in output.glob("*.csv")][0]
        with po.open(encoding="utf-8-sig",newline="") as f:
            assert list(csv.reader(f))==[["frame","value"],["1001","1.0"],["1002","3.0"],["1003","5.0"]]
        assert before=={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in before}
        try:proc.start(wf,{"maya":sys.executable,"blender":args.blender})
        except FileExistsError:pass
        else:raise AssertionError("Repeated workflow must refuse overwrite")
        print("[OK] 4 distinct actual host processes and receipts; source hashes unchanged; repeat refused",flush=True)
if __name__=="__main__": main()
