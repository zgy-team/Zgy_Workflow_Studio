"""True camera preview chain on isolated Maya+Blender synthetic sources."""
from host_fixtures import *
from workflow_studio import Registry,Workflow,compile_workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.graph import migrate_workflow
from workflow_studio.process import WorkflowProcess
from workflow_studio.runtime.png_verify import decode_png
import json

MAYA_CAMERA=r"""
import sys,maya.standalone
maya.standalone.initialize(name="python")
from maya import cmds
cmds.file(new=True,force=True);cmds.currentUnit(time="ntsc")
cube=cmds.polyCube(name="Fixture",width=2,height=2,depth=2)[0]
cmds.setKeyframe(cube,at="translateX",t=101,v=-2);cmds.setKeyframe(cube,at="translateX",t=103,v=2)
cmds.playbackOptions(minTime=101,maxTime=103)
cam=cmds.rename(cmds.camera(name="CaptureCamera")[0],"CaptureCamera");cmds.setAttr(cam+".translateZ",8);cmds.setAttr(cam+".translateY",2);cmds.setAttr(cam+".rotateX",-10)
cmds.file(rename=sys.argv[1]);cmds.file(save=True,type="mayaAscii")
maya.standalone.uninitialize()
"""
BLENDER_CAMERA=r"""
import bpy,sys,math
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add();cube=bpy.context.object
for frame,pos in ((101,-1),(103,1)):
 cube.location.x=pos;cube.keyframe_insert(data_path="location",frame=frame)
bpy.ops.object.camera_add(location=(0,-8,2),rotation=(math.radians(77),0,0));cam=bpy.context.object;cam.name="CaptureCamera"
scene=bpy.context.scene;scene.camera=cam;scene.frame_start=101;scene.frame_end=103;scene.render.fps=30;scene.render.fps_base=1.001
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--")+1])
"""
def run(proc,wf,exe,timeout=240):
    proc.start(wf,exe);until=time.monotonic()+timeout
    while proc.busy and time.monotonic()<until:APP.processEvents();time.sleep(.03)
    assert not proc.busy
    return proc.state

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--blender",required=True);parser.add_argument("--mp4",action="store_true");args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="zgy_capture_hosts_") as td:
        d=Path(td);ma=d/"sample.ma";bl=d/"sample.blend";out=d/"output";out.mkdir()
        ms=d/"fixture_maya.py";ms.write_text(MAYA_CAMERA,encoding="utf8")
        bs=d/"fixture_blender.py";bs.write_text(BLENDER_CAMERA,encoding="utf8")
        env=os.environ.copy();env["MAYA_APP_DIR"]=str(d/"maya_fixture");env["BLENDER_USER_CONFIG"]=str(d/"blender_fixture")
        subprocess.run([sys.executable,str(ms),str(ma)],cwd=str(d),env=env,timeout=150,check=True)
        subprocess.run([args.blender,"--background","--factory-startup","--disable-autoexec","--python-exit-code","17","--python",str(bs),"--",str(bl)],cwd=str(d),env=env,timeout=150,check=True)
        before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ma,bl)}
        reg=Registry()
        def step(kind,**params):
            inst=reg.instance("builtin."+kind+"@1.0.0")
            return reg.normalize(ModuleInstance(inst.id,inst.ref,params)).document()
        def branch(host,source,name,camera="CaptureCamera"):
            return [step(host+".scene.source",host=host,source=str(source)),step("context.output",directory=str(out),name=name),
                    step(host+".context.frames",frames=[101,103]),step(host+".capture.camera-preview",name=name,camera=camera,width=320,height=180,fps=0 if host=="blender" else 25,mp4=args.mp4)]
        def flow(steps):return migrate_workflow(Workflow.parse(dict(schema=1,name="camera test",steps=steps,composites=[])))
        graph=flow(branch("maya",ma,"maya")+branch("blender",bl,"blender"))
        plan=compile_workflow(graph);assert len(plan.tasks)==2
        proc=WorkflowProcess(directory=d/"runs");logs=[];proc.logReceived.connect(logs.append)
        executables={"maya":sys.executable,"blender":args.blender}
        assert run(proc,graph,executables)=="succeeded",str(proc.ledger)+"\n"+"".join(logs)
        for host,source in [("maya",ma),("blender",bl)]:
            with zipfile.ZipFile(out/(host+"_preview.zip")) as z:
                manifest=json.loads(z.read("manifest.json"));assert manifest["source_sha256"]==before[source]
                expected=25 if host=="maya" else "30000/1001"
                assert manifest["fps"]==expected and abs(manifest["source_fps"]-(30 if host=="maya" else 30000/1001))<.001
                assert manifest["camera_identity"].endswith("CaptureCamera")
                assert [(r["ordinal"],r["frame"]) for r in manifest["frames"]]==[(1,101),(2,102),(3,103)]
                pixels=set()
                for r in manifest["frames"]:
                    path=d/"readback.png";path.write_bytes(z.read(r["file"]))
                    pixel,png=decode_png(path,320,180);assert (pixel,png)==(r["pixel_sha256"],r["png_sha256"]);pixels.add(pixel)
                assert len(pixels)==3,(host,pixels)
                if args.mp4:
                    from workflow_studio.runtime.capture_video import resolve_tools,verify_video,frame_rate
                    video=out/(host+"_preview.mp4");_,probe=resolve_tools()
                    assert hashlib.sha256(video.read_bytes()).hexdigest()==manifest["video"]["sha256"]
                    assert verify_video(video,probe,320,180,frame_rate(expected),3)["frames"]==3
                    ffmpeg,_=resolve_tools()
                    hashes=subprocess.check_output([str(ffmpeg),"-nostdin","-v","error","-i",str(video),"-f","framemd5","-"]).decode()
                    data=[line for line in hashes.splitlines() if line and not line.startswith("#")]
                    assert len(data)==3 and len({line.rsplit(",",1)[-1] for line in data})==3

        assert before=={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in before}
        try:proc.start(graph,executables)
        except FileExistsError:pass
        else:raise AssertionError("Repeat must not overwrite")
        bad=flow(branch("maya",ma,"missing","NoSuchCamera")+branch("blender",bl,"must_not_run"))
        # Graph independent branches may run in lexicographic node order. Use sequential
        # workflow for a deterministic failure-before-later-branch cancellation gate.
        bad=Workflow.parse(dict(schema=1,name="bad camera",steps=branch("maya",ma,"missing","NoSuchCamera")+branch("blender",bl,"must_not_run"),composites=[]))
        assert run(proc,bad,executables)=="failed"
        assert proc.ledger["nodes"][-1]["state"]=="skipped" and not (out/"must_not_run_preview.zip").exists()
        slow=branch("blender",bl,"cancelled")+branch("maya",ma,"after_cancel")
        slow[2]["params"]["frames"]=[101,200]
        wf=Workflow.parse(dict(schema=1,name="cancel camera",steps=slow,composites=[]))
        logs.clear();proc.start(wf,executables)
        until=time.monotonic()+120
        while proc.busy and "[PREVIEW] frame 1/" not in "".join(logs) and time.monotonic()<until:APP.processEvents();time.sleep(.02)
        assert proc.busy and "[PREVIEW] frame 1/" in "".join(logs),str(proc.ledger)
        proc.cancel()
        until=time.monotonic()+15
        while proc.busy and time.monotonic()<until:APP.processEvents();time.sleep(.02)
        assert proc.state=="cancelled",str(proc.ledger)
        assert not (out/"cancelled_preview.zip").exists() and not (out/"after_cancel_preview.zip").exists()
        assert not (out/"cancelled_preview.mp4").exists() and not (out/"after_cancel_preview.mp4").exists()
        assert proc.ledger["nodes"][-1]["state"]=="skipped"
        assert before=={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in before}
        print("Camera preview: two real DCC ZIPs, exact 3 decoded moving frames, source FPS vs override / exact nominal 30000/1001, source SHA unchanged, missing camera stops next job",flush=True)

if __name__=="__main__":main()
