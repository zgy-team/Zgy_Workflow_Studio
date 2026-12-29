"""Viewport size hints are independent of scrollable content height."""
from zgy_ui.qt import QtCore as c,QtWidgets as w

class BoundedScrollArea(w.QScrollArea):
    """A real scroll area with bounded preferred and minimum viewport hints.

    Content keeps its own full minimum size and remains reachable by the
    scrollbars. This prevents dynamic cards/forms from requesting a window
    as tall as all items, including when a host style adjusts contents.
    """
    def __init__(self,parent=None,preferred=(220,240),minimum=(48,48)):
        super().__init__(parent)
        self._preferred=c.QSize(*preferred)
        self._minimum=c.QSize(*minimum)
        self.setWidgetResizable(True)
        self.setSizeAdjustPolicy(w.QAbstractScrollArea.AdjustIgnored)
        self.setSizePolicy(w.QSizePolicy.Expanding,w.QSizePolicy.Expanding)
    def sizeHint(self):return c.QSize(self._preferred)
    def minimumSizeHint(self):return c.QSize(self._minimum)
