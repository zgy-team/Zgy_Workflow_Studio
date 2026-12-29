"""Discoverable starter gallery. Opening examples never runs or saves them."""
from zgy_ui.qt import QtCore as c,QtWidgets as w
from zgy_ui.widgets import label,button
from zgy_ui.theme import apply_theme,theme_for
from .templates import available

class TemplatePicker(w.QDialog):
    def __init__(self,host,parent=None):
        super().__init__(parent);self.setWindowTitle("示例工作流");self.resize(590,410)
        layout=w.QVBoxLayout(self);layout.setContentsMargins(16,16,16,16);layout.setSpacing(10)
        layout.addWidget(label("从内置示例开始","heading"))
        layout.addWidget(label("选择 DCC 对应的示例，复制到画布后自由修改。不会自动运行或覆盖已保存的工作流。","muted"))
        self.items=w.QListWidget();layout.addWidget(self.items,1)
        self.details=label("","muted");layout.addWidget(self.details)
        self.load_button=button("载入到画布",self.accept,"primary");self.cancel_button=button("取消",self.reject)
        row=w.QHBoxLayout();row.addStretch(1);row.addWidget(self.cancel_button);row.addWidget(self.load_button);layout.addLayout(row)
        self.entries={t.id:t for t in available(host)}
        for t in self.entries.values():
            item=w.QListWidgetItem(t.host.capitalize()+"  ·  "+t.name)
            item.setData(c.Qt.UserRole,t.id);item.setToolTip(t.description);item.setSizeHint(c.QSize(180,46));self.items.addItem(item)
        self.items.currentItemChanged.connect(self.changed);self.items.itemDoubleClicked.connect(lambda _:self.accept())
        self.items.setCurrentRow(0)
        identifier=parent.window().property("dqTheme") if parent else None
        apply_theme(self,identifier or "liquid-dark")
        t=theme_for(self)
        self.items.setSpacing(4)
        self.items.setStyleSheet("QListWidget{background:"+t["input"]+";border:1px solid "+t["border"]+";border-radius:10px;padding:6px;outline:0;} QListWidget::item{background:"+t["surface"]+";border:1px solid "+t["border"]+";border-radius:7px;padding:8px;color:"+t["text"]+";} QListWidget::item:selected{background:"+t["selected"]+";border:1px solid "+t["highlight"]+";color:"+t["text"]+";}")
        self.details.setMinimumHeight(42)
    def changed(self,item,_=None):
        self.load_button.setEnabled(item is not None)
        self.details.setText(self.entries[item.data(c.Qt.UserRole)].description if item else "")
    def chosen(self):
        item=self.items.currentItem();return item.data(c.Qt.UserRole) if item else None
    def accept(self):
        if self.chosen():super().accept()
