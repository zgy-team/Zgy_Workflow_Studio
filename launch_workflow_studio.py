"""Launch the standalone Workflow Studio; no network access on startup."""
import sys
def main():
    from workflow_studio.kit_bootstrap import prepare_kit
    prepare_kit()
    from zgy_ui.qt import QtWidgets as w
    from workflow_studio.editor import StudioWindow
    app=w.QApplication.instance() or w.QApplication(sys.argv)
    window=StudioWindow();window.open_graph();window.show()
    return (getattr(app,"exec",None) or app.exec_)()
if __name__=="__main__":sys.exit(main())
