"""Qt graphics canvas for typed graph editing. No host SDK import."""
import math,json,copy
from pathlib import Path
from zgy_ui.qt import QtCore as c, QtGui as g, QtWidgets as w
from .compact_status import CompactStatusLabel
from .bounded_scroll import BoundedScrollArea
if w.__name__.startswith("PySide6"):
    from shiboken6 import isValid as _qt_valid
else:
    from shiboken2 import isValid as _qt_valid
from zgy_ui.widgets import GlassCard,label,button
from zgy_ui.theme import apply_theme,theme_for
from zgy_ui.liquid import LiquidComboBox
from .editor import MIME
from .module_gallery import ModuleGallery,item_for
from .catalog import ModuleSpec,legacy_spec
from .graph import GraphWorkflow,GraphNode,Edge,ports,load_document,migrate_workflow,save_graph
from .model import Registry,ModuleInstance,Workflow,Composite
from .compiler import compile_workflow
from .storage import ModuleLibrary
from .graph_storage import GraphStore
from .host_context import require_host
from .process import WorkflowProcess
from .paths import PROJECT_ROOT as ROOT
from .runtime.task_profile import host_specs

COLORS={"Scene":"#78b7dd","Selection":"#b8cc89","FrameRange":"#e4be73","OutputLocation":"#be9fdf","GeometryCache":"#7ec9bd","FBX":"#dc9387","CSV":"#a7c3ec","FileSet":"#c7c7c7","Video":"#d6c5ff","Report":"#edc7a2"}

ARTIFACT_LABELS={"Scene":"场景","Selection":"选择集","FrameRange":"帧范围","OutputLocation":"输出位置","GeometryCache":"几何缓存","FBX":"FBX","CSV":"CSV","FileSet":"文件集","Video":"视频","Report":"报告"}

class PortItem(w.QGraphicsEllipseItem):
    def __init__(self,node,port,output,index,duplicate=False):
        super().__init__(-6,-6,12,12,node)
        self.node=node;self.port=port;self.output=output
        self.setBrush(g.QColor(COLORS.get(port.artifact,"#ffffff")));self.setPen(g.QPen(g.QColor("#1c2430"),1.5))
        self.setPos(220 if output else 0,42+index*25);self.setZValue(5)
        txt=w.QGraphicsSimpleTextItem(ARTIFACT_LABELS.get(port.artifact,port.artifact)+(" · "+port.name if duplicate else ""),node)
        txt.setBrush(g.QColor("#d9e1ea"))
        txt.setPos(210-txt.boundingRect().width() if output else 12,32+index*25)
        self.setToolTip(ARTIFACT_LABELS.get(port.artifact,port.artifact)+" · "+port.name+" / "+port.artifact)
        self.setAcceptedMouseButtons(c.Qt.LeftButton)
    def _scene(self):
        if not _qt_valid(self):return None
        scene=self.scene()
        return scene if scene is not None and _qt_valid(scene) else None
    def mousePressEvent(self,event):
        scene=self._scene()
        if scene is not None:
            if self.output:scene.begin_wire(self,event.scenePos())
            elif scene.pending is not None:scene.end_wire(self)
        event.accept()
    def mouseMoveEvent(self,event):
        scene=self._scene()
        if self.output and scene is not None:scene.move_wire(event.scenePos())
        event.accept()
    def mouseReleaseEvent(self,event):
        scene=self._scene()
        if self.output and scene is not None:scene.release_wire(self,event.scenePos())
        event.accept()

class NodeItem(w.QGraphicsRectItem):
    def __init__(self,scene,node,spec,dcc_label):
        ins,outs=ports(spec)
        # Visual order only: matching artifact ports align across module nodes.
        # Persisted port names and edge identities never change.
        priority=tuple(ARTIFACT_LABELS)
        def key(port):return (priority.index(port.artifact) if port.artifact in priority else len(priority),port.name)
        ins=sorted(ins,key=key);outs=sorted(outs,key=key)
        height=64+25*(len(ins)+len(outs))
        super().__init__(0,0,220,height)
        self.ident=node.id;self.canvas=scene;self.ins={};self.outs={}
        # Material is painted locally; no screenshot capture or image effects.
        self.accent=g.QColor("#75b9d9" if dcc_label.startswith("Maya") else "#d3a36f" if dcc_label.startswith("Blender") else "#a8bf9f")
        self.setPen(g.QPen(g.QColor("#617486"),1.2));self.setBrush(g.QColor("#263443"))
        self.setFlag(w.QGraphicsItem.ItemIsMovable,True);self.setFlag(w.QGraphicsItem.ItemIsSelectable,True)
        self.setFlag(w.QGraphicsItem.ItemSendsGeometryChanges,True)
        title=w.QGraphicsSimpleTextItem(spec.label,self);title.setBrush(g.QColor("#f3f5f7"));title.setPos(14,7)
        font=title.font();font.setBold(True);title.setFont(font)
        scope=dcc_label+(" · 模块" if isinstance(spec,Composite) else " · 命令")
        badge=w.QGraphicsSimpleTextItem(scope,self);badge.setBrush(self.accent);badge.setPos(14,height-19)
        for i,port in enumerate(ins):self.ins[port.name]=PortItem(self,port,False,i,sum(p.artifact==port.artifact for p in ins)>1)
        for i,port in enumerate(outs):self.outs[port.name]=PortItem(self,port,True,len(ins)+i,sum(p.artifact==port.artifact for p in outs)>1)
        self.setPos(node.x,node.y)
    def paint(self,painter,option,widget=None):
        painter.save()
        painter.setRenderHint(g.QPainter.Antialiasing,True)
        rect=self.rect().adjusted(.8,.8,-.8,-.8)
        # Canvas nodes stay flat and legible under every selected theme.
        t=theme_for(self.canvas.window)
        painter.setPen(g.QPen(self.accent if self.isSelected() else g.QColor(t["border"]),1.7 if self.isSelected() else 1.0))
        painter.setBrush(g.QColor(t["surface"]));painter.drawRoundedRect(rect,8,8)
        accent=g.QColor(self.accent);accent.setAlpha(175 if self.isSelected() else 110)
        painter.setPen(g.QPen(accent,2,c.Qt.SolidLine,c.Qt.RoundCap))
        painter.drawLine(c.QPointF(12,3.5),c.QPointF(62,3.5))
        painter.setPen(g.QPen(g.QColor(255,255,255,18),1))
        painter.drawLine(c.QPointF(12,31),c.QPointF(208,31))
        painter.restore()

    def itemChange(self,change,value):
        if change==w.QGraphicsItem.ItemPositionHasChanged and _qt_valid(self) and self.scene() and _qt_valid(self.canvas):
            self.canvas.moved(self.ident,value)
        return super().itemChange(change,value)

def wire_path(a,b):
    path=g.QPainterPath(a);dx=max(45,abs(b.x()-a.x())*.45)
    path.cubicTo(a+c.QPointF(dx,0),b-c.QPointF(dx,0),b);return path

class GraphScene(w.QGraphicsScene):
    """Stable graph model and non-item temporary wire preview.

    QGraphicsScene owns/deletes its C++ items. Keep transient drag state as
    stable node/port identities and a value-type QPainterPath, never a borrowed
    QGraphicsPathItem which can be invalidated by a native event or rebuild.
    """
    def __init__(self,window):
        super().__init__(window);self.window=window;self.items_by_id={};self.wires=[]
        self.pending=None;self._preview_path=None;self._rebuilding=False
        self.setSceneRect(-5000,-5000,10000,10000)
        self.setBackgroundBrush(g.QColor("#19232e"))
    def drawBackground(self,painter,rect):
        super().drawBackground(painter,rect)
        point=g.QColor(theme_for(self.window)["border"]);point.setAlpha(95)
        painter.setPen(g.QPen(point,0))
        step=32
        while rect.width()*rect.height()/(step*step)>12000:step*=2
        points=[];x=math.floor(rect.left()/step)*step
        while x<rect.right():
            y=math.floor(rect.top()/step)*step
            while y<rect.bottom():points.append(c.QPointF(x,y));y+=step
            x+=step
        if points:painter.drawPoints(g.QPolygonF(points))
    def drawForeground(self,painter,rect):
        super().drawForeground(painter,rect)
        path=self._preview_path
        if path is None:return
        painter.save()
        painter.setRenderHint(g.QPainter.Antialiasing,True)
        painter.setPen(g.QPen(g.QColor("#b6dcf7"),2,c.Qt.DashLine, c.Qt.RoundCap))
        painter.setBrush(c.Qt.NoBrush);painter.drawPath(path);painter.restore()
    def _set_preview(self,path):
        old=self._preview_path;self._preview_path=path
        area=c.QRectF()
        for value in (old,path):
            if value is not None:
                box=value.controlPointRect().adjusted(-4,-4,4,4)
                area=box if area.isEmpty() else area.united(box)
        if not area.isEmpty():self.update(area)
    def clear(self):
        # Invalidate bookkeeping before Qt destroys the owned items. No
        # selection/move callback can subsequently access an old wrapper.
        self.cancel_wire();self.items_by_id={};self.wires=[]
        super().clear()
    def rebuild(self):
        self._rebuilding=True
        old_block=self.blockSignals(True)
        try:
            self.clear()
            reg=self.window.registry()
            for raw in self.window.nodes.values():
                node=GraphNode(ModuleInstance.parse({k:raw[k] for k in ("id","ref","params")}),raw["x"],raw["y"])
                item=NodeItem(self,node,reg.get(node.instance.ref),reg.dcc_label(node.instance.ref));self.addItem(item);self.items_by_id[node.id]=item
            self.update_wires()
        finally:
            self._rebuilding=False;self.blockSignals(old_block)
        if not old_block:self.selectionChanged.emit()
    def _live_item(self,item):
        return item is not None and _qt_valid(item) and item.scene() is self
    def _port(self,ident,name,output):
        node=self.items_by_id.get(ident)
        if not self._live_item(node):return None
        candidate=(node.outs if output else node.ins).get(name)
        return candidate if self._live_item(candidate) else None
    def _port_key(self,port):
        if not self._live_item(port):return None
        ident=port.node.ident;name=port.port.name
        if self._port(ident,name,port.output) is not port:return None
        return ident,name
    def update_wires(self):
        old=self.wires;self.wires=[]
        for item in old:
            if self._live_item(item):self.removeItem(item)
        for raw in self.window.edges:
            src=self._port(raw["source"],raw["output"],True)
            dst=self._port(raw["target"],raw["input"],False)
            if src is None or dst is None:continue
            item=w.QGraphicsPathItem(wire_path(src.scenePos(),dst.scenePos()))
            item.setPen(g.QPen(g.QColor(COLORS.get(src.port.artifact,"#acacac")),2.2))
            item.setZValue(-1);item.setFlag(w.QGraphicsItem.ItemIsSelectable,True)
            item.setData(0,raw);self.addItem(item);self.wires.append(item)
    def moved(self,ident,pos):
        if self._rebuilding:return
        if ident in self.window.nodes:
            self.window.nodes[ident]["x"]=pos.x();self.window.nodes[ident]["y"]=pos.y()
            for item in self.wires:
                if not self._live_item(item):continue
                edge=item.data(0)
                if ident not in (edge["source"],edge["target"]):continue
                src=self._port(edge["source"],edge["output"],True)
                dst=self._port(edge["target"],edge["input"],False)
                if src is not None and dst is not None:item.setPath(wire_path(src.scenePos(),dst.scenePos()))
            self.window.queue_save()
    def begin_wire(self,port,pos):
        self.cancel_wire()
        key=self._port_key(port)
        if key is None or not port.output:return
        self.pending=key;self.move_wire(pos)
    def move_wire(self,pos):
        if self.pending is None:return
        src=self._port(*self.pending,True)
        if src is None:self.cancel_wire();return
        self._set_preview(wire_path(src.scenePos(),pos))
    def cancel_wire(self):
        self.pending=None;self._set_preview(None)
    def release_wire(self,port,pos):
        # A late release belonging to a deleted/previous source must not
        # create a wire or touch a new drag started in the meantime.
        key=self._port_key(port)
        if key is None or key!=self.pending:return
        candidates=[i for i in self.items(pos) if isinstance(i,PortItem) and self._live_item(i) and not i.output]
        if candidates:self.end_wire(candidates[0])
        else:self.move_wire(pos)  # preserve click-to-connect
    def end_wire(self,port):
        if self.pending is None:return
        src=self._port(*self.pending,True);target=self._port_key(port)
        if src is None or target is None or port.output:self.cancel_wire();return
        source,output=self.pending
        raw=dict(source=source,output=output,target=target[0],input=target[1])
        self.cancel_wire();self.window.connect_edge(raw)

class GraphView(w.QGraphicsView):
    def sizeHint(self):return c.QSize(480,320)
    def minimumSizeHint(self):return c.QSize(80,72)
    def __init__(self,scene):
        super().__init__(scene);self.setAcceptDrops(True);self.setRenderHint(g.QPainter.Antialiasing);self.setFrameShape(w.QFrame.NoFrame)
        self.setDragMode(w.QGraphicsView.RubberBandDrag);self.setTransformationAnchor(w.QGraphicsView.AnchorUnderMouse)
        self.centerOn(350,200)
    def keyPressEvent(self,event):
        if event.key()==c.Qt.Key_Escape:
            self.scene().cancel_wire();event.accept();return
        super().keyPressEvent(event)
    def hideEvent(self,event):
        scene=self.scene()
        if scene is not None and _qt_valid(scene):scene.cancel_wire()
        super().hideEvent(event)
    def mousePressEvent(self,event):
        scene=self.scene()
        if scene is not None and scene.pending is not None:
            pos=event.position().toPoint() if hasattr(event,"position") else event.pos()
            if self.itemAt(pos) is None:scene.cancel_wire()
        super().mousePressEvent(event)
    def dragEnterEvent(self,event):
        if event.mimeData().hasFormat(MIME):event.acceptProposedAction()
        else:super().dragEnterEvent(event)
    def dragMoveEvent(self,event):
        if event.mimeData().hasFormat(MIME):event.acceptProposedAction()
        else:super().dragMoveEvent(event)
    def dropEvent(self,event):
        if event.mimeData().hasFormat(MIME):
            try:ref=bytes(event.mimeData().data(MIME)).decode()
            except UnicodeError:event.ignore();return
            pos=event.position().toPoint() if hasattr(event,"position") else event.pos()
            self.scene().window.add_module(ref,self.mapToScene(pos));event.acceptProposedAction()
        else:super().dropEvent(event)
    def wheelEvent(self,event):
        if event.modifiers()&c.Qt.ControlModifier:
            factor=1.12 if event.angleDelta().y()>0 else 1/1.12
            if .25<=self.transform().m11()*factor<=3:self.scale(factor,factor)
            event.accept()
        else:super().wheelEvent(event)

class GraphWindow(w.QWidget):
    workflowSaved=c.Signal(str)
    moduleSaved=c.Signal(str)
    def __init__(self,config_directory=None,parent=None,host_filter=None,embedded=False,workspace_mode="workflow"):
        super().__init__(parent)
        self.embedded_view=bool(embedded)
        if workspace_mode not in ("workflow","module"):raise ValueError("Invalid workspace mode")
        self.workspace_mode=workspace_mode
        self.config=Path(config_directory) if config_directory else ROOT/"config"/"workflow_studio"
        self.host_filter=host_filter;self.library=ModuleLibrary(self.config)
        self.modules=self.library.load();self.embedded=[];self.nodes={};self.edges=[];self.current=None;self.pending=False
        self._catalog_worker=None;self.path=None;self._loading=True;self.restored=False;self.last_document=None
        self.store=GraphStore(self.config/("module_drafts" if workspace_mode=="module" else "graph")/(host_filter or "standalone"))
        from .workflow_library import WorkflowLibrary
        self.saved_workflows=WorkflowLibrary(self.config,host_filter)
        self.setWindowTitle("Zgy Workflow Studio · "+("模块封装" if workspace_mode=="module" else "工作流编排"))
        if not embedded:self.resize(1180,760)
        outer=w.QVBoxLayout(self);outer.setSizeConstraint(w.QLayout.SetNoConstraint);outer.setContentsMargins(0 if embedded else 9,0 if embedded else 8,0 if embedded else 9,0 if embedded else 8);outer.setSpacing(5)
        top=w.QHBoxLayout();outer.addLayout(top);top.setSpacing(5)
        if not embedded:top.addWidget(label("节点画布","heading"))
        self.name=w.QLineEdit("新建模块" if workspace_mode=="module" else "新建工作流");top.addWidget(self.name,1)
        self.name.setPlaceholderText("模块名称" if workspace_mode=="module" else "工作流名称")
        self.save_button=button("封装为模块" if workspace_mode=="module" else "保存工作流",self.compose_dialog if workspace_mode=="module" else self.save_to_library,"primary")
        top.addWidget(self.save_button)
        top.addWidget(button("导入",self.open_dialog))
        more=w.QToolButton();more.setText("更多");more.setPopupMode(w.QToolButton.InstantPopup)
        menu=w.QMenu(more)
        for title,callback in (("新建空白",self.new_draft),("导出 JSON",self.save_dialog),("刷新模块",self.refresh_library),("UI Kit 更新",self.open_kit_manager)):
            menu.addAction(title,callback)
        if not embedded:menu.addAction("批量队列",self.open_batch)
        more.setMenu(menu);top.addWidget(more)
        self.split=w.QSplitter();outer.addWidget(self.split,1)
        left=GlassCard("命令与模块库");self.split.addWidget(left)
        self.scope=LiquidComboBox()
        for title,value in (("全部 DCC","all"),("Maya","maya"),("Blender","blender"),("通用","common")):self.scope.addItem(title,value)
        if host_filter:self.scope.setCurrentIndex(self.scope.findData(host_filter));self.scope.setEnabled(False)
        left.content.addWidget(self.scope)
        self.search=w.QLineEdit();self.search.setPlaceholderText("搜索模块名称");left.content.addWidget(self.search)
        self.shelf=ModuleGallery();left.content.addWidget(self.shelf,1)
        if embedded:self.shelf.set_grouping("kind",module_first=workspace_mode=="workflow")
        manager=w.QToolButton();manager.setText("模块管理");manager.setPopupMode(w.QToolButton.InstantPopup)
        manager.setSizePolicy(w.QSizePolicy.Expanding,w.QSizePolicy.Fixed)
        registry_menu=w.QMenu(manager)
        for title,callback in (("浏览官方目录",self.open_graph_catalog),("链接安装",self.import_share_dialog),("复制分享链接",self.copy_share_dialog),("发布准备",self.prepare_publish_dialog)):
            registry_menu.addAction(title,callback)
        if workspace_mode=="module":registry_menu.addAction("打开组合模块内部",self.edit_installed_module)
        manager.setMenu(registry_menu);left.content.addWidget(manager)
        self.scope.currentIndexChanged.connect(lambda *_:self.refresh_shelf());self.search.textChanged.connect(lambda *_:self.refresh_shelf())
        self.shelf.itemDoubleClicked.connect(lambda item:self.add_module(item.data(c.Qt.UserRole),self.view.mapToScene(self.view.viewport().rect().center())))
        mid=GlassCard("模块内部画布" if workspace_mode=="module" else "工作流画布");self.split.addWidget(mid)
        self.scene=GraphScene(self);self.view=GraphView(self.scene)
        row=w.QHBoxLayout();mid.content.addLayout(row);row.setSpacing(4)
        if workspace_mode=="workflow":row.addWidget(button("封装选中",self.compose_dialog))
        row.addWidget(button("自动排列",self.auto_layout));row.addWidget(button("适应视图",self.fit))
        row.addStretch(1)
        tools=w.QToolButton();tools.setText("编辑");tools.setPopupMode(w.QToolButton.InstantPopup)
        tools_menu=w.QMenu(tools)
        for text,callback in (("删除所选",self.delete_selected),("取消连线",self.scene.cancel_wire),("更新模块版本",self.upgrade_dialog)):
            tools_menu.addAction(text,callback)
        tools.setMenu(tools_menu);row.addWidget(tools)
        mid.content.addWidget(self.view,1)
        right=GlassCard("属性检查器");self.split.addWidget(right)
        self.form_scroll=BoundedScrollArea(preferred=(240,220),minimum=(48,48));self.form_body=w.QWidget();self.form=w.QFormLayout(self.form_body);self.form.setFormAlignment(c.Qt.AlignTop|c.Qt.AlignLeft);self.form.setVerticalSpacing(6);self.form.setContentsMargins(3,3,3,3);self.form.setRowWrapPolicy(w.QFormLayout.WrapLongRows);self.form_scroll.setWidget(self.form_body);right.content.addWidget(self.form_scroll,2)
        self.advanced_toggle=button("高级 JSON",lambda:None);self.advanced_toggle.setCheckable(True);right.content.addWidget(self.advanced_toggle)
        self.props=w.QPlainTextEdit();self.props.setPlaceholderText("选择节点；参数 JSON 可编辑");self.props.setMaximumHeight(140);right.content.addWidget(self.props);self.props.hide()
        self.advanced_toggle.toggled.connect(self.props.setVisible)
        self.props.textChanged.connect(self._dirty)
        property_actions=w.QHBoxLayout();right.content.addLayout(property_actions)
        self.apply_button=button("应用",self.apply,"primary");property_actions.addWidget(self.apply_button)
        self.discard_button=button("放弃",self.discard_pending);property_actions.addWidget(self.discard_button)
        self.split.setSizes([215,780,265]);self.scene.selectionChanged.connect(self.selection)
        bottom=GlassCard("模块状态" if workspace_mode=="module" else "调试与执行");outer.addWidget(bottom)
        row=w.QHBoxLayout();bottom.content.addLayout(row)
        self.executables={}
        for host in host_specs():
            if host_filter and host!=host_filter:continue
            host_label=label(host,"muted");row.addWidget(host_label);field=w.QLineEdit();field.setPlaceholderText(host+" executable");row.addWidget(field,1);self.executables[host]=field
            if workspace_mode=="module":host_label.hide();field.hide()
        self.preview_button=button("预检",self.preview);self.run_button=button("执行流程",self.run,"primary");self.cancel_button=button("取消",self.cancel)
        for b in (self.preview_button,self.run_button,self.cancel_button):
            row.addWidget(b)
            if workspace_mode=="module":b.hide()
        self.cancel_button.setEnabled(False)
        self.status=CompactStatusLabel("连接命令后点击封装为模块" if workspace_mode=="module" else "就绪");row.addWidget(self.status,1)
        self.log_toggle=button("日志",lambda:None);self.log_toggle.setCheckable(True);row.addWidget(self.log_toggle)
        self.log=w.QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumHeight(90);self.log.setMaximumBlockCount(800);bottom.content.addWidget(self.log);self.log.hide()
        self.log_toggle.toggled.connect(self.log.setVisible)
        for card in (left,mid,right,bottom):card.content.setContentsMargins(10,8,10,8);card.content.setSpacing(5);card.radius=10
        self.process=WorkflowProcess(self,self.config/"graph_runs")
        self.process.statusChanged.connect(lambda st,msg:self.status.setText(st+" · "+msg));self.process.busyChanged.connect(self.busy)
        self.process.logReceived.connect(lambda msg:self._log(msg));self.process.nodeChanged.connect(lambda a,b,d:self._log(a+" · "+b+" · "+d+"\n"))
        if not embedded:apply_theme(self,"liquid-dark")
        self.refresh_theme();self.refresh_shelf();self.rebuild_form()
        self.save_timer=c.QTimer(self);self.save_timer.setSingleShot(True);self.save_timer.setInterval(600);self.save_timer.timeout.connect(self.save_workspace)
        self.name.textChanged.connect(self.queue_save)
        for field in self.executables.values():field.textChanged.connect(self.queue_save)
        try:
            state=self.store.load()
            if state is not None:
                self.load_value(GraphWorkflow.parse(state["graph"]));self.restored=True;self.last_document=None
                for key,value in state["executables"].items():
                    if key in self.executables:self.executables[key].setText(value)
                draft=state["pending"]
                if draft:
                    self.scene.items_by_id[draft["id"]].setSelected(True);self.current=draft["id"]
                    self.props.setPlainText(draft["text"]);self.pending=True;self.advanced_toggle.setChecked(True)
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
        finally:self._loading=False

    def refresh_theme(self):
        t=theme_for(self);self.scene.setBackgroundBrush(g.QColor(t["input"]))
        self.scene.invalidate();self.view.viewport().update()

    def queue_save(self,*_):
        if not self._loading:self.save_timer.start()

    def save_workspace(self):
        if self._loading:return True
        try:
            self.store.save(dict(schema=1,graph=self.document(allow_pending=True).document(),executables={k:f.text() for k,f in self.executables.items()},
                                 pending=dict(id=self.current,text=self.props.toPlainText()) if self.pending else None))
            return True
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc);return False


    def _log(self,msg):
        self.log.moveCursor(g.QTextCursor.End);self.log.insertPlainText(msg)
    def error(self,exc):self.status.setText(str(exc))
    def registry(self):
        merged={}
        for raw in self.modules+self.embedded:
            ref=raw["module_id"]+"@"+raw["version"]
            if ref in merged and raw["sha256"]!=merged[ref]["sha256"]:raise ValueError("Module version conflict")
            merged[ref]=raw
        return Registry(list(merged.values()))
    def refresh_library(self):
        if self.process.busy:return
        try:self.modules=self.library.load();self.refresh_shelf()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def open_batch(self):
        try:
            from .batch.qt_window import open_queue
            return open_queue(self)
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def open_kit_manager(self):
        from .batch.qt_window import busy
        active=getattr(self.window(),"_active_run",None)
        if self.process.busy or (callable(active) and active() is not None) or busy(self.config,self.host_filter):
            self.error("请先等待流程或批量队列结束，再更新 UI Kit");return
        try:
            from .kit_manager import KitManager
            dialog=KitManager(self.config,self)
            (getattr(dialog,"exec",None) or dialog.exec_)()
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))

    def refresh_shelf(self):
        self.shelf.clear();reg=self.registry()
        for ref,spec in reg.entries.items():
            if not reg.visible(ref):continue
            tags=reg.dcc_tags(ref)
            if self.host_filter and not (tags<={self.host_filter,"common"}):continue
            scope=self.scope.currentData()
            if scope!="all" and scope not in tags and not (self.host_filter and tags=={"common"}):continue
            query=self.search.text().strip().casefold()
            if query and query not in (reg.dcc_label(ref)+" "+spec.label+" "+ref).casefold():continue
            item=item_for(reg,ref)
            self.shelf.addItem(item)
    def document(self,allow_pending=False):
        if self.pending and not allow_pending:raise ValueError("Apply pending node parameters first")
        instances=[ModuleInstance.parse({k:n[k] for k in ("id","ref","params")}) for n in self.nodes.values()]
        return GraphWorkflow.parse(dict(schema=2,name=self.name.text(),nodes=list(self.nodes.values()),edges=self.edges,composites=self.registry().manifests_for(instances)))
    def add_module(self,ref,pos):
        if self.process.busy or self.pending:return
        try:
            reg=self.registry()
            if not reg.enabled(ref):raise ValueError("Module unavailable")
            if self.host_filter and not reg.dcc_tags(ref)<={self.host_filter,"common"}:raise ValueError("Module belongs to another DCC")
            instance=reg.instance(ref)
            self.nodes[instance.id]=GraphNode(instance,pos.x(),pos.y()).document()
            self.scene.rebuild();self.scene.items_by_id[instance.id].setSelected(True);self.queue_save()
        except (ValueError,RuntimeError) as exc:self.error(exc)
    def connect_edge(self,edge):
        if self.process.busy or self.pending:return
        old=self.edges;self.edges=old+[edge]
        try:self.document()
        except (ValueError,RuntimeError) as exc:self.edges=old;self.error(exc)
        self.scene.update_wires();self.queue_save()
    def delete_selected(self):
        if self.process.busy or self.pending:return
        ids={i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem)}
        selected=[i.data(0) for i in self.scene.selectedItems() if i in self.scene.wires]
        self.edges=[e for e in self.edges if e not in selected and e["source"] not in ids and e["target"] not in ids]
        for ident in ids:self.nodes.pop(ident)
        self.scene.rebuild();self.queue_save()
    def _catalog_action(self,action,done):
        if self.process.busy or self._catalog_worker is not None:return
        from .module_center import CatalogWorker
        worker=CatalogWorker(action,self);self._catalog_worker=worker;self._catalog_done=done
        worker.result.connect(self._catalog_result,c.Qt.QueuedConnection);worker.finished.connect(self._catalog_finished)
        self.status.setText("Checking reviewed catalog…");worker.start()
    @c.Slot(object,str)
    def _catalog_result(self,value,error):
        if error:self.error(error)
        else:
            try:self._catalog_done(value)
            except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    @c.Slot()
    def _catalog_finished(self):
        worker=self._catalog_worker;self._catalog_worker=None
        if worker is not None:worker.deleteLater()
    def import_share_dialog(self):
        if self.process.busy or self._catalog_worker is not None:return
        from .registry import CatalogClient,install_share_link,parse_share_link
        link,ok=w.QInputDialog.getText(self,"安装已审核模块","官方 GitHub 分享链接")
        if not ok:return
        try:ref,_=parse_share_link(link)
        except ValueError as exc:self.error(exc);return
        directory=self.config
        def action():return install_share_link(CatalogClient(),link,ModuleLibrary(directory),self.host_filter)
        def done(_):
            self.modules=self.library.load();self.reveal_module(ref);self.status.setText("Installed exact catalog version; existing nodes unchanged")
        self._catalog_action(action,done)
    def reveal_module(self,ref):
        self.search.clear()
        if not self.host_filter:self.scope.setCurrentIndex(self.scope.findData("all"))
        self.refresh_shelf()
        spec=self.registry().get(ref)
        if self.embedded_view:self.shelf.set_kind("module" if isinstance(spec,Composite) else "atomic")
        self.shelf.set_category("all" if self.embedded_view else getattr(spec,"category","组合"))
        for row in range(self.shelf.count()):
            if self.shelf.item(row).data(c.Qt.UserRole)==ref:self.shelf.setCurrentRow(row);break
    def open_graph_catalog(self):
        if self.process.busy or self._catalog_worker is not None:return
        try:
            from .graph_catalog import GraphCatalog
            dialog=GraphCatalog(self.config,self.host_filter,parent=self)
            (getattr(dialog,"exec",None) or dialog.exec_)()
            self.modules=self.library.load()
            if dialog.last_installed:self.reveal_module(dialog.last_installed)
            else:self.refresh_shelf()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def prepare_publish_dialog(self):
        if self.process.busy or self._catalog_worker is not None:return
        item=self.shelf.currentItem()
        if item is None:self.error("请先选择需要发布的图式组合模块");return
        ref=item.data(c.Qt.UserRole);reg=self.registry();spec=reg.get(ref)
        if not isinstance(spec,Composite) or not spec.graph:self.error("只能准备图式组合模块，内置执行器不能发布");return
        dialog=w.QDialog(self);dialog.setWindowTitle("准备 GitHub 模块审核")
        form=w.QFormLayout(dialog)
        intro=w.QLabel("无需服务器。只生成净化后的公开模板与索引候选，不上传、不提交 PR。审核通过后才能分享安装链接。");intro.setWordWrap(True);form.addRow(intro)
        name=w.QLineEdit(spec.label);author=w.QLineEdit();identifier=w.QLineEdit()
        identifier.setPlaceholderText("namespace.module@1.0.0")
        desc=w.QLineEdit();form.addRow("公开名称",name);form.addRow("作者",author);form.addRow("公开模块 ID 与版本",identifier);form.addRow("简介",desc)
        from .model import GRAPH_LICENSES
        license_box=LiquidComboBox();license_box.addItem("请选择模板许可证",None)
        for license_id in GRAPH_LICENSES:license_box.addItem(license_id,license_id)
        form.addRow("公开模板许可",license_box)
        buttons=w.QDialogButtonBox(w.QDialogButtonBox.Ok|w.QDialogButtonBox.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
        if (getattr(dialog,"exec",None) or dialog.exec_)()!=w.QDialog.Accepted:return
        try:
            from .graph_catalog import write_submission
            from .registry import prepare_graph_submission
            manifest,entry=prepare_graph_submission(reg,ref,identifier.text().strip(),author.text().strip(),name.text().strip(),desc.text().strip(),license_box.currentData())
            destination=w.QFileDialog.getExistingDirectory(self,"选择审核草稿保存目录")
            if not destination:return
            from pathlib import Path
            root=Path(destination)/("module-review-"+entry.ref.replace("@","-"))
            write_submission(root,manifest,entry)
            w.QMessageBox.information(self,"审核草稿已保存","已净化模板参数并保存到："+str(root)+"\n通过 GitHub 仓库 PR 审核加入官方目录后，可复制可安装分享链接。")
            self.status.setText("审核草稿已保存；尚未公开。")
        except (ValueError,OSError,RuntimeError,TypeError) as exc:self.error(exc)
    def copy_share_dialog(self):
        if self.process.busy or self._catalog_worker is not None:return
        from .registry import CatalogClient,share_link
        item=self.shelf.currentItem()
        if item is None:self.error("Select an installed reviewed module");return
        ref=item.data(c.Qt.UserRole);spec=self.registry().get(ref)
        if not isinstance(spec,Composite) or spec.raw["visibility"]!="public" or ref.startswith("local."):
            self.error("Local modules must go through GitHub PR review before sharing");return
        sha=spec.sha256
        def action():
            client=CatalogClient();client.refresh()
            entry=client.entries.get(ref)
            if entry is None or entry.sha256!=sha:raise ValueError("Version not in reviewed catalog")
            return share_link(entry)
        def done(link):
            w.QApplication.clipboard().setText(link);self.status.setText("Copied exact version + digest share link")
        self._catalog_action(action,done)
    def compose_selected(self,name,module_id=None,version="1.0.0"):
        from .graph_composite import compose_graph
        if self.pending or self.process.busy:raise ValueError("Apply parameters or finish run first")
        selected={i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem)}
        if self.workspace_mode=="module" and not selected:selected=set(self.nodes)
        manifest,graph=compose_graph(self.document(),selected,name,module_id,version)
        if self.host_filter:require_host(graph,self.host_filter)
        # Verify immutable library merge before changing the live canvas.
        merged={}
        for raw in self.modules+list(graph.composites):
            ref=raw["module_id"]+"@"+raw["version"]
            if ref in merged and merged[ref]["sha256"]!=raw["sha256"]:raise ValueError("Immutable version exists")
            merged[ref]=raw
        library=list(merged.values());self.library.save(library);self.modules=library
        if self.workspace_mode!="module":self.load_value(graph);self.last_document=None
        else:self._editing_module_id=manifest["module_id"]
        ref=manifest["module_id"]+"@"+manifest["version"]
        self.reveal_module(ref);self.queue_save();self.moduleSaved.emit(ref)
        self.status.setText("模块已保存，数据留在本地；可在工作流画布拖入使用。")
        return manifest
    def edit_installed_module(self):
        try:
            item=self.shelf.currentItem()
            if item is None:raise ValueError("请先选择一个已封装模块")
            ref=item.data(c.Qt.UserRole);reg=self.registry();spec=reg.get(ref)
            if not isinstance(spec,Composite) or not spec.graph:raise ValueError("请选择图式组合模块")
            if not self._may_replace_draft():return
            nodes=[dict(step.document(),x=0,y=0) for step in spec.steps]
            draft=GraphWorkflow.parse(dict(schema=2,name=spec.label,nodes=nodes,edges=spec.raw["edges"],composites=reg.manifests_for(spec.steps)))
            if self.host_filter:require_host(draft,self.host_filter)
            self.load_value(draft);self.auto_layout();self._editing_module_id=spec.raw["module_id"]
            self.status.setText("模块内部已打开；重新封装时可保存为新版本。")
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)

    def compose_dialog(self):
        if self.pending or self.process.busy:return
        try:
            name,ok=w.QInputDialog.getText(self,"封装图式模块","模块名称",w.QLineEdit.Normal,self.name.text() if self.workspace_mode=="module" else "")
            if not ok:return
            existing={raw["module_id"]:raw for raw in self.modules if raw["schema"]==2}
            choices=["创建独立模块"]+[raw["name"]+" · "+ident for ident,raw in existing.items()]
            previous=getattr(self,"_editing_module_id",None)
            preferred=next((i for i,x in enumerate(choices) if previous and x.endswith(previous)),0)
            choice,ok=w.QInputDialog.getItem(self,"模块版本","选择新模块或现有模块的新版本",choices,preferred,False)
            if not ok:return
            module_id=None;version="1.0.0"
            if choice!=choices[0]:
                module_id=next(k for k in existing if choice.endswith(k))
                version,ok=w.QInputDialog.getText(self,"新版本","版本号 (例如 1.1.0)")
                if not ok:return
            self.compose_selected(name,module_id,version)
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def upgrade_dialog(self):
        if self.pending or self.process.busy:return
        try:
            from .graph_composite import upgrade_graph_instance
            selected=[i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem)]
            if len(selected)!=1:raise ValueError("选择一个图式组合节点")
            node=self.nodes[selected[0]]
            spec=self.registry().get(node["ref"])
            if not getattr(spec,"graph",False):raise ValueError("选择图式组合节点")
            versions=[r["module_id"]+"@"+r["version"] for r in self.modules if r["schema"]==2 and r["module_id"]==spec.raw["module_id"] and r["version"]!=spec.raw["version"]]
            if not versions:raise ValueError("没有其他已安装版本")
            value,ok=w.QInputDialog.getItem(self,"显式更新版本","只更新选中节点",versions,0,False)
            if ok:self.load_value(upgrade_graph_instance(self.document(),node["id"],value,self.modules));self.last_document=None;self.queue_save()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def selection(self):
        selected=[i.ident for i in self.scene.selectedItems() if isinstance(i,NodeItem) and i.ident in self.nodes]
        if self.pending:
            self.error("Apply node parameters before changing selection")
            return
        self.current=selected[0] if len(selected)==1 else None
        self.props.blockSignals(True);self.props.setPlainText(json.dumps(self.nodes[self.current]["params"],ensure_ascii=False,indent=2) if self.current else "");self.props.blockSignals(False)
        self.pending=False;self.rebuild_form()
    def rebuild_form(self):
        while self.form.rowCount():self.form.removeRow(0)
        self.apply_button.setEnabled(bool(self.current));self.discard_button.setEnabled(bool(self.current))
        if not self.current:
            self.form.addRow(label("选择画布中的节点以编辑参数","muted"));return
        raw=self.nodes[self.current];spec=self.registry().get(raw["ref"])
        self.form.addRow(label(spec.label,"muted"))
        if isinstance(spec,ModuleSpec) and spec.executor=="context.reference" and self.host_filter=="maya":
            self.form.addRow(button("从 Maya 当前选择拾取源引用",self.pick_reference))
        if isinstance(spec,ModuleSpec) and spec.module_id=="builtin.maya.context.selection" and self.host_filter=="maya":
            row=w.QWidget();layout=w.QHBoxLayout(row);layout.setContentsMargins(0,0,0,0)
            layout.addWidget(button("拾取模型",lambda:self.pick_models(False)))
            layout.addWidget(button("追加模型",lambda:self.pick_models(True)));self.form.addRow(row)
        for parameter in spec.parameters:
            key=parameter.key;value=raw["params"][key];kind=parameter.kind
            if kind=="host":
                field=LiquidComboBox()
                available=spec.hosts if isinstance(spec,ModuleSpec) else tuple(host_specs())
                for host in available:field.addItem(host,host)
                field.setCurrentIndex(field.findData(value));field.currentIndexChanged.connect(lambda _,f=field,k=key:self.edit_field(k,f.currentData()))
            elif kind=="boolean":
                field=w.QCheckBox();field.setChecked(value);field.toggled.connect(lambda v,k=key:self.edit_field(k,v))
            elif kind=="strings":
                field=w.QPlainTextEdit("\n".join(value));field.setMaximumHeight(75)
                field.textChanged.connect(lambda f=field,k=key:self.edit_field(k,[line.strip() for line in f.toPlainText().splitlines() if line.strip()]))
            elif kind=="frames":
                field=w.QWidget();row=w.QVBoxLayout(field);row.setContentsMargins(0,0,0,0)
                enabled=w.QCheckBox("Specify frames");enabled.setChecked(value is not None);row.addWidget(enabled)
                pair=w.QHBoxLayout();row.addLayout(pair);start=w.QSpinBox();end=w.QSpinBox()
                for spin,v in zip((start,end),value or [1,1]):spin.setRange(-1000000,1000000);spin.setValue(v);spin.setEnabled(enabled.isChecked());pair.addWidget(spin)
                def update(*_,k=key,on=enabled,a=start,b=end):
                    a.setEnabled(on.isChecked());b.setEnabled(on.isChecked());self.edit_field(k,[a.value(),b.value()] if on.isChecked() else None)
                enabled.toggled.connect(update);start.valueChanged.connect(update);end.valueChanged.connect(update)
            elif kind in ("integer","number"):
                field=w.QDoubleSpinBox() if kind=="number" else w.QSpinBox()
                if isinstance(spec,ModuleSpec) and spec.executor=="capture.cli" and key in ("width","height","fps"):
                    from workflow_studio.runtime.capture import OPTIONS
                    option=next(o for o in OPTIONS if o.key=="capture_"+key)
                    field.setRange(int(option.minimum),int(option.maximum))
                    if key=="fps":field.setSpecialValueText("跟随场景")
                    else:field.setSuffix(" px")
                else:field.setRange(-1000000,1000000)
                field.setValue(value)
                field.valueChanged.connect(lambda v,k=key:self.edit_field(k,v))
            elif kind=="options":
                self.form.addRow(parameter.label,label("Edit in advanced JSON","muted"));continue
            else:
                edit=w.QLineEdit(value);edit.setCursorPosition(0);edit.textChanged.connect(lambda v,k=key:self.edit_field(k,v))
                if key=="ffmpeg":edit.setPlaceholderText("留空使用 PATH")
                if kind in ("source","directory") or key=="ffmpeg":
                    field=w.QWidget();row=w.QHBoxLayout(field);row.setContentsMargins(0,0,0,0);row.addWidget(edit,1)
                    def choose(f=edit,k=kind,key_name=key):
                        path=w.QFileDialog.getExistingDirectory(self,"Choose directory",f.text()) if k=="directory" else w.QFileDialog.getOpenFileName(self,"Choose FFmpeg" if key_name=="ffmpeg" else "Choose scene",f.text(),"FFmpeg (ffmpeg.exe ffmpeg)" if key_name=="ffmpeg" else ("Maya scene (*.ma *.mb)" if isinstance(spec,ModuleSpec) and spec.executor=="context.reference" else "Scene (*.ma *.mb *.blend)"))[0]
                        if path:f.setText(path)
                    row.addWidget(button("…",choose))
                else:field=edit
            self.form.addRow(parameter.label,field)
    def pick_reference(self):
        try:
            from .reference_pick import pick_current
            values=pick_current()
            from workflow_studio.runtime.model import _pairs
            params=json.loads(self.props.toPlainText(),object_pairs_hook=_pairs,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("Invalid JSON constant")))
            if not isinstance(params,dict):raise ValueError("Invalid parameter JSON")
            params.update(values)
            self.props.setPlainText(json.dumps(params,ensure_ascii=False,indent=2))
            self.apply()
        except (ValueError,RuntimeError,ImportError,TypeError) as exc:self.error(exc)
    def pick_models(self,append):
        try:
            from .reference_pick import pick_models
            from workflow_studio.runtime.model import _pairs
            params=json.loads(self.props.toPlainText(),object_pairs_hook=_pairs,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("Invalid JSON constant")))
            if not isinstance(params,dict) or not isinstance(params.get("targets"),list):raise ValueError("Invalid model list")
            picked=pick_models()
            params["targets"]=list(dict.fromkeys((params["targets"] if append else [])+picked))
            self.props.setPlainText(json.dumps(params,ensure_ascii=False,indent=2));self.apply()
        except (ValueError,RuntimeError,ImportError,TypeError) as exc:self.error(exc)
    def edit_field(self,key,value):
        try:
            from workflow_studio.runtime.model import _pairs
            params=json.loads(self.props.toPlainText(),object_pairs_hook=_pairs,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("Invalid JSON constant")))
            if not isinstance(params,dict):raise ValueError("JSON must be an object")
            params[key]=value
            self.props.setPlainText(json.dumps(params,ensure_ascii=False,indent=2))
        except (ValueError,TypeError) as exc:self.error("Fix advanced JSON before editing form: "+str(exc))
    def _dirty(self):
        if self.current:self.pending=True;self.queue_save()
    def apply(self):
        if not self.current:return
        try:
            from workflow_studio.runtime.model import _pairs
            params=json.loads(self.props.toPlainText(),object_pairs_hook=_pairs,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("Invalid JSON constant")))
            row=self.nodes[self.current]
            instance=self.registry().normalize(ModuleInstance(row["id"],row["ref"],params))
            row["params"]=instance.params;self.pending=False
            self.status.setText("Parameters applied");self.selection();self.queue_save()
        except (ValueError,TypeError) as exc:self.error(exc)
    def discard_pending(self):
        self.pending=False;self.selection();self.queue_save()
    def load(self,path):
        if self.pending:raise ValueError("Apply pending node parameters first")
        value=load_document(path);self.load_value(value)
        self.path=Path(path) if isinstance(value,GraphWorkflow) else None
    def load_value(self,value):
        graph=migrate_workflow(value) if isinstance(value,Workflow) else value
        old=self.embedded;self.embedded=list(graph.composites)
        try:self.registry()
        except BaseException:self.embedded=old;raise
        self.nodes={n.id:n.document() for n in graph.nodes};self.edges=[e.document() for e in graph.edges];self.path=None
        self.current=None;self.name.setText(graph.name);self.scene.rebuild();self.fit()
        self.last_document=graph.document()
        self.status.setText("已生成节点流程副本，原顺序流程未改动" if isinstance(value,Workflow) else "节点流程已加载");self.queue_save()
    def _may_replace_draft(self):
        if self.process.busy or self.pending:
            self.error("请先应用或放弃未保存的节点参数");return False
        if self.nodes and self.document().document()!=self.last_document:
            return w.QMessageBox.question(self,"当前草稿未保存","切换将替换当前画布草稿；已保存的工作流和模块不会改变。继续？",w.QMessageBox.Yes|w.QMessageBox.No,w.QMessageBox.No)==w.QMessageBox.Yes
        return True

    def new_draft(self):
        try:
            if not self._may_replace_draft():return
            self.load_value(GraphWorkflow.parse(dict(schema=2,name="新建模块" if self.workspace_mode=="module" else "新建工作流",nodes=[],edges=[],composites=[])))
            self._editing_module_id=None
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)

    def open_saved_snapshot(self,graph):
        if not self._may_replace_draft():return False
        self.load_value(graph);return True

    def save_to_library(self):
        if self.workspace_mode!="workflow" or self.process.busy:return
        try:
            graph=self.document();ident=self.saved_workflows.identity(graph.name)
            try:old=self.saved_workflows.load(ident)
            except FileNotFoundError:old=None
            if old is not None and old.graph.document()==graph.document():entry=old
            else:
                if old is not None and w.QMessageBox.question(self,"更新已保存工作流","更新“"+graph.name+"”的本地运行快照？",w.QMessageBox.Yes|w.QMessageBox.No,w.QMessageBox.No)!=w.QMessageBox.Yes:return
                entry=self.saved_workflows.save(graph,old.digest if old else None)
            self.last_document=graph.document();self.status.setText("已保存到工作流库");self.workflowSaved.emit(entry.ident)
            return entry
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)

    def auto_layout(self):
        if self.pending or self.process.busy:return
        try:
            graph=self.document();depth={n.id:0 for n in graph.nodes};rows={}
            outgoing={}
            for edge in graph.edges:outgoing.setdefault(edge.source,[]).append(edge.target)
            for ident in graph.order():
                x=depth[ident]*280;y=rows.get(depth[ident],0)
                node=self.scene.items_by_id[ident];node.setPos(x,y)
                rows[depth[ident]]=y+max(120,node.rect().height())+40
                for target in outgoing.get(ident,[]):depth[target]=max(depth[target],depth[ident]+1)
            self.fit();self.queue_save()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)

    def open_dialog(self):
        if self.process.busy:return
        if self.pending:self.error("Apply or discard pending parameters first");return
        if self.nodes and self.document().document()!=self.last_document:
            if w.QMessageBox.question(self,"Unsaved graph","Open another file and discard edits? Save first if needed.",w.QMessageBox.Yes|w.QMessageBox.No,w.QMessageBox.No)!=w.QMessageBox.Yes:return
        path,_=w.QFileDialog.getOpenFileName(self,"Open or migrate workflow","","JSON (*.json)")
        if path:
            try:self.load(path)
            except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def save_dialog(self):
        if self.process.busy:return
        path,_=w.QFileDialog.getSaveFileName(self,"Save graph",str(self.path or ""),"JSON (*.json)")
        if not path:return
        try:
            target=Path(path);exists=target.exists()
            if exists and w.QMessageBox.question(self,"Replace graph","Replace existing JSON file?",w.QMessageBox.Yes|w.QMessageBox.No,w.QMessageBox.No)!=w.QMessageBox.Yes:return
            save_graph(target,self.document(),replace=exists);self.path=target;self.last_document=self.document().document()
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def fit(self):
        if self.scene.items_by_id:
            rect=self.scene.itemsBoundingRect().adjusted(-45,-45,45,45)
            self.view.fitInView(rect,c.Qt.KeepAspectRatio)
            zoom=self.view.transform().m11()
            if zoom>1.0:self.view.scale(1.0/zoom,1.0/zoom);self.view.centerOn(rect.center())
    def preview(self):
        try:
            graph=self.document()
            if self.host_filter:require_host(graph,self.host_filter)
            plan=compile_workflow(graph)
            self.log.setPlainText("\n".join(str(a.path) for a in plan.outputs))
            self.status.setText("Output conflict" if plan.conflicts else "Preflight passed")
            return plan
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def run(self):
        if self.workspace_mode=="module":return
        try:
            from .batch.qt_window import busy
            if busy(self.config,self.host_filter):raise RuntimeError("批量队列正在执行；请先暂停")
            active=getattr(self.window(),"_active_run",None)
            if callable(active) and active() not in (None,self):raise RuntimeError("已有工作流正在执行")
            graph=self.document()
            if self.host_filter:require_host(graph,self.host_filter)
            self.process.start(graph,{k:v.text() for k,v in self.executables.items()})
        except (ValueError,OSError,RuntimeError) as exc:self.error(exc)
    def cancel(self):self.process.cancel()
    def busy(self,busy):
        self.split.setEnabled(not busy);self.name.setEnabled(not busy);self.preview_button.setEnabled(not busy);self.run_button.setEnabled(not busy);self.cancel_button.setEnabled(busy)
        for field in self.executables.values():field.setEnabled(not busy)
    def closeEvent(self,event):
        from .batch.qt_window import busy
        if busy(self.config,self.host_filter):self.error("请暂停批量队列后再关闭画布");event.ignore();return
        if self.process.busy or self._catalog_worker is not None:self.error("Finish active run/catalog check first");event.ignore();return
        self.save_timer.stop()
        if not self.save_workspace() and w.QMessageBox.question(self,"Workspace not saved","Close without saving graph draft?",w.QMessageBox.Yes|w.QMessageBox.No,w.QMessageBox.No)!=w.QMessageBox.Yes:event.ignore();return
        super().closeEvent(event)
