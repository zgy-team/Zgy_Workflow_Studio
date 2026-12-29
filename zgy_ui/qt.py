"""Use one host-owned Qt binding; do not create QApplication here."""
from ._qt_binding import detect_qt

# A partially imported host binding (e.g. QtCore only) is still authoritative.
# Never load a second binding in a mixed or PyQt-owned process.
_BINDING=detect_qt()
if _BINDING=="PySide6":
    from PySide6 import QtCore, QtGui, QtWidgets
elif _BINDING=="PySide2":
    from PySide2 import QtCore, QtGui, QtWidgets
else:
    raise ImportError("Zgy UI Kit requires one available PySide2 or PySide6 binding; mixed Qt/PyQt hosts are not supported")
