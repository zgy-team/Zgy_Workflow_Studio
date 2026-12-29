"""Drag into Maya to enable a local read-only connection, no PySide import."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parent
WINDOW="zgy_workflow_studio_bridge"

def _adapter():
    if not (ROOT/"workflow_studio"/"runtime"/"adapters"/"maya"/"bridge.py").is_file():
        raise RuntimeError("请解压完整工作台")
    loaded=sys.modules.get("workflow_studio")
    if loaded is not None and Path(loaded.__file__).resolve().parent!=ROOT/"workflow_studio":
        raise RuntimeError("另一套工作台已加载；切换目录请重启 Maya")
    if str(ROOT) in sys.path:sys.path.remove(str(ROOT))
    sys.path.insert(0,str(ROOT))
    from workflow_studio.runtime.adapters.maya import bridge
    return bridge

def stop(*_):_adapter().stop()

def show():
    import maya.cmds as cmds
    if cmds.about(batch=True):raise RuntimeError("请在 Maya 交互界面启动连接")
    adapter=_adapter()
    if cmds.window(WINDOW,exists=True):
        server=adapter.connection()
        if server and server.running:cmds.showWindow(WINDOW);return WINDOW
        cmds.deleteUI(WINDOW)
    server=adapter.start()
    try:
        window=cmds.window(WINDOW,title="Zgy Workflow Studio · 本机连接",widthHeight=(480,160),sizeable=False,closeCommand=lambda *_:stop())
        cmds.columnLayout(adjustableColumn=True,rowSpacing=8)
        cmds.text(label="只读连接已启用 · 不执行或修改场景",align="left")
        cmds.text(label="复制配对码，粘贴到独立工作台「工具 → 宿主连接」",align="left")
        cmds.textField(text=server.pairing.code(),editable=False)
        def close(*_):
            adapter.stop()
            if cmds.window(window,exists=True):cmds.deleteUI(window)
        cmds.button(label="断开并关闭",command=close)
        cmds.showWindow(window);return window
    except BaseException:adapter.stop();raise

def onMayaDroppedPythonFile(*_):return show()
