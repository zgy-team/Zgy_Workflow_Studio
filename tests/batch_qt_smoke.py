"""Real Qt queue UI: file drop, order, persistent settings, hide/reopen, and no idle polling."""
import os,sys,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from workflow_studio import Registry,Workflow
from workflow_studio.model import ModuleInstance
from workflow_studio.graph import migrate_workflow
from workflow_studio.editor import StudioWindow
from workflow_studio.graph_editor import GraphWindow
from workflow_studio.batch.store import QueueStore
app=w.QApplication.instance() or w.QApplication([])
with tempfile.TemporaryDirectory() as td:
    root=Path(td);a=root/"a.ma";b=root/"b.ma";a.write_bytes(b"a");b.write_bytes(b"b")
    out=root/"out";out.mkdir();cfg=root/"cfg"
    reg=Registry()
    def step(id,kind,**params):return reg.normalize(ModuleInstance(id,"builtin."+kind+"@1.0.0",params)).document()
    wf=Workflow.parse(dict(schema=1,name="Maya batch",steps=[step("src","maya.scene.source",source=str(a)),
        step("dest","context.output",directory=str(out),name="test"),step("selection","maya.context.selection",targets=["|Body"]),
        step("frames","maya.context.frames",frames=[1,3]),step("abc","maya.export.abc")],composites=[]))
    ordered=StudioWindow(cfg,host_filter="maya");ordered.show();ordered._load_document(wf)
    graph=GraphWindow(cfg,host_filter="maya");graph.load_value(migrate_workflow(wf));graph.show()
    q=ordered.open_batch();assert graph.open_batch() is q;app.processEvents()
    md=c.QMimeData();md.setUrls([c.QUrl.fromLocalFile(str(a)),c.QUrl.fromLocalFile(str(b))])
    ev=g.QDropEvent(c.QPointF(25,25),c.Qt.CopyAction,md,c.Qt.LeftButton,c.Qt.NoModifier)
    q.dropEvent(ev);assert ev.isAccepted(),q.status.text()
    rows=q.store.rows();assert q.table.rowCount()==2
    q.table.selectRow(1);q.move_up.click();app.processEvents()
    assert [r["id"] for r in q.store.rows()]==[rows[1]["id"],rows[0]["id"]]
    with patch.object(w.QFileDialog,"getOpenFileName",return_value=("D:/Tools/mayapy.exe","Executable")):
        q.choose_program("maya")
    assert QueueStore(cfg,"maya").programs()["maya"]=="D:/Tools/mayapy.exe"
    assert q.close();app.processEvents();assert not q.isVisible() and not q.timer.isActive()
    assert graph.open_batch() is q and q.timer.isActive() and q.table.rowCount()==2
    assert q.close()
    assert graph.close();assert ordered.close();app.processEvents()
print("QT BATCH shared window, real file drop, reorder, local settings, hide/reopen and idle timer PASS",flush=True)
