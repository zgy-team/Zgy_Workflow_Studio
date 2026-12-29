"""Launch the standalone Workflow Studio; no network access on startup."""
import contextlib
from pathlib import Path
import sys
import traceback


def main():
    from workflow_studio.kit_bootstrap import prepare_kit
    prepare_kit()
    from zgy_ui.qt import QtWidgets as w
    from workflow_studio.editor import StudioWindow
    app = w.QApplication.instance() or w.QApplication(sys.argv)
    window = StudioWindow()
    window.open_graph()
    window.show()
    return (getattr(app, "exec", None) or app.exec_)()


def launch_with_log():
    sys.argv.remove("--windows-launcher")
    log = Path(__file__).resolve().parent / "config" / "workflow_studio" / "windows-launcher.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf8", buffering=1) as stream:
        with contextlib.redirect_stdout(stream), contextlib.redirect_stderr(stream):
            try:
                return main()
            except Exception:
                traceback.print_exc()
                return 1


if __name__ == "__main__":
    sys.exit(launch_with_log() if "--windows-launcher" in sys.argv else main())
