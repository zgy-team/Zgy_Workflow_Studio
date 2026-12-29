"""Real Qt queue, actual DCC children, recovery of committed receipts and pause/cancel."""
from host_fixtures import *
import shutil
from workflow_studio import Registry,Workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.editor import StudioWindow
from workflow_studio.batch.runner import BatchRunner
from workflow_studio.batch.store import QueueStore
from workflow_studio.runtime.task_profile import prepare_run
from workflow_studio.runtime.durable import read_proof,verify_full
from zgy_ui.qt import QtCore as c,QtGui as g

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--blender",required=True);args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="zgy_batch_host_") as td:
        d=Path(td);one=d/"one";two=d/"two";one.mkdir();two.mkdir()
        ma=one/"shot.ma";ma2=two/"shot.ma";bl=d/"blender.blend"
        out=d/"output";out.mkdir();out_bl=d/"blender_output";out_bl.mkdir()
        cfg=d/"cfg"
        ms=d/"make.py";ms.write_text(MAYA_FIXTURE,encoding="utf8")
        bs=d/"make_bl.py";bs.write_text(BLENDER_FIXTURE,encoding="utf8")
        env=os.environ.copy();env["MAYA_APP_DIR"]=str(d/"maya_app");env["BLENDER_USER_CONFIG"]=str(d/"blender_config")
        subprocess.run([sys.executable,str(ms),str(ma)],cwd=str(d),env=env,timeout=120,check=True)
        shutil.copyfile(ma,ma2)
        subprocess.run([args.blender,"--background","--factory-startup","--disable-autoexec","--python-exit-code","17","--python",str(bs),"--",str(bl)],cwd=str(d),env=env,timeout=120,check=True)
        sha={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ma,ma2,bl)}
        reg=Registry()
        def wf(host,scene,folder,formats):
            def node(id,kind,**kw):return reg.normalize(ModuleInstance(id,"builtin."+kind+"@1.0.0",kw)).document()
            steps=[node("source",host+".scene.source",source=str(scene)),node("out","context.output",directory=str(folder),name="deliver"),
                   node("sel",host+".context.selection",targets=["|RequiredBody" if host=="maya" else "RequiredBody"]),
                   node("frames",host+".context.frames",frames=[1001,1003] if host=="maya" else [101,103])]
            for fmt in formats:
                options={"csv_node":"AttributeFixture","csv_step":1} if fmt=="csv" else {}
                steps.append(node(fmt,host+".export."+fmt,options=options))
            return Workflow.parse(dict(schema=1,name=host+" delivery",steps=steps,composites=[]))
        def pump(until,seconds=180):
            end=time.monotonic()+seconds
            while not until() and time.monotonic()<end:APP.processEvents();time.sleep(.035)
            assert until(),"Timeout"
        def hashfile(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
        win=StudioWindow(cfg);win.setAttribute(c.Qt.WA_DeleteOnClose,True);win.show()
        win.executables["maya"].setText(sys.executable);win.executables["blender"].setText(args.blender)
        win._load_document(wf("maya",ma,out,["abc","csv"]))
        q=win.open_batch();APP.processEvents()
        md=c.QMimeData();md.setUrls([c.QUrl.fromLocalFile(str(ma)),c.QUrl.fromLocalFile(str(ma2))])
        event=g.QDropEvent(c.QPointF(20,20),c.Qt.CopyAction,md,c.Qt.LeftButton,c.Qt.NoModifier)
        q.dropEvent(event);assert event.isAccepted(),q.status.text()
        assert len(q.store.rows())==4 and len({r["draft"]["output_dir"] for r in q.store.rows()})==2
        win._load_document(wf("blender",bl,out_bl,["abc","fbx"]))
        assert q.enqueue_current() and len(q.store.rows())==6
        q.start_button.click();pump(lambda:q.runner.child is not None)
        q.pause_button.click()
        # Modeless hide cannot cancel or trap parent. Closing parent while active is rejected.
        q.close();assert not q.isVisible() and q.runner.busy
        assert not win.close()
        pump(lambda:not q.runner.busy)
        first=q.store.rows()[0];assert first["state"]=="succeeded",q.runner.message
        first_hash={p:hashfile(p) for p in first["expected"]};first_attempt=first["attempt"]
        assert all(r["state"]=="queued" for r in q.store.rows()[1:])
        assert q.close()
        assert win.close();APP.sendPostedEvents(None,c.QEvent.DeferredDelete);APP.processEvents()
        # Simulate the parent losing its completion notification AFTER the worker's
        # durable receipt was written; queue DB remains running.
        store=QueueStore(cfg);second=store.rows()[1];token,folder=store.claim(second["id"])
        req=prepare_run(second["draft"],sys.executable,attempt=folder)
        try:
            with (folder/"worker.log").open("wb") as log:
                proc=subprocess.Popen([req.program]+req.args,cwd=str(req.directory),env=dict(os.environ,**req.env),stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                store.pid(token,proc.pid);assert proc.wait(timeout=150)==0
            read_proof(token,req.receipt,second["expected"])
        finally:req.close()
        assert store.rows()[1]["state"]=="running"
        # Fresh UI instance must hash-verify first and interrupted second, then claim third.
        win=StudioWindow(cfg);win.setAttribute(c.Qt.WA_DeleteOnClose,True);win.show()
        win.executables["maya"].setText(sys.executable);win.executables["blender"].setText(args.blender)
        q=win.open_batch();APP.processEvents();q.start_button.click()
        pump(lambda:q.runner.child is not None)
        assert q.store.rows()[1]["state"]=="succeeded" and q.store.rows()[1]["attempt"]==token
        assert all(hashfile(p)==h for p,h in first_hash.items())
        third=q.runner.current["id"]
        q.cancel_button.click();pump(lambda:not q.runner.busy)
        assert q.runner.state in ("paused","succeeded"),q.runner.message
        states={r["id"]:r["state"] for r in q.store.rows()}
        assert states[third] in ("paused","succeeded"),states
        assert not list(out.rglob(".zgy-batch-*")),list(out.rglob(".zgy-batch-*"))
        q.start_button.click();pump(lambda:not q.runner.busy,240)
        assert q.runner.state=="succeeded",(q.runner.state,q.runner.message,q.runner.log_tail)
        rows=q.store.rows()
        assert all(r["state"]=="succeeded" for r in rows),rows
        assert rows[0]["attempt"]==first_attempt and rows[1]["attempt"]==token
        assert all(hashfile(p)==h for p,h in first_hash.items())
        for r in rows:verify_full(r["attempt"],q.store.attempt_path(r["attempt"])/"receipt.json",r["expected"])
        assert all(hashfile(p)==h for p,h in sha.items())
        assert len(list(out.rglob("*.abc")))==2 and len(list(out.rglob("*.csv")))==2
        assert len(list(out_bl.glob("*.abc")))==1 and len(list(out_bl.glob("*.fbx")))==1
        assert not list(out.rglob(".zgy-batch-*")) and not list(out_bl.rglob(".zgy-batch-*"))
        assert q.close() and win.close();APP.sendPostedEvents(None,c.QEvent.DeferredDelete)
        print("REAL BATCH QT: drag-drop, same basename isolation, six verified exports, pause, interrupted receipt recovery, cancel/resume, source hashes retained",flush=True)
if __name__=="__main__":main()
