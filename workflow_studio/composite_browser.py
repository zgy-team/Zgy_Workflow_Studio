
"""Read-only, per-instance composite drill-down. Parent drafts remain untouched."""
import json
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from zgy_ui.widgets import GlassCard,label,button
from zgy_ui.theme import theme_for
from .bounded_scroll import BoundedScrollArea
from .compact_status import CompactStatusLabel
from .graph import GraphWorkflow,GraphNode,ports
from .graph_composite import project_composite
from .graph_canvas import GraphScene,GraphView,NodeItem,wire_path,COLORS,ARTIFACT_LABELS
from .model import Composite,ModuleInstance,MAX_DEPTH
from .parameter_ui import parameter_title,parameter_help
from .studio_icons import bind as icon_button,refresh_buttons

class _BrowseView(GraphView):
    """Same pan/zoom material, no authoring or execution shortcuts."""
    def mousePressEvent(self,event):
        self.scene().window.cancel_pending_fit()
        if event.button()==c.Qt.MiddleButton:super().mousePressEvent(event)
        else:w.QGraphicsView.mousePressEvent(self,event)
    def mouseMoveEvent(self,event):
        if self._pan is not None:super().mouseMoveEvent(event)
        else:w.QGraphicsView.mouseMoveEvent(self,event)
    def mouseReleaseEvent(self,event):
        if self._pan is not None:super().mouseReleaseEvent(event)
        else:w.QGraphicsView.mouseReleaseEvent(self,event)
    def mouseDoubleClickEvent(self,event):
        if event.button()==c.Qt.LeftButton:
            item=self.itemAt(self._pos(event))
            while item is not None and not isinstance(item,NodeItem):item=item.parentItem()
            if item is not None:
                self.scene().window.open_node(item.ident);event.accept();return
        event.accept()
    def keyPressEvent(self,event):
        if event.key()==c.Qt.Key_Escape:self.scene().window.back()
        elif event.key()==c.Qt.Key_F:
            self.scene().window.cancel_pending_fit();self.scene().window.fit()
        else:w.QGraphicsView.keyPressEvent(self,event)
        event.accept()
    def dragEnterEvent(self,event):event.ignore()
    def dragMoveEvent(self,event):event.ignore()
    def dropEvent(self,event):event.ignore()


class _Boundary(w.QGraphicsRectItem):
    """Presentation-only interface block (not an authored or executable node)."""
    WIDTH=190
    def __init__(self,browser,entries,input_side):
        super().__init__(0,0,self.WIDTH,42+28*len(entries));self.browser=browser;self.entries=entries
        self.input_side=input_side;self.labels=[];self.dots=[]
        self.setAcceptedMouseButtons(c.Qt.NoButton)
        self.header=w.QGraphicsSimpleTextItem("模块输入" if input_side else "模块输出",self)
        font=self.header.font();font.setBold(True);font.setPointSizeF(10);self.header.setFont(font);self.header.setPos(12,8)
        self.header.setAcceptedMouseButtons(c.Qt.NoButton)
        for i,port in enumerate(entries):
            y=42+i*28;item=w.QGraphicsSimpleTextItem(self)
            title=port["name"]+" · "+ARTIFACT_LABELS.get(port["artifact"],port["artifact"])
            font=item.font();font.setPointSizeF(9);item.setFont(font)
            item.setText(g.QFontMetrics(font).elidedText(title,c.Qt.ElideRight,self.WIDTH-26));item.setPos(12,y-item.boundingRect().height()/2)
            item.setToolTip(title+(" · 必填" if port["required"] else " · 可选"));item.setAcceptedMouseButtons(c.Qt.NoButton);self.labels.append(item)
            dot=w.QGraphicsEllipseItem(-4,-4,8,8,self);dot.setPos(self.WIDTH if input_side else 0,y)
            color=g.QColor(COLORS.get(port["artifact"],"#c7c7c7"));dot.setPen(g.QPen(color,1.5));dot.setBrush(color)
            dot.setAcceptedMouseButtons(c.Qt.NoButton);self.dots.append(dot)
        self.refresh_theme()
    def refresh_theme(self):
        t=theme_for(self.browser);self.header.setBrush(g.QColor(t["text"]))
        for label_ in self.labels:label_.setBrush(g.QColor(t["muted"]))
        self.update()
    def paint(self,painter,option,widget=None):
        t=theme_for(self.browser);painter.save();painter.setRenderHint(g.QPainter.Antialiasing)
        painter.setPen(g.QPen(g.QColor(t["border"]),1.2,c.Qt.DashLine));painter.setBrush(g.QColor(t["panel"]))
        painter.drawRoundedRect(self.rect().adjusted(.6,.6,-.6,-.6),9,9)
        painter.restore()


class CompositeBrowser(w.QWidget):
    def __init__(self,editor):
        super().__init__(editor);self.editor=editor;self.frames=[];self.nodes={};self.edges=[];self._reg=None
        self._boundaries=[];self._fit_pending=False;self._fitting=False
        outer=w.QVBoxLayout(self);outer.setContentsMargins(8,8,8,8);outer.setSpacing(5);outer.setSizeConstraint(w.QLayout.SetNoConstraint)
        row=w.QHBoxLayout();outer.addLayout(row)
        self.root_button=button("返回主画布",editor.close_composite_browser);row.addWidget(icon_button(self.root_button,"library"))
        self.back_button=button("上一级",self.back);row.addWidget(icon_button(self.back_button,"undo"))
        self.breadcrumb=CompactStatusLabel("");row.addWidget(self.breadcrumb,1)
        self.fit_button=button("适应视图",self.fit);row.addWidget(icon_button(self.fit_button,"fit"))
        self.edit_button=button("编辑模块版本",self.edit_version);row.addWidget(self.edit_button)
        self.edit_button.setToolTip("打开模块封装中的可编辑副本，保存为新版本，不改变原工作流。")
        self.split=w.QSplitter();outer.addWidget(self.split,1)
        canvas=GlassCard("模块内部 · 只读");self.split.addWidget(canvas)
        self.scene=GraphScene(self);self.view=_BrowseView(self.scene);self.view.setAcceptDrops(False);self.view.setDragMode(w.QGraphicsView.NoDrag)
        canvas.content.addWidget(self.view,1)
        footer=w.QHBoxLayout();canvas.content.addLayout(footer)
        self.canvas_info=CompactStatusLabel("");footer.addWidget(self.canvas_info,1)
        self.zoom_label=label("100%","muted",False);self.zoom_label.setFixedWidth(52);self.zoom_label.setAlignment(c.Qt.AlignRight|c.Qt.AlignVCenter);footer.addWidget(self.zoom_label)
        self.view.zoomChanged.connect(lambda v:self.zoom_label.setText("%d%%"%round(v*100)))
        inspector=GlassCard("子节点属性");self.split.addWidget(inspector)
        self.details=BoundedScrollArea(preferred=(290,220),minimum=(48,48));self.body=w.QWidget()
        self.form=w.QFormLayout(self.body);self.form.setFormAlignment(c.Qt.AlignTop|c.Qt.AlignLeft);self.form.setRowWrapPolicy(w.QFormLayout.WrapLongRows)
        self.form.setContentsMargins(3,3,3,3);self.form.setVerticalSpacing(7);self.details.setWidget(self.body);inspector.content.addWidget(self.details,1)
        self.split.setSizes([780,300])
        self.scene.selectionChanged.connect(self.selection)
        self.fit_timer=c.QTimer(self);self.fit_timer.setSingleShot(True);self.fit_timer.timeout.connect(self._finish_fit)

    def registry(self):return self._reg
    def queue_save(self,*_):pass  # preview has no persistence or editing
    def update_canvas_info(self):
        self.canvas_info.setText("%d 个子节点 · %d 条内部连线 | 双击子模块进入 · 中键平移 · 滚轮缩放"%(len(self.nodes),len(self.edges)))
    def cancel_pending_fit(self):
        self._fit_pending=False
        if hasattr(self,"fit_timer"):self.fit_timer.stop()
    def request_fit(self):
        self._fit_pending=True
        if self.view.isVisible():self.fit();self.fit_timer.start(60)
    def _finish_fit(self):
        if self._fit_pending and self.view.isVisible():self._fit_pending=False;self.fit()
    def fit(self):
        if self._fitting or not self.nodes:return
        self._fitting=True
        try:
            rect=self.scene.itemsBoundingRect().adjusted(-30,-30,30,30);vp=self.view.viewport().size()
            zoom=max(.01,min(1.,max(1,vp.width()-8)/rect.width(),max(1,vp.height()-8)/rect.height()))
            self.view.setTransformationAnchor(w.QGraphicsView.NoAnchor);self.view.resetTransform();self.view.scale(zoom,zoom)
            self.view.centerOn(rect.center());self.view.setTransformationAnchor(w.QGraphicsView.AnchorUnderMouse);self.view.zoomChanged.emit(zoom)
        finally:self._fitting=False

    def open_root(self,reg,instance,root_name):
        self.reset();self._reg=reg;self.root_name=root_name
        self._push(instance)

    def _push(self,instance):
        if len(self.frames)>=MAX_DEPTH:raise ValueError("超过模块嵌套深度")
        spec,children=project_composite(self._reg,instance)
        if any(f["instance"].ref==instance.ref for f in self.frames):raise ValueError("模块递归")
        self.frames.append(dict(instance=instance,spec=spec,children=children,view=None,selection=None))
        self._render()
    def _capture(self):
        if not self.frames:return
        current=self.frames[-1]
        current["view"]=(self.view.transform(),self.view.mapToScene(self.view.viewport().rect().center()))
        current["selection"]=next((i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem)),None)
    def open_node(self,ident):
        if ident not in self.nodes:return
        inst=ModuleInstance.parse({k:self.nodes[ident][k] for k in ("id","ref","params")})
        spec=self._reg.get(inst.ref)
        if isinstance(spec,Composite) and spec.graph:
            self.cancel_pending_fit();self._capture();self._push(inst)
        else:self.scene.clearSelection();self.scene.items_by_id[ident].setSelected(True)
    def back(self):
        if len(self.frames)<2:self.editor.close_composite_browser();return
        self.cancel_pending_fit();self.frames.pop();self._render()
    def edit_version(self):
        if self.frames:self.editor.edit_composite_version(self._reg,self.frames[-1]["spec"])

    def reset(self):
        self.cancel_pending_fit();self.frames=[];self._boundaries=[];self.nodes={};self.edges=[];self._reg=None
        self.scene.clear()
        while self.form.rowCount():self.form.removeRow(0)

    def _render(self):
        current=self.frames[-1];spec=current["spec"];children=current["children"]
        raw_nodes=[GraphNode(child,0,0).document() for child in children]
        graph=GraphWorkflow.parse(dict(schema=2,name=spec.label,nodes=raw_nodes,edges=spec.raw["edges"],composites=self._reg.manifests_for(children)))
        self.nodes={n.id:n.document() for n in graph.nodes};self.edges=[e.document() for e in graph.edges]
        depth={n.id:0 for n in graph.nodes};vertical={};outgoing={}
        for e in self.edges:outgoing.setdefault(e["source"],[]).append(e["target"])
        for ident in graph.order():
            row=self.nodes[ident];child_spec=self._reg.get(row["ref"]);ins,outs=ports(child_spec)
            row["x"]=depth[ident]*330;row["y"]=vertical.get(depth[ident],0)
            vertical[depth[ident]]=row["y"]+83+25*max(1,len(ins),len(outs))+55
            for target in outgoing.get(ident,[]):depth[target]=max(depth[target],depth[ident]+1)
        self._boundaries=[];self.scene.rebuild()
        for item in self.scene.items_by_id.values():item.setFlag(w.QGraphicsItem.ItemIsMovable,False)
        self._draw_boundaries(spec);self.refresh_theme()
        path=[self.root_name]+[f["spec"].label+" v"+f["spec"].raw["version"] for f in self.frames]
        self.breadcrumb.setText("  /  ".join(path));self.back_button.setEnabled(True)
        self.edit_button.setEnabled(self.editor.can_edit_composite_version(spec))
        self.update_canvas_info()
        if current["selection"] in self.scene.items_by_id:self.scene.items_by_id[current["selection"]].setSelected(True)
        else:self.selection()
        if current["view"] is None:self.request_fit()
        else:
            self.cancel_pending_fit();transform,center=current["view"]
            self.view.setTransformationAnchor(w.QGraphicsView.NoAnchor);self.view.setTransform(transform);self.view.centerOn(center)
            self.view.setTransformationAnchor(w.QGraphicsView.AnchorUnderMouse);self.view.zoomChanged.emit(transform.m11())

    def _draw_boundaries(self,spec):
        if not self.nodes:return
        rect=self.scene.itemsBoundingRect()
        for input_side,key in ((True,"inputs"),(False,"outputs")):
            entries=spec.raw[key]
            if not entries:continue
            block=_Boundary(self,entries,input_side);self.scene.addItem(block)
            block.setPos(rect.left()-block.WIDTH-100 if input_side else rect.right()+100,rect.center().y()-block.rect().height()/2)
            self._boundaries.append(block)
            for port,dot in zip(entries,block.dots):
                endpoints=port["targets"] if input_side else [port["source"]]
                for ident,name in endpoints:
                    node_port=self.scene._port(ident,name,not input_side)
                    if node_port is None:raise ValueError("模块端口映射无效")
                    a,b=(dot.scenePos(),node_port.scenePos()) if input_side else (node_port.scenePos(),dot.scenePos())
                    wire=w.QGraphicsPathItem(wire_path(a,b));color=g.QColor(COLORS.get(port["artifact"],"#c7c7c7"));color.setAlpha(190)
                    wire.setPen(g.QPen(color,1.8,c.Qt.DashLine,c.Qt.RoundCap));wire.setZValue(-1);wire.setAcceptedMouseButtons(c.Qt.NoButton);self.scene.addItem(wire)
    def refresh_theme(self):
        refresh_buttons(self);self.scene.setBackgroundBrush(g.QColor(theme_for(self)["input"]))
        for node in self.scene.items_by_id.values():node.refresh_theme()
        for block in self._boundaries:block.refresh_theme()
        self.scene.invalidate();self.view.resetCachedContent();self.view.viewport().update()

    def selection(self):
        while self.form.rowCount():self.form.removeRow(0)
        if not self.frames:return
        chosen=[i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem) and i.ident in self.nodes]
        self.form.addRow(label("模块版本固定 · 实例参数预览","muted"))
        if len(chosen)!=1:
            self.form.addRow(label("选择子节点查看实际运行参数；双击组合节点继续进入。","muted"))
            self.form.addRow(label("虚线连接表示与外围模块端口的映射。","muted"));return
        row=self.nodes[chosen[0]];spec=self._reg.get(row["ref"])
        self.form.addRow(label(spec.label,"heading"));self.form.addRow(label(self._reg.dcc_label(spec.ref),"muted"))
        if isinstance(spec,Composite) and spec.graph:
            self.form.addRow(button("进入子模块",lambda:self.open_node(chosen[0])))
        mapped={b["field"] for b in self.frames[-1]["spec"].raw["bindings"] if b["step_id"]==chosen[0]}
        for param in spec.parameters:
            value=row["params"][param.key]
            if param.kind=="frames":text="使用场景时间范围" if value is None else "%s – %s"%(value[0],value[1])
            elif param.kind=="boolean":text="启用" if value else "关闭"
            elif param.kind=="strings":text="\n".join(value) or "未填写"
            elif param.kind=="options":text=json.dumps(value,ensure_ascii=False,indent=2)
            else:text=str(value) if value!="" else "未填写"
            title=label(parameter_title(spec,param)+(" · 实例参数" if param.key in mapped else ""),"fieldLabel")
            title.setToolTip(parameter_help(spec,param))
            field=w.QLabel(text);field.setTextFormat(c.Qt.PlainText);field.setWordWrap(True);field.setTextInteractionFlags(c.Qt.TextSelectableByMouse)
            field.setMinimumWidth(0);field.setSizePolicy(w.QSizePolicy.Ignored,w.QSizePolicy.Preferred)
            self.form.addRow(title);self.form.addRow(field)
        if not spec.parameters:self.form.addRow(label("无可配置参数","muted"))
        self.form.addRow(label("修改实例参数请返回外层节点；修改模块结构请编辑新版本。","muted"))
