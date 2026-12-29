"""Check a candidate Python/Qt runtime without opening or changing user scenes."""
import json
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    if sys.version_info < (3, 8):
        raise RuntimeError("Python 3.8+ required")
    smoke = "--smoke" in sys.argv
    if smoke:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from workflow_studio.kit_bootstrap import prepare_kit
    with tempfile.TemporaryDirectory(prefix="zgy-studio-probe-") as folder:
        selection = prepare_kit(config=folder if smoke else None)
        from zgy_ui.qt import QtCore, QtWidgets
        from workflow_studio.version import __version__
        if smoke:
            from workflow_studio.editor import StudioWindow
            app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(["studio-probe"])
            window = StudioWindow(config_directory=folder)
            window.open_graph()
            window.show()
            app.processEvents()
            if not window.isVisible():
                raise RuntimeError("Studio window failed to open")
            window.close()
            app.processEvents()
        print("ZGY_RUNTIME_OK " + json.dumps({
            "python": sys.version.split()[0], "qt": QtCore.qVersion(),
            "version": __version__, "kit": selection["source"]
        }, ensure_ascii=True))


if __name__ == "__main__":
    main()
