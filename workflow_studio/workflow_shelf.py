"""Shared in-place workflow library for graph editing and quick run."""
from zgy_ui.qt import QtCore as c,QtWidgets as w
from zgy_ui.widgets import button
from zgy_ui.theme import theme_for
from .compact_status import CompactStatusLabel,ActivePageStack
from .workflow_library import WorkflowLibrary
from .templates import available
from .studio_icons import icon

class WorkflowShelf(w.QWidget):
    changed=c.Signal(str,str)
    activated=c.Signal(str,str)
    def __init__(self,config,host,parent=None):
        super().__init__(parent);self.library=WorkflowLibrary(config,host);self.host=host;self.saved={};self.builtins={t.id:t for t in available(host)}
        self.kind="builtin";self.issues=[]
        outer=w.QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(5)
        tabs=w.QHBoxLayout();tabs.setSpacing(4);outer.addLayout(tabs)
        self.builtin_tab=button("内置",lambda:self.switch("builtin"))
        self.saved_tab=button("已保存",lambda:self.switch("saved"))
        self.group=w.QButtonGroup(self);self.group.setExclusive(True)
        for b in (self.builtin_tab,self.saved_tab):
            b.setCheckable(True);self.group.addButton(b);tabs.addWidget(b,1)
        self.search=w.QLineEdit();self.search.setPlaceholderText("搜索工作流名称 / DCC / 格式");self.search.setClearButtonEnabled(True);outer.addWidget(self.search)
        self.stack=ActivePageStack();outer.addWidget(self.stack,1)
        self.builtin_list=w.QListWidget();self.saved_list=w.QListWidget()
        for kind,view in (("builtin",self.builtin_list),("saved",self.saved_list)):
            view.setIconSize(c.QSize(22,22));view.setSpacing(3);view.setMinimumHeight(55);view.setSizePolicy(w.QSizePolicy.Ignored,w.QSizePolicy.Expanding)
            self.stack.addWidget(view)
            view.currentItemChanged.connect(lambda *_args,k=kind:self._notify(k))
            view.itemDoubleClicked.connect(lambda item,k=kind:self.activated.emit(k,item.data(c.Qt.UserRole)))
        for t in self.builtins.values():
            item=self._item(t.name,"%s · v%s · %d 节点"%(t.host.capitalize(),t.version,t.nodes),t.id,t.description)
            self.builtin_list.addItem(item)
        self.builtin_list.setCurrentRow(0)
        self.info=CompactStatusLabel("");outer.addWidget(self.info)
        self.refresh_button=button("刷新工作流",self.refresh,"ghost");outer.addWidget(self.refresh_button)
        self.search.textChanged.connect(self._filter)
        self.refresh();self.switch("builtin");self.refresh_theme()

    @staticmethod
    def _item(title,subtitle,ident,tooltip):
        item=w.QListWidgetItem(title+"\n"+subtitle);item.setSizeHint(c.QSize(140,54))
        item.setData(c.Qt.UserRole,ident);item.setToolTip(tooltip);return item

    def refresh_theme(self):
        t=theme_for(self)
        style="QListWidget{background:"+t["input"]+";border:0;border-radius:7px;padding:3px;outline:0;} QListWidget::item{background:"+t["surface"]+";border:1px solid "+t["border"]+";border-radius:7px;padding:5px;color:"+t["text"]+";} QListWidget::item:selected{background:"+t["selected"]+";border:1px solid "+t["highlight"]+";color:"+t["text"]+";}"
        formats={"abc":"cube","fbx":"bones","selection-fbx":"bones","obj-snapshot":"mesh","camera-preview":"camera","scene-report":"inspect","timing-report":"clock","transform-report":"transform"}
        for view in (self.builtin_list,self.saved_list):
            view.setStyleSheet(style)
            for i in range(view.count()):
                item=view.item(i)
                t=self.builtins.get(item.data(c.Qt.UserRole)) if view is self.builtin_list else None
                item.setIcon(icon(formats.get(t.format_id,"layers") if t else "layers",self,t.host.capitalize() if t else "",22))

    def refresh(self,select=None):
        keep=select or (self.saved_list.currentItem().data(c.Qt.UserRole) if self.saved_list.currentItem() else None)
        try:rows,self.issues=self.library.list()
        except (ValueError,RuntimeError,OSError) as exc:
            self.info.setText(str(exc));return
        self.saved={x.ident:x for x in rows}
        view=self.saved_list;view.blockSignals(True);view.clear()
        for x in rows:
            item=self._item(x.name,"%d 节点 · %d 连线"%(len(x.graph.nodes),len(x.graph.edges)),x.ident,x.name)
            view.addItem(item)
            if x.ident==keep:view.setCurrentItem(item)
        if view.currentItem() is None and view.count():view.setCurrentRow(0)
        view.blockSignals(False)
        self.refresh_theme()
        self.builtin_tab.setText("内置 %d"%len(self.builtins));self.saved_tab.setText("已保存 %d"%len(rows))
        if select:self.search.clear()
        self._filter()
        if select:self.switch("saved")
        else:self._notify(self.kind)

    def _filter(self,*_):
        words=self.search.text().casefold().split()
        for view in (self.builtin_list,self.saved_list):
            view.blockSignals(True)
            for i in range(view.count()):
                item=view.item(i);hay=(item.text()+" "+item.toolTip()+" "+str(item.data(c.Qt.UserRole))).casefold()
                item.setHidden(not all(word in hay for word in words))
            current=view.currentItem()
            if current is not None and current.isHidden():
                view.setCurrentItem(None);view.clearSelection()
            view.blockSignals(False)
        self._notify(self.kind)

    def switch(self,kind):
        self.kind=kind
        self.stack.setCurrentWidget(self.builtin_list if kind=="builtin" else self.saved_list)
        (self.builtin_tab if kind=="builtin" else self.saved_tab).setChecked(True)
        self._notify(kind)

    def current(self):
        view=self.builtin_list if self.kind=="builtin" else self.saved_list
        item=view.currentItem();return self.kind,item.data(c.Qt.UserRole) if item and not item.isHidden() else ""

    def _notify(self,kind):
        if kind!=self.kind:return
        k,ident=self.current()
        if k=="builtin" and ident:
            text=self.builtins[ident].description
        elif ident:
            text="已保存的本地快照 · 打开或追加副本"
        elif self.search.text().strip():text="请选择搜索结果中的工作流。没有匹配时可清空搜索。"
        elif k=="builtin":text="请选择内置工作流。"
        else:text="暂无已保存工作流，先在画布保存。"
        if self.issues and k=="saved":text+="（%d 个文件无法读取）"%len(self.issues)
        if hasattr(self,"info"):self.info.setText(text)
        self.changed.emit(k,ident)

    def resolve_saved(self,ident):
        known=self.saved.get(ident)
        if not known:raise ValueError("请选择已保存工作流")
        actual=self.library.load(ident)
        if actual.digest!=known.digest:raise RuntimeError("工作流已被其他窗口更新，请刷新后核对")
        return actual
