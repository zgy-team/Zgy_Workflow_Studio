"""Scope-local Studio dialogs; no application-wide QSS or native QMessageBox."""
from zgy_ui.qt import QtCore as c,QtWidgets as w
from zgy_ui.widgets import label,button
from zgy_ui.theme import apply_theme

class StudioDialog(w.QDialog):
    def __init__(self,parent,title,message,question=True):
        super().__init__(parent,c.Qt.Dialog|c.Qt.FramelessWindowHint)
        self.setWindowTitle(title);self.setWindowModality(c.Qt.WindowModal);self.setMinimumWidth(380);self.setMaximumWidth(530)
        self.setObjectName("zgyStudioDialog")
        layout=w.QVBoxLayout(self);layout.setContentsMargins(20,16,20,16);layout.setSpacing(14)
        header=w.QHBoxLayout();layout.addLayout(header)
        header.addWidget(label(title,"heading"),1)
        close=button("×",self.reject,"ghost");close.setAccessibleName("关闭");close.setFixedWidth(30);close.setAutoDefault(False);header.addWidget(close)
        detail=label(str(message));detail.setWordWrap(True);detail.setTextFormat(c.Qt.PlainText);layout.addWidget(detail)
        row=w.QHBoxLayout();row.setSpacing(8);layout.addLayout(row);row.addStretch(1)
        self.cancel_button=button("取消",self.reject)
        self.confirm_button=button("确认" if question else "知道了",self.accept,"primary")
        self.confirm_button.setAutoDefault(not question)
        if question:
            self.cancel_button.setAutoDefault(True);self.cancel_button.setDefault(True);row.addWidget(self.cancel_button)
        else:self.cancel_button.hide();self.confirm_button.setDefault(True)
        row.addWidget(self.confirm_button)
        theme=parent.window().property("dqTheme") if parent else None
        apply_theme(self,theme or "liquid-dark")
        self.resize(470,self.sizeHint().height())
        if question:self.cancel_button.setFocus(c.Qt.OtherFocusReason)
    def showEvent(self,event):
        super().showEvent(event)
        parent=self.parentWidget()
        if parent:
            window=parent.window();center=window.mapToGlobal(window.rect().center())
            screen=window.screen() if hasattr(window,"screen") else w.QApplication.primaryScreen()
            rect=screen.availableGeometry() if screen else None
            pos=center-self.rect().center()
            if rect:
                pos.setX(max(rect.left(),min(pos.x(),rect.right()-self.width()+1)))
                pos.setY(max(rect.top(),min(pos.y(),rect.bottom()-self.height()+1)))
            self.move(pos)

def confirm(parent,title,message):
    dialog=StudioDialog(parent,title,message,True)
    try:return (getattr(dialog,"exec",None) or dialog.exec_)()==w.QDialog.Accepted
    finally:dialog.deleteLater()

def inform(parent,title,message):
    dialog=StudioDialog(parent,title,message,False)
    try:(getattr(dialog,"exec",None) or dialog.exec_)()
    finally:dialog.deleteLater()
