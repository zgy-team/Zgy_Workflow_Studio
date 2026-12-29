"""Drag into Maya to add a Workflow Studio shelf button, without copying files."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
TAG="zgy/workflow-studio"

def verify_root(root=ROOT):
    root=Path(root).resolve()
    for file in ("maya_workflow_studio.py","workflow_studio/qt_host.py","workflow_studio/runtime/cli.py","run_workflow_task.py"):
        if not (root/file).is_file():raise RuntimeError("Extract the complete Workflow Studio package first")
    return root

def shelf_command(root):
    root=verify_root(root)
    return (
        "import sys\nfrom pathlib import Path\n"
        "root = Path("+repr(str(root))+").resolve()\n"
        "loaded = sys.modules.get('workflow_studio')\n"
        "if loaded is not None and Path(loaded.__file__).resolve().parent != root/'workflow_studio':\n"
        "    raise RuntimeError('A different Workflow Studio is loaded. Restart Maya before switching installations.')\n"
        "if str(root) in sys.path: sys.path.remove(str(root))\n"
        "sys.path.insert(0, str(root))\n"
        "import maya_workflow_studio\n"
        "if Path(maya_workflow_studio.__file__).resolve().parent != root: raise RuntimeError('Workflow Studio location mismatch; restart Maya')\n"
        "maya_workflow_studio.show()\n"
    )

def install_shelf(root=ROOT,cmds=None,mel=None):
    root=verify_root(root)
    if cmds is None or mel is None:
        from maya import cmds,mel
    if cmds.about(batch=True):raise RuntimeError("Install shelf button in interactive Maya")
    shelf_top=mel.eval("$tmpVar=$gShelfTopLevel")
    shelf=cmds.tabLayout(shelf_top,query=True,selectTab=True)
    if not shelf:raise RuntimeError("Choose a Maya shelf first")
    command=shelf_command(root)
    buttons=cmds.shelfLayout(shelf,query=True,childArray=True) or []
    owned=[]
    for button in buttons:
        try:
            if cmds.shelfButton(button,query=True,docTag=True)==TAG:owned.append(button)
        except (RuntimeError,TypeError):pass
    icon=root/"workflow_studio"/"resources"/"icons"/"workflow_studio.png"
    kwargs=dict(label="Workflow Studio",annotation="Open Zgy Workflow Studio",docTag=TAG,sourceType="python",
                command=command,image1=str(icon) if icon.is_file() else "pythonFamily.png")
    if owned:
        # Never delete or edit an unrelated existing legacy shelf button.
        cmds.shelfButton(owned[0],edit=True,**kwargs);return owned[0]
    return cmds.shelfButton(parent=shelf,**kwargs)

def onMayaDroppedPythonFile(*_):
    return install_shelf()
