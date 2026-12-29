"""MCP settings + explicit draft import through the real Qt editor."""
import os,sys,tempfile,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w
from workflow_studio.editor import StudioWindow
from workflow_studio.mcp_setup import MCPSetup
from workflow_studio.mcp.tools import Toolset
from workflow_studio.templates import build
app=w.QApplication.instance() or w.QApplication([])
with tempfile.TemporaryDirectory() as td:
    win=StudioWindow(td,host_filter="maya");win.show();win.open_graph();app.processEvents()
    graph=win._graph_window
    setup=MCPSetup(win);setup.show();app.processEvents()
    config=json.loads(setup.config.toPlainText())["mcpServers"]["zgy_workflow_studio"]
    assert config["command"]=="python" and len(config["args"])==1
    assert Path(config["args"][0]).is_file()
    setup.write_drafts.setChecked(True)
    assert json.loads(setup.config.toPlainText())["mcpServers"]["zgy_workflow_studio"]["args"][-1]=="--enable-draft-inbox"
    setup.close()
    inbox=Path(td)/"ai_drafts"
    t=Toolset(True,inbox)
    expected=build("maya-fbx").document()
    r=t.stage_workflow({"workflow":expected,"host":"maya"})
    path=inbox/r["filename"];before=path.read_bytes()
    with patch("workflow_studio.mcp.tools.INBOX",inbox),patch.object(w.QFileDialog,"getOpenFileName",return_value=(str(path),"JSON")):
        graph.open_ai_draft()
    assert graph.document().document()==expected
    assert not graph.process.busy and path.read_bytes()==before
    wrong=t.stage_workflow({"workflow":build("blender-fbx").document(),"host":"blender"})
    try:graph.load(inbox/wrong["filename"])
    except ValueError:pass
    else:raise AssertionError("Cross-DCC draft accepted")
    assert graph.document().document()==expected
    assert win.close()
print("MCP UI settings and draft import: pass")
