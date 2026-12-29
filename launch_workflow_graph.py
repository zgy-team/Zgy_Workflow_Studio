"""Launch the free-node graph editor with a standalone Qt application."""
import sys
def main():
    from workflow_studio.kit_bootstrap import prepare_kit
    prepare_kit()
    from zgy_ui.qt import QtWidgets as w
    from workflow_studio.graph_editor import GraphWindow
    app=w.QApplication.instance() or w.QApplication(sys.argv)
    window=GraphWindow();window.show()
    return (getattr(app,"exec",None) or app.exec_)()
if __name__=="__main__":sys.exit(main())
