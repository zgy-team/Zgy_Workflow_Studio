"""Qt5/6 UI property controls and persisted exact selection (read bridge mocked)."""
import os,sys,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtCore as c,QtWidgets as w
from workflow_studio.graph_editor import GraphWindow
from workflow_studio.editor import StudioWindow
app=w.QApplication.instance() or w.QApplication([])
SWAP="builtin.maya.scene.reference-swap@1.1.0"
SEL="builtin.maya.context.selection@1.0.0"
def click(win,text):
    matches=[b for b in win.findChildren(w.QPushButton) if b.text()==text and b.isVisible()]
    assert len(matches)==1,(text,len(matches))
    matches[0].click();app.processEvents()
with tempfile.TemporaryDirectory() as td:
    d=Path(td);anim=d/"anim.ma";render=d/"render.ma";anim.write_bytes(b"a");render.write_bytes(b"r")
    picked=dict(node="actorRN",source=str(anim),namespace=":actor")
    for ordered in (False,True):
        root=d/("ordered" if ordered else "graph")
        win=StudioWindow(root,host_filter="maya") if ordered else GraphWindow(root,host_filter="maya")
        win.show();app.processEvents()
        def add(ref):
            if ordered:win.add_module(ref,win.flow.count())
            else:win.add_module(ref,c.QPointF(0,0))
            app.processEvents()
        def params():
            return win.steps[win.flow.currentItem().data(c.Qt.UserRole)].params if ordered else win.nodes[win.current]["params"]
        add(SWAP)
        with patch("workflow_studio.reference_pick.pick_current",return_value=picked):
            click(win,"从 Maya 当前选择拾取源引用")
        assert all(params()[k]==v for k,v in picked.items()),params()
        # Use the actual file chooser button, not an artificial parameter assignment.
        for row in range(win.form.rowCount()):
            item=win.form.itemAt(row,w.QFormLayout.LabelRole)
            if item and isinstance(item.widget(),w.QLabel) and item.widget().text()=="替换为渲染 Rig":
                field=win.form.itemAt(row,w.QFormLayout.FieldRole).widget()
                chooser=field.findChildren(w.QPushButton)[0]
                with patch.object(w.QFileDialog,"getOpenFileName",return_value=(str(render),"Maya 场景 (*.ma *.mb)")) as dialog:
                    chooser.click()
                    assert "Maya 场景" in dialog.call_args.args[-1] and "*.ma *.mb" in dialog.call_args.args[-1]
                break
        else:raise AssertionError("render Rig picker missing")
        if not ordered:win.apply()
        assert params()["path"]==str(render)
        add(SEL)
        with patch("workflow_studio.reference_pick.pick_models",return_value=["|actor:renderOne"]):
            click(win,"拾取模型")
        with patch("workflow_studio.reference_pick.pick_models",return_value=["|actor:renderOne","|actor:renderTwo"]):
            click(win,"追加模型")
        assert params()["targets"]==["|actor:renderOne","|actor:renderTwo"],params()
        win.close();app.processEvents()
        reopened=StudioWindow(root,host_filter="maya") if ordered else GraphWindow(root,host_filter="maya")
        records={s.ref:s.params for s in reopened.ordered()} if ordered else {n["ref"]:n["params"] for n in reopened.nodes.values()}
        assert records[SWAP]==dict(picked,path=str(render)),records
        assert records[SEL]["targets"]==["|actor:renderOne","|actor:renderTwo"],records
        reopened.close();app.processEvents()
print("Qt Maya reference picker, exact model pick/append, both editors and reopen PASS",flush=True)
