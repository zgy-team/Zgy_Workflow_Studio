"""Use the host's existing Qt binding; do not create QApplication here."""
import sys

if "PySide6.QtWidgets" in sys.modules and "PySide2.QtWidgets" not in sys.modules:
    from PySide6 import QtCore, QtGui, QtWidgets
else:
    try:
        from PySide2 import QtCore, QtGui, QtWidgets
    except ImportError:
        from PySide6 import QtCore, QtGui, QtWidgets
