"""Qt5/Qt6 draft UI and workflow controller adversarial tests."""
import os,sys,tempfile,copy,json,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c, QtGui as g, QtWidgets as w
from workflow_studio.editor import StudioWindow,MIME
from workflow_studio.model import ModuleInstance
from workflow_studio.storage import save_workflow
from workflow_studio.process import WorkflowProcess
from workflow_studio.compiler import compile_workflow
from workflow_studio.runtime import task_profile

APP=w.QApplication.instance() or w.QApplication([])
if os.name=="nt":
    font=g.QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
    if font>=0:APP.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(font)[0],10))

def spin(predicate,seconds=4):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        APP.processEvents()
        if predicate():return True
        time.sleep(.01)
    return False

class FakeChild(c.QObject):
    statusChanged=c.Signal(str,str);logReceived=c.Signal(str);busyChanged=c.Signal(bool)
    def __init__(self):
        super().__init__();self.busy=False;self.started=0;self.state="succeeded";self.req=None
    def start(self,req):
        self.started+=1;self.req=req;self.busy=True;self.statusChanged.emit("running","fake");self.busyChanged.emit(True)
    def end(self,state):
        self.busy=False;self.req.close();self.req=None;self.statusChanged.emit(state,"fake terminal");self.busyChanged.emit(False)
    def cancel(self):self.end("cancelled")

def main():
    with tempfile.TemporaryDirectory(prefix="zgy_studio_qt_") as td:
        temp=Path(td);scene=temp/"fake.blend";scene.write_bytes(b"scene")
        win=StudioWindow(temp/"config");win.show();APP.processEvents()
        assert win.shelf.count()==sum(win.registry().visible(ref) for ref in win.registry().entries) and win.flow.count()==0
        def add(kind,**params):
            ref="builtin."+kind+"@1.0.0"
            win.add_module(ref,win.flow.count())
            item=win.flow.currentItem();ident=item.data(c.Qt.UserRole)
            for k,v in params.items():win.change(ident,k,v)
            return ident
        source=add("scene.source",source=str(scene),host="blender")
        out=add("context.output",directory=str(temp),name="sample")
        selection=add("context.selection",targets=["Body"])
        frames=add("context.frames",frames=[101,103])
        abc=add("export.abc")
        # External library drag event (Qt constructs the real event and invokes drop handler).
        mime=c.QMimeData();mime.setData(MIME,b"builtin.export.fbx@1.0.0")
        pos=c.QPoint(5,win.flow.viewport().height()-2)
        event=g.QDropEvent(c.QPointF(pos),c.Qt.CopyAction,mime,c.Qt.LeftButton,c.Qt.NoModifier)
        win.flow.dropEvent(event);APP.processEvents()
        assert event.isAccepted() and win.flow.count()==6
        fbx=win.flow.item(5).data(c.Qt.UserRole)
        win.flow.setCurrentRow(5);win.move_step(-1)
        assert win.ordered()[4].id==fbx
        win.move_step(1);assert win.ordered()[5].id==fbx
        win.add_module("builtin.capture.playblast@1.0.0",6);assert win.flow.count()==6
        wf=win.document();assert win.preview() is not None
        win.change_json(abc,"options","{")
        try:win.document()
        except ValueError:pass
        else:raise AssertionError("invalid visible JSON must prevent run")
        win.flow.setCurrentRow(0);win.flow.setCurrentRow(4);APP.processEvents()
        assert any(f.toPlainText()=="{" for f in win.property_body.findChildren(w.QPlainTextEdit))
        win.change_json(abc,"options","{}")
        module=win.create_composite("Portable",win.ordered())
        assert str(temp) not in str(module) and "Body" not in str(module)
        path=temp/"workflow.json";save_workflow(path,win.document().document())
        win.load(path);assert [n.id for n in win.ordered()]==[n.id for n in wf.steps]
        assert len(win.document().steps)==6
        win.executables["maya"].setText("C:/Synthetic/mayapy.exe")
        win.change_json(abc,"options","{")
        win.close();APP.processEvents()
        reopened=StudioWindow(temp/"config");assert reopened.shelf.count()==sum(reopened.registry().visible(ref) for ref in reopened.registry().entries) and reopened.flow.count()==6
        assert reopened.executables["maya"].text()=="C:/Synthetic/mayapy.exe"
        assert reopened.raw_fields[abc]["options"]=="{" and reopened.errors[abc]
        reopened.change_json(abc,"options","{}");assert not reopened.errors[abc]
        reopened.close()
        # Fake child exercises orchestration, cancel, source mutation and ledger.
        # Inject the test's own program check/prepare; no actual program launched.
        import workflow_studio.process as mod
        class Request:
            def __init__(self,outputs):self.outputs=outputs
            def close(self):pass
        previous=(mod.resolve_program,mod.prepare_run)
        mod.resolve_program=lambda host,value:"fake"
        def prepare(draft):return None
        mod.prepare_run=lambda draft,exe:Request(task_profile.preflight(draft).outputs)
        try:
            child=FakeChild();proc=WorkflowProcess(directory=temp/"runs",child=child)
            proc.start(wf,{});assert spin(lambda:child.busy)
            child.end("unknown")
            assert not proc.busy and proc.state=="unknown" and child.started==1
            assert proc.ledger["nodes"][-1]["state"]=="skipped"
            proc.start(wf,{});assert spin(lambda:child.busy)
            proc.cancel();assert not proc.busy and proc.state=="cancelled"
            assert proc.ledger["nodes"][-1]["state"]=="skipped"
            proc.start(wf,{});assert spin(lambda:child.busy)
            scene.write_bytes(b"changed scene")
            child.end("succeeded")
            assert spin(lambda:not proc.busy) and proc.state=="failed"
            assert proc.ledger["nodes"][-1]["state"]=="failed"
        finally:mod.resolve_program,mod.prepare_run=previous
        print("[OK] real Qt drag event / reorder / invalid draft / local module restore / compile / fail-closed runner",flush=True)
if __name__=="__main__":main()
