"""Small Qt status label which never dictates a top-level window's width."""
from zgy_ui.qt import QtCore as c,QtWidgets as w

class CompactStatusLabel(w.QLabel):
    """Keep full status available via text()/tooltip, while clipping single line."""
    def __init__(self,text="",parent=None):
        super().__init__(parent)
        self.setProperty("dqRole","muted")
        self.setWordWrap(False)
        self.setTextFormat(c.Qt.PlainText)
        self.setSizePolicy(w.QSizePolicy.Ignored,w.QSizePolicy.Fixed)
        self.setText(text)
    def setText(self,text):
        text=str(text)
        super().setText(text)
        self.setToolTip(text)
        self.setAccessibleDescription(text)
    def sizeHint(self):
        hint=super().sizeHint()
        return c.QSize(min(hint.width(),100),hint.height())
    def minimumSizeHint(self):
        return c.QSize(0,super().minimumSizeHint().height())


class ActivePageStack(w.QStackedWidget):
    """Hidden workspace pages must not dictate the current window geometry."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.currentChanged.connect(lambda *_:self.updateGeometry())
    def _active_hint(self,minimum):
        page=self.currentWidget()
        if page is None:return c.QSize(0,0)
        hint=(page.minimumSizeHint() if minimum else page.sizeHint()).expandedTo(page.minimumSize())
        if not minimum:hint=hint.expandedTo(page.minimumSizeHint())
        hint=hint.boundedTo(page.maximumSize())
        margins=self.contentsMargins()
        return c.QSize(max(0,hint.width())+margins.left()+margins.right(),
                       max(0,hint.height())+margins.top()+margins.bottom())
    def minimumSizeHint(self):return self._active_hint(True)
    def sizeHint(self):return self._active_hint(False)
