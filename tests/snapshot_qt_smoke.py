"""Real Qt quick-run template search, single-frame validation and typed preflight."""
import os,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w, QtCore as c
from workflow_studio.editor import StudioWindow
from workflow_studio.templates import available
app=w.QApplication.instance() or w.QApplication([])
with tempfile.TemporaryDirectory() as td:
    root=Path(td).resolve()
    for host in ("maya","blender"):
        src=root/("fixture.ma" if host=="maya" else "fixture.blend");src.touch()
        win=StudioWindow(root/host,host_filter=host);win.show();win.open_quick();app.processEvents()
        qc=win._quick_window;sh=qc.shelf
        sh.switch("builtin")
        sh.search.setText(host+"-obj");app.processEvents()
        visible=[sh.builtin_list.item(i) for i in range(sh.builtin_list.count()) if not sh.builtin_list.item(i).isHidden()]
        assert len(visible)==1 and visible[0].data(c.Qt.UserRole)==host+"-obj"
        sh.builtin_list.setCurrentItem(visible[0]);app.processEvents()
        assert qc.builtin_id==host+"-obj" and qc.run_button.isEnabled()
        qc.params._basic[("source","source")].setText(str(src))
        qc.params._basic[("output","directory")].setText(str(root))
        qc.params.fields[("selection","targets")][1].setPlainText("|Mesh" if host=="maya" else "Mesh")
        on,a,b=qc.params._basic[("frames","frames")]
        on.setChecked(True);a.setValue(1);b.setValue(2)
        try:qc.params.check_required(qc.params.graph())
        except ValueError:pass
        else:raise AssertionError("Multi-frame OBJ accepted")
        b.setValue(1)
        plan=qc.preview();assert plan and plan.outputs[0].path==root/"fixture_obj.obj"
        assert not qc.process.busy
        sh.search.setText("not-a-template-at-all");app.processEvents()
        assert not qc.builtin_id and not qc.run_button.isEnabled()
        sh.search.clear();app.processEvents()
        assert sum(not sh.builtin_list.item(i).isHidden() for i in range(sh.builtin_list.count()))==len(available(host))
        assert win.close()
print("Snapshot quick run: search + real parameter fields + single frame preflight OK")
