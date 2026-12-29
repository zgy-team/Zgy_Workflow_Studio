"""Launch the standalone export job editor in Python with PySide2 or PySide6."""
import sys

def main():
    try:
        from zgy_ui.qt import QtWidgets as w
    except ImportError as exc:
        raise SystemExit("需要已安装 PySide2 或 PySide6 的 Python 环境。") from exc
    from export_workbench.editor import EditorWindow
    app=w.QApplication.instance() or w.QApplication(sys.argv)
    window=EditorWindow()
    window.show()
    return (getattr(app,"exec",None) or app.exec_)()

if __name__=="__main__":
    sys.exit(main())
