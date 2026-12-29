"""Compact keyboard-first node search, tied to the current canvas."""
from zgy_ui.qt import QtCore as c,QtWidgets as w
from zgy_ui.theme import apply_theme,theme_for
from zgy_ui.widgets import label,button
from .studio_icons import glyph,icon
from .graph_canvas import ARTIFACT_LABELS

class NodeSearch(w.QDialog):
    def __init__(self,registry,host,parent=None,connections=None):
        super().__init__(parent,c.Qt.Dialog|c.Qt.FramelessWindowHint)
        self.registry=registry;self.host=host;self.choice=None;self.choice_port=None;self.connections=connections;self.resize(460 if connections is not None else 420,395)
        layout=w.QVBoxLayout(self);layout.setContentsMargins(13,13,13,13);layout.setSpacing(6)
        line=w.QHBoxLayout();layout.addLayout(line);line.addWidget(label("连接兼容节点" if connections is not None else "添加节点","heading"),1);line.addWidget(button("关闭",self.reject,"ghost"))
        self.search=w.QLineEdit();self.search.setPlaceholderText("搜索命令、模块或 DCC…");layout.addWidget(self.search)
        self.list=w.QListWidget();self.list.setIconSize(c.QSize(20,20));layout.addWidget(self.list,1)
        self.search.textChanged.connect(self.refresh);self.search.returnPressed.connect(self.choose)
        self.list.itemDoubleClicked.connect(lambda *_:self.choose());self.list.itemActivated.connect(lambda *_:self.choose())
        layout.addWidget(label("Enter 创建并连线 · Esc 取消" if connections is not None else "Enter 添加 · Esc 取消 · 双击节点编辑属性","muted"))
        apply_theme(self,parent.window().property("dqTheme") or "liquid-dark" if parent else "liquid-dark")
        t=theme_for(self)
        self.list.setStyleSheet("QListWidget{background:"+t["input"]+";border:1px solid "+t["border"]+";border-radius:8px;padding:4px;}QListWidget::item{padding:6px;border-radius:5px;}QListWidget::item:selected{background:"+t["selected"]+";color:"+t["text"]+";}")
        self.refresh();self.search.setFocus()
    def refresh(self,*_):
        query=self.search.text().strip().casefold();self.list.clear()
        if self.connections is None:
            rows=[]
            for ref,spec in sorted(self.registry.entries.items(),key=lambda x:(x[1].category,x[1].label)):
                if not self.registry.visible(ref) or not self.registry.enabled(ref):continue
                tags=self.registry.dcc_tags(ref)
                if self.host and not tags<={self.host,"common"}:continue
                rows.append((ref,None))
        else:rows=[(choice.ref,choice) for choice in self.connections]
        for ref,choice in rows:
            spec=self.registry.get(ref)
            title=spec.label+"   ·   "+self.registry.dcc_label(ref)+" / "+spec.category
            if choice is not None:
                title+="  |  "+("输出" if choice.output else "输入")+" "+ARTIFACT_LABELS.get(choice.artifact,choice.artifact)+" · "+choice.port
            if query and query not in (title+ref).casefold():continue
            item=w.QListWidgetItem(title);item.setData(c.Qt.UserRole,ref)
            if choice is not None:item.setData(c.Qt.UserRole+1,choice.port)
            item.setToolTip(ref if choice is None else ref+" / "+choice.port)
            item.setIcon(icon(glyph(ref),self,self.registry.dcc_label(ref),20));self.list.addItem(item)
        if self.list.count():self.list.setCurrentRow(0)
    def choose(self):
        item=self.list.currentItem()
        if item:
            self.choice=item.data(c.Qt.UserRole);self.choice_port=item.data(c.Qt.UserRole+1);self.accept()
