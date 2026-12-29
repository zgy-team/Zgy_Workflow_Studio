"""Qt embedding without owning the host event loop."""
from zgy_ui.qt import QtCore as c, QtWidgets as w
from .editor import StudioWindow
from .host_context import require_host
from .catalog import ModuleSpec

class MayaStudioWindow(StudioWindow):
    def document(self,allow_invalid=False):
        wf=super().document(allow_invalid=allow_invalid)
        return wf if allow_invalid else require_host(wf,"maya")

    def refresh_shelf(self):
        super().refresh_shelf()
        reg=self.registry()
        for i in range(self.shelf.count()):
            item=self.shelf.item(i);spec=reg.get(item.data(c.Qt.UserRole))
            if isinstance(spec,ModuleSpec) and "maya" not in spec.hosts:item.setHidden(True)

_WINDOW=None

def show_studio(parent=None,config_directory=None,host=None):
    """Return one modeless window using the caller's QApplication."""
    global _WINDOW
    if not isinstance(w.QApplication.instance(),w.QApplication):
        raise RuntimeError("A running QApplication is required")
    if _WINDOW is None:
        window=(MayaStudioWindow if host=="maya" else StudioWindow)(config_directory,parent)
        window.setWindowFlag(c.Qt.Window,True)
        window.setAttribute(c.Qt.WA_DeleteOnClose,True)
        def released(*_):
            global _WINDOW
            if _WINDOW is window:_WINDOW=None
        window.destroyed.connect(released)
        _WINDOW=window
    _WINDOW.show();_WINDOW.raise_();_WINDOW.activateWindow()
    return _WINDOW


def show_maya(config_directory=None):
    """Native Maya main-window parenting. Call from Maya's Python Script Editor."""
    from maya import OpenMayaUI
    from maya import cmds
    if cmds.about(batch=True):
        raise RuntimeError("Interactive Maya is required; use standalone Studio or CLI in batch")
    ptr=OpenMayaUI.MQtUtil.mainWindow()
    if not ptr:raise RuntimeError("Maya main window unavailable")
    if w.__name__.startswith("PySide6"):
        from shiboken6 import wrapInstance
    else:
        from shiboken2 import wrapInstance
    parent=wrapInstance(int(ptr),w.QWidget)
    return show_studio(parent,config_directory,host="maya")
