"""Host-independent graph canvas: painting and pointer gestures only."""
import math
from zgy_ui.qt import QtCore as c, QtGui as g, QtWidgets as w
from zgy_ui.theme import theme_for
from .editor import MIME
from .graph import GraphNode, ports
from .model import ModuleInstance, Composite
from .studio_icons import glyph,paint_icon,accent_for
if w.__name__.startswith("PySide6"):
    from shiboken6 import isValid as _qt_valid
else:
    from shiboken2 import isValid as _qt_valid

COLORS={"Scene":"#78b7dd","Selection":"#b8cc89","FrameRange":"#e4be73","OutputLocation":"#be9fdf","GeometryCache":"#7ec9bd","FBX":"#dc9387","CSV":"#a7c3ec","FileSet":"#c7c7c7","Video":"#d6c5ff","Report":"#edc7a2"}

ARTIFACT_LABELS={"Scene":"场景","Selection":"选择集","FrameRange":"帧范围","OutputLocation":"输出位置","GeometryCache":"几何缓存","FBX":"FBX","CSV":"CSV","FileSet":"文件集","Video":"视频","Report":"报告"}

def _mix(a,b,t):
    a,b=g.QColor(a),g.QColor(b)
    return g.QColor(*(round(x+(y-x)*t) for x,y in zip(a.getRgb(),b.getRgb())))


class PortItem(w.QGraphicsEllipseItem):
    """Paint a small visible socket inside a generous native hit area."""
    def __init__(self,node,port,output,index,duplicate=False):
        super().__init__(-9,-9,18,18,node)
        self.node=node;self.port=port;self.output=output;self.state="normal";self.connected=False
        self.color=g.QColor(COLORS.get(port.artifact,"#c7c7c7"))
        self.setPos(node.rect().width() if output else 0,58+index*25);self.setZValue(5)
        title=ARTIFACT_LABELS.get(port.artifact,port.artifact)+(" · "+port.name if duplicate else "")
        self.text=w.QGraphicsSimpleTextItem(node)
        font=self.text.font();font.setPointSizeF(9.5);self.text.setFont(font)
        metrics=g.QFontMetrics(font)
        self.text.setText(metrics.elidedText(title,c.Qt.ElideRight,102))
        self.text.setPos(node.rect().width()-15-self.text.boundingRect().width() if output else 15,58+index*25-self.text.boundingRect().height()/2)
        self.text.setAcceptedMouseButtons(c.Qt.NoButton);self.text.setCacheMode(w.QGraphicsItem.DeviceCoordinateCache)
        self.setToolTip(("输出" if output else "输入")+" · "+title+" / "+port.name+" ("+port.artifact+")")
        # Gestures belong to GraphView (QMouseEvent), not transient Python
        # QGraphicsSceneMouseEvent wrappers dispatched by scene items.
        self.setAcceptedMouseButtons(c.Qt.NoButton)
        self.refresh_theme()

    def refresh_theme(self):
        self.text.setBrush(g.QColor(theme_for(self.node.canvas.window)["muted"]));self.update()

    def set_state(self,state):
        if self.state!=state:self.state=state;self.update()

    def paint(self,painter,option,widget=None):
        t=theme_for(self.node.canvas.window);painter.save();painter.setRenderHint(g.QPainter.Antialiasing,True)
        color=g.QColor(t["warn"]) if self.state=="replace" else g.QColor(t["danger"]) if self.state=="invalid" else self.color
        active=self.state in ("source","valid","replace","hover","invalid")
        if active:
            glow=g.QColor(color);glow.setAlpha(55)
            painter.setPen(c.Qt.NoPen);painter.setBrush(glow);painter.drawEllipse(c.QPointF(),8.2,8.2)
        painter.setPen(g.QPen(color,1.8));painter.setBrush(color if self.connected or self.state in ("source","valid","replace") else g.QColor(t["input"]))
        painter.drawEllipse(c.QPointF(),4.8 if active else 4.3,4.8 if active else 4.3)
        if self.state in ("valid","replace"):
            painter.setPen(g.QPen(g.QColor(t["text"]),1.2));painter.drawEllipse(c.QPointF(),7,7)
        painter.restore()


def ordered_ports(items):
    priority=tuple(ARTIFACT_LABELS)
    return sorted(items,key=lambda port:(priority.index(port.artifact) if port.artifact in priority else len(priority),port.name))


class NodeItem(w.QGraphicsRectItem):
    WIDTH=248
    def __init__(self,scene,node,spec,dcc_label):
        ins,outs=ports(spec)
        ins=ordered_ports(ins);outs=ordered_ports(outs)
        height=83+25*max(1,len(ins),len(outs))
        super().__init__(0,0,self.WIDTH,height)
        self.ident=node.id;self.canvas=scene;self.ins={};self.outs={};self.runtime_state=""
        self.dcc_label=dcc_label;self.glyph=glyph(node.instance.ref)
        self.accent=accent_for(dcc_label,theme_for(scene.window))
        self.setPen(g.QPen(g.QColor("#617486"),1.2))
        self.setFlag(w.QGraphicsItem.ItemIsMovable,True);self.setFlag(w.QGraphicsItem.ItemIsSelectable,True)
        self.setFlag(w.QGraphicsItem.ItemSendsGeometryChanges,True)
        self.setCacheMode(w.QGraphicsItem.DeviceCoordinateCache)
        self.title=w.QGraphicsSimpleTextItem(self);font=self.title.font();font.setPointSizeF(11);font.setBold(True);self.title.setFont(font)
        self.title.setText(g.QFontMetrics(font).elidedText(spec.label,c.Qt.ElideRight,self.WIDTH-52));self.title.setPos(36,8)
        self.title.setAcceptedMouseButtons(c.Qt.NoButton);self.title.setCacheMode(w.QGraphicsItem.DeviceCoordinateCache)
        scope=dcc_label+(" · 模块" if isinstance(spec,Composite) else " · 命令")
        self.badge=w.QGraphicsSimpleTextItem(scope,self);font=self.badge.font();font.setPointSizeF(8.5);self.badge.setFont(font)
        self.badge.setPos(15,height-24);self.badge.setAcceptedMouseButtons(c.Qt.NoButton);self.badge.setCacheMode(w.QGraphicsItem.DeviceCoordinateCache)
        self.setToolTip(spec.label+"\n"+scope+("\n双击进入模块内部" if isinstance(spec,Composite) and spec.graph else ""))
        self.param_summary=None
        self.frame_param=next((p.key for p in spec.parameters if p.kind=="frames"),None)
        if self.frame_param is not None:
            self.param_summary=w.QGraphicsSimpleTextItem(self)
            self.param_summary.setFont(self.badge.font());self.param_summary.setAcceptedMouseButtons(c.Qt.NoButton)
            self.param_summary.setCacheMode(w.QGraphicsItem.DeviceCoordinateCache)
            self.set_parameter_summary(node.instance.params)
        self.in_label=w.QGraphicsSimpleTextItem("输入" if ins else "",self);self.out_label=w.QGraphicsSimpleTextItem("输出" if outs else "",self)
        for item in (self.in_label,self.out_label):
            font=item.font();font.setPointSizeF(8);item.setFont(font);item.setAcceptedMouseButtons(c.Qt.NoButton);item.setCacheMode(w.QGraphicsItem.DeviceCoordinateCache)
        self.in_label.setPos(15,34);self.out_label.setPos(self.WIDTH-15-self.out_label.boundingRect().width(),34)
        for i,port in enumerate(ins):self.ins[port.name]=PortItem(self,port,False,i,sum(p.artifact==port.artifact for p in ins)>1)
        for i,port in enumerate(outs):self.outs[port.name]=PortItem(self,port,True,i,sum(p.artifact==port.artifact for p in outs)>1)
        self.setPos(node.x,node.y);self.refresh_theme()

    def set_parameter_summary(self,params):
        if self.param_summary is None:return
        frames=params.get(self.frame_param)
        summary="场景时间" if frames is None else "%s – %s"%(frames[0],frames[1])
        if self.param_summary.text()!=summary:
            full=summary;summary=g.QFontMetrics(self.param_summary.font()).elidedText(full,c.Qt.ElideLeft,112)
            self.param_summary.setText(summary);self.param_summary.setToolTip(full)
            self.param_summary.setPos(self.WIDTH-27-self.param_summary.boundingRect().width(),self.rect().height()-24)
    def set_execution_state(self,state):
        if self.runtime_state!=state:self.runtime_state=state;self.update()
    def refresh_theme(self):
        t=theme_for(self.canvas.window)
        self.accent=accent_for(self.dcc_label,t);self.title.setBrush(g.QColor(t["text"]));self.badge.setBrush(self.accent)
        if self.param_summary is not None:self.param_summary.setBrush(g.QColor(t["text"]))
        for item in (self.in_label,self.out_label):item.setBrush(g.QColor(t["subtle"]))
        for port in (*self.ins.values(),*self.outs.values()):port.refresh_theme()
        self.update()

    def paint(self,painter,option,widget=None):
        painter.save();painter.setRenderHint(g.QPainter.Antialiasing,True)
        t=theme_for(self.canvas.window);rect=self.rect().adjusted(.9,.9,-.9,-.9)
        # Restrained material. No custom shadow widget, opacity effect or timer.
        painter.setPen(g.QPen(self.accent if self.isSelected() else g.QColor(t["border"]),1.9 if self.isSelected() else 1.0))
        painter.setBrush(g.QColor(t["surface"]));painter.drawRoundedRect(rect,10,10)
        header=c.QRectF(rect.left()+1,rect.top()+1,rect.width()-2,29)
        painter.save();clip=g.QPainterPath();clip.addRoundedRect(rect,10,10);painter.setClipPath(clip)
        painter.setPen(c.Qt.NoPen);painter.setBrush(_mix(t["panel"],self.accent,.08));painter.drawRect(header);painter.restore()
        accent=g.QColor(self.accent);accent.setAlpha(235 if self.isSelected() else 145)
        painter.setPen(g.QPen(accent,2,c.Qt.SolidLine,c.Qt.RoundCap));painter.drawLine(c.QPointF(3,10),c.QPointF(3,23))
        painter.setPen(c.Qt.NoPen);painter.setBrush(_mix(t["panel"],self.accent,.22));painter.drawRoundedRect(c.QRectF(9,5,23,23),6,6)
        paint_icon(painter,self.glyph,c.QRectF(12,8,17,17),self.accent)
        line=g.QColor(t["border"]);line.setAlpha(120)
        painter.setPen(g.QPen(line,1));painter.drawLine(c.QPointF(14,30),c.QPointF(self.WIDTH-14,30))
        painter.drawLine(c.QPointF(14,rect.bottom()-29),c.QPointF(self.WIDTH-14,rect.bottom()-29))
        state_colors={"validated":t["subtle"],"starting":t["accent"],"running":t["accent"],"succeeded":t["good"],"failed":t["danger"],"unknown":t["warn"],"cancelled":t["warn"]}
        if self.runtime_state in state_colors:
            painter.setPen(c.Qt.NoPen);painter.setBrush(g.QColor(state_colors[self.runtime_state]))
            painter.drawEllipse(c.QPointF(self.WIDTH-15,rect.bottom()-14),4.3,4.3)
        painter.restore()

    def itemChange(self,change,value):
        if change==w.QGraphicsItem.ItemPositionHasChanged and _qt_valid(self) and self.scene() and _qt_valid(self.canvas):
            self.canvas.moved(self.ident,value)
        return super().itemChange(change,value)


def wire_path(a,b):
    path=g.QPainterPath(a);dx=max(45,abs(b.x()-a.x())*.45)
    # Tangent stays horizontal regardless of node order.
    path.cubicTo(a+c.QPointF(dx,0),b-c.QPointF(dx,0),b);return path


class WireItem(w.QGraphicsPathItem):
    def __init__(self,path,color,raw):
        super().__init__(path);self.color=g.QColor(color)
        self.setPen(g.QPen(self.color,2.0,c.Qt.SolidLine,c.Qt.RoundCap))
        self.setZValue(-1);self.setFlag(w.QGraphicsItem.ItemIsSelectable,True);self.setData(0,raw)
    def shape(self):
        stroker=g.QPainterPathStroker();stroker.setWidth(12);stroker.setCapStyle(c.Qt.RoundCap)
        return stroker.createStroke(self.path())
    def boundingRect(self):
        return self.path().controlPointRect().adjusted(-6,-6,6,6)
    def paint(self,painter,option,widget=None):
        painter.save();painter.setRenderHint(g.QPainter.Antialiasing,True)
        if self.isSelected():
            halo=g.QColor(self.color);halo.setAlpha(65)
            painter.setPen(g.QPen(halo,6,c.Qt.SolidLine,c.Qt.RoundCap));painter.drawPath(self.path())
        painter.setPen(g.QPen(self.color,2.7 if self.isSelected() else 1.8,c.Qt.SolidLine,c.Qt.RoundCap))
        painter.drawPath(self.path());painter.restore()


class GraphScene(w.QGraphicsScene):
    """Stable graph model and non-item temporary wire preview.

    QGraphicsScene owns/deletes its C++ items. Keep transient drag state as
    stable node/port identities and a value-type QPainterPath, never a borrowed
    QGraphicsPathItem which can be invalidated by a native event or rebuild.
    """
    def __init__(self,window):
        super().__init__(window);self.window=window;self.items_by_id={};self.wires=[];self._adjacent={}
        self.pending=None;self._preview_path=None;self._rebuilding=False
        self._target=None;self._hover=None;self._blocked=set();self._occupied={}
        self.setSceneRect(-5000,-5000,10000,10000)
        self.setBackgroundBrush(g.QColor("#19232e"))
    def drawBackground(self,painter,rect):
        super().drawBackground(painter,rect)
        zoom=max(.001,abs(painter.worldTransform().m11()))
        step=24
        while step*zoom<14 or rect.width()*rect.height()/(step*step)>8000:step*=2
        t=theme_for(self.window);point=g.QColor(t["highlight"]);point.setAlpha(52)
        painter.save();painter.setRenderHint(g.QPainter.Antialiasing,False)
        painter.setPen(g.QPen(point,0))
        points=[];x=math.floor(rect.left()/step)*step
        while x<rect.right():
            y=math.floor(rect.top()/step)*step
            while y<rect.bottom():points.append(c.QPointF(x,y));y+=step
            x+=step
        if points:painter.drawPoints(g.QPolygonF(points))
        painter.restore()

    def drawForeground(self,painter,rect):
        super().drawForeground(painter,rect)
        path=self._preview_path
        if path is None:return
        src=self._port(*self.pending) if self.pending else None
        if src is None:return
        painter.save();painter.setRenderHint(g.QPainter.Antialiasing,True)
        state=self._target_state(self._target)
        theme=theme_for(self.window)
        color=g.QColor(theme["warn"]) if state=="replace" else g.QColor(theme["danger"]) if self._target is not None and state=="invalid" else src.color
        painter.setPen(g.QPen(color,2.3,c.Qt.SolidLine if state in ("valid","replace") else c.Qt.DashLine,c.Qt.RoundCap))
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
        self.cancel_wire();self.items_by_id={};self.wires=[];self._adjacent={}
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
    @staticmethod
    def edge_key(raw):
        return tuple(raw[key] for key in ("source","output","target","input"))

    def add_node(self,raw,reg):
        node=GraphNode(ModuleInstance.parse({k:raw[k] for k in ("id","ref","params")}),raw["x"],raw["y"])
        item=NodeItem(self,node,reg.get(node.instance.ref),reg.dcc_label(node.instance.ref))
        self.addItem(item);self.items_by_id[node.id]=item
        return item

    def sync_nodes(self,reg,notify=True):
        """Keep unaffected C++ items, selection and caches alive when editing."""
        self.cancel_wire()
        old_block=self.blockSignals(True);self._rebuilding=True
        try:
            for ident,item in list(self.items_by_id.items()):
                if ident not in self.window.nodes:
                    self.items_by_id.pop(ident)
                    if self._live_item(item):self.removeItem(item)
            for ident,raw in self.window.nodes.items():
                if ident not in self.items_by_id:self.add_node(raw,reg)
                else:
                    item=self.items_by_id[ident];pos=c.QPointF(raw["x"],raw["y"])
                    if item.pos()!=pos:item.setPos(pos)
                    item.set_parameter_summary(raw["params"])
            self.update_wires()
        finally:
            self._rebuilding=False;self.blockSignals(old_block)
        if notify and not old_block:self.selectionChanged.emit()

    def update_wires(self):
        old={self.edge_key(item.data(0)):item for item in self.wires if self._live_item(item)}
        wires=[];adjacent={};connected=set()
        for raw in self.window.edges:
            src=self._port(raw["source"],raw["output"],True)
            dst=self._port(raw["target"],raw["input"],False)
            if src is None or dst is None:continue
            connected.update(((raw["source"],raw["output"],True),(raw["target"],raw["input"],False)))
            item=old.pop(self.edge_key(raw),None)
            if item is None:
                item=WireItem(wire_path(src.scenePos(),dst.scenePos()),src.color,raw);self.addItem(item)
            else:
                path=item.path()
                if path.elementCount()==0 or path.currentPosition()!=dst.scenePos() or c.QPointF(path.elementAt(0).x,path.elementAt(0).y)!=src.scenePos():
                    item.setPath(wire_path(src.scenePos(),dst.scenePos()))
            wires.append(item)
            for ident in (raw["source"],raw["target"]):adjacent.setdefault(ident,[]).append(item)
        for item in old.values():
            if self._live_item(item):self.removeItem(item)
        self.wires=wires;self._adjacent=adjacent
        for ident,node in self.items_by_id.items():
            for output,ports_ in ((False,node.ins),(True,node.outs)):
                for name,port in ports_.items():
                    state=(ident,name,output) in connected
                    if port.connected!=state:port.connected=state;port.update()
        if hasattr(self.window,"update_canvas_info"):self.window.update_canvas_info()
    def moved(self,ident,pos):
        if self._rebuilding:return
        if ident in self.window.nodes:
            self.window.nodes[ident]["x"]=pos.x();self.window.nodes[ident]["y"]=pos.y()
            for item in self._adjacent.get(ident,()):
                if not self._live_item(item):continue
                edge=item.data(0)
                src=self._port(edge["source"],edge["output"],True)
                dst=self._port(edge["target"],edge["input"],False)
                if src is not None and dst is not None:item.setPath(wire_path(src.scenePos(),dst.scenePos()))
            self.window.queue_save()
    def set_hover(self,port):
        if self.pending: return
        if self._hover is port:return
        if self._live_item(self._hover):self._hover.set_state("normal")
        self._hover=port
        if self._live_item(port):port.set_state("hover")

    def begin_wire(self,port,pos):
        self.cancel_wire();self.set_hover(None)
        key=self._port_key(port)
        if key is None or self.window.process.busy or not self.window.finish_parameter_edit():return
        self.pending=(*key,port.output)
        # One traversal per gesture: output-origin blocks ancestors, input-
        # origin blocks descendants. Replacing an incoming edge cannot create
        # a new path from the destination back to the source.
        adjacency={}
        self._occupied={(edge["target"],edge["input"]):dict(edge) for edge in self.window.edges}
        for edge in self.window.edges:
            a,b=(edge["target"],edge["source"]) if port.output else (edge["source"],edge["target"])
            adjacency.setdefault(a,[]).append(b)
        todo=[key[0]]
        while todo:
            ident=todo.pop()
            if ident in self._blocked:continue
            self._blocked.add(ident);todo.extend(adjacency.get(ident,()))
        port.set_state("source")
        if hasattr(self.window,"canvas_info"):self.window.canvas_info.setText("拖至匹配端口 · 空白处搜索节点")
        self.move_wire(pos)

    def _candidate(self,port):
        if self.pending is None or not self._live_item(port):return None,None
        anchor=self._port(*self.pending);other=self._port_key(port)
        if (anchor is None or other is None or anchor.output==port.output
                or other[0] in self._blocked or anchor.port.artifact!=port.port.artifact):
            return None,None
        a=self.pending[:2];b=other
        source,target=(a,b) if anchor.output else (b,a)
        raw=dict(source=source[0],output=source[1],target=target[0],input=target[1])
        previous=self._occupied.get(target)
        if raw==previous:return None,None  # same connection is a no-op
        return raw,previous

    def _target_state(self,port):
        raw,previous=self._candidate(port)
        return "invalid" if raw is None else "replace" if previous else "valid"

    def _valid_target(self,port):
        return self._candidate(port)[0] is not None

    def port_at(self,pos,tolerance=0):
        items=self.items(c.QRectF(pos.x()-tolerance,pos.y()-tolerance,2*tolerance,2*tolerance)) if tolerance>0 else self.items(pos)
        ports=[item for item in items if isinstance(item,PortItem) and self._live_item(item)]
        return min(ports,key=lambda item:(item.scenePos()-pos).manhattanLength()) if ports else None

    def move_wire(self,pos,target=None):
        if self.pending is None:return
        anchor=self._port(*self.pending)
        if anchor is None:self.cancel_wire();return
        if target is not self._target:
            if self._live_item(self._target) and self._target is not anchor:self._target.set_state("normal")
            self._target=target
            state=self._target_state(target)
            if self._live_item(target) and target is not anchor:target.set_state(state)
            if hasattr(self.window,"canvas_info"):
                self.window.canvas_info.setText(
                    "释放以替换已有连线 · Esc 取消" if state=="replace" else
                    "释放以连接 · Esc 取消" if state=="valid" else
                    "拖至匹配端口 · 空白处搜索节点" if target is None else
                    "端口不兼容或已连接 · 不修改原连线")
        end=target.scenePos() if self._valid_target(target) else pos
        self._set_preview(wire_path(anchor.scenePos(),end) if anchor.output else wire_path(end,anchor.scenePos()))

    def cancel_wire(self):
        was_pending=self.pending is not None
        anchor=self._port(*self.pending) if self.pending else None
        for port in (anchor,self._target,self._hover):
            if self._live_item(port):port.set_state("normal")
        self.pending=None;self._target=None;self._hover=None;self._blocked=set();self._occupied={};self._set_preview(None)
        if was_pending:self.window.update_canvas_info()

    def release_wire(self,port,pos,target=None):
        # A late release belonging to a deleted/previous origin is harmless.
        key=self._port_key(port)
        if key is None or (*key,port.output)!=self.pending:return
        target=target if target is not None else self.port_at(pos)
        if self._valid_target(target):self.end_wire(target)
        else:self.cancel_wire()

    def end_wire(self,port):
        if self.pending is None:return
        raw,previous=self._candidate(port)
        self.cancel_wire()
        if raw is not None:self.window.connect_edge(raw,replace_edge=previous)


class GraphView(w.QGraphicsView):
    zoomChanged=c.Signal(float)
    def sizeHint(self):return c.QSize(480,320)
    def minimumSizeHint(self):return c.QSize(80,72)
    def __init__(self,scene):
        super().__init__(scene);self.setAcceptDrops(True);self.setRenderHint(g.QPainter.Antialiasing);self.setFrameShape(w.QFrame.NoFrame)
        self.setDragMode(w.QGraphicsView.RubberBandDrag);self.setTransformationAnchor(w.QGraphicsView.AnchorUnderMouse)
        self.setMouseTracking(True);self.viewport().setMouseTracking(True)
        self.setCacheMode(w.QGraphicsView.CacheBackground)
        self.setHorizontalScrollBarPolicy(c.Qt.ScrollBarAlwaysOff);self.setVerticalScrollBarPolicy(c.Qt.ScrollBarAlwaysOff)
        self._pan=None;self._wire_source=None;self._wire_press=None;self._node_drag=False
        self.centerOn(350,200)

    @staticmethod
    def _pos(event):return event.position().toPoint() if hasattr(event,"position") else event.pos()

    def _target_at(self,pos):
        if not self.viewport().rect().contains(pos):return None
        return self.scene().port_at(self.mapToScene(pos),min(15,5/max(.15,self.transform().m11())))

    def _end_node_drag(self):
        if self._node_drag:
            self._node_drag=False
            scene=self.scene()
            if scene is not None and _qt_valid(scene):scene.window.end_canvas_drag()

    def _cancel_gesture(self):
        self._end_node_drag()
        self._pan=None;self._wire_source=None;self._wire_press=None;self.viewport().unsetCursor()
        scene=self.scene()
        if scene is not None and _qt_valid(scene):scene.cancel_wire()

    def showEvent(self,event):
        super().showEvent(event)
        scene=self.scene()
        if scene is not None and _qt_valid(scene):
            window=scene.window
            if getattr(window,"_fit_pending",False) and getattr(window,"view",None) is self:
                window.request_fit()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        scene=self.scene()
        if scene is not None and _qt_valid(scene):
            window=scene.window
            if getattr(window,"_fit_pending",False) and getattr(window,"view",None) is self:
                window.fit()

    def keyPressEvent(self,event):
        if event.key()==c.Qt.Key_Escape:
            self._cancel_gesture();event.accept();return
        if event.matches(g.QKeySequence.Undo):
            self.scene().window.undo_edit();event.accept();return
        if event.matches(g.QKeySequence.Redo) or (event.key()==c.Qt.Key_Z and event.modifiers()==(c.Qt.ControlModifier|c.Qt.ShiftModifier)):
            self.scene().window.redo_edit();event.accept();return
        if event.key()==c.Qt.Key_D and event.modifiers()&c.Qt.ControlModifier:
            self.scene().window.duplicate_selected();event.accept();return
        if event.matches(g.QKeySequence.SelectAll):
            window=self.scene().window
            if not window.process.busy and window.finish_parameter_edit():window._select_nodes(list(window.nodes))
            event.accept();return
        if event.key()==c.Qt.Key_F and event.modifiers()==c.Qt.NoModifier:
            self.scene().window.cancel_pending_fit();self.scene().window.fit(selected=True);event.accept();return
        if event.key()==c.Qt.Key_Delete:
            self.scene().window.delete_selected();event.accept();return
        super().keyPressEvent(event)

    def hideEvent(self,event):
        self._cancel_gesture();super().hideEvent(event)

    def focusOutEvent(self,event):
        self._cancel_gesture();super().focusOutEvent(event)

    def mousePressEvent(self,event):
        pos=self._pos(event);scene=self.scene()
        scene.window.cancel_pending_fit()
        if event.button()==c.Qt.MiddleButton:
            self._cancel_gesture();self._pan=pos;self.viewport().setCursor(c.Qt.ClosedHandCursor)
            event.accept();return
        if event.button()==c.Qt.LeftButton:
            port=self._target_at(pos)
            if port is not None:
                self._cancel_gesture()
                scene.begin_wire(port,self.mapToScene(pos))
                if scene.pending is not None:self._wire_source=port;self._wire_press=pos;self.viewport().setCursor(c.Qt.CrossCursor)
                event.accept();return
        if scene.pending is not None:self._cancel_gesture()
        if event.button()==c.Qt.LeftButton:
            if not scene.window.finish_parameter_edit():event.accept();return
            item=self.itemAt(pos)
            while item is not None and not isinstance(item,NodeItem):item=item.parentItem()
            if item is not None:
                self._node_drag=True;scene.window.begin_canvas_drag();scene.set_hover(None)
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        pos=self._pos(event);scene=self.scene()
        if self._pan is not None:
            delta=pos-self._pan;self._pan=pos
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value()-delta.y())
            event.accept();return
        if self._wire_source is not None:
            scene.move_wire(self.mapToScene(pos),self._target_at(pos));event.accept();return
        if not self._node_drag and not (event.buttons()&c.Qt.LeftButton):scene.set_hover(self._target_at(pos))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        pos=self._pos(event)
        if event.button()==c.Qt.MiddleButton and self._pan is not None:
            self._pan=None;self.viewport().unsetCursor();event.accept();return
        if event.button()==c.Qt.LeftButton and self._wire_source is not None:
            src=self._wire_source;start=self._wire_press;self._wire_source=None;self._wire_press=None
            scene=self.scene()
            target=self._target_at(pos)
            # Blank drop after a real drag offers compatible nodes. An empty
            # click, outside viewport, wrong target or cancelled search edits nothing.
            anchor=scene.pending;previous=None
            if target is not None:scene.release_wire(src,self.mapToScene(pos),target)
            elif (anchor is not None and start is not None and (pos-start).manhattanLength()>=w.QApplication.startDragDistance()
                  and self.viewport().rect().contains(pos) and self.itemAt(pos) is None and scene._port(*anchor) is src):
                if not anchor[2]:previous=scene._occupied.get(anchor[:2])
                scene.cancel_wire();self.viewport().unsetCursor()
                scene.window.search_connected_node(anchor,previous,self.mapToScene(pos),self.viewport().mapToGlobal(pos))
            else:scene.cancel_wire()
            self.viewport().unsetCursor();event.accept();return
        super().mouseReleaseEvent(event)
        if event.button()==c.Qt.LeftButton:self._end_node_drag()

    def mouseDoubleClickEvent(self,event):
        if event.button()==c.Qt.LeftButton and self.scene() is not None:
            pos=self._pos(event);item=self.itemAt(pos)
            if item is None:
                self._cancel_gesture();self.scene().window.search_node_at(self.mapToScene(pos));event.accept();return
            if not isinstance(item,PortItem):
                while item is not None and not isinstance(item,NodeItem):item=item.parentItem()
                if item is not None:
                    self.scene().window.open_node(item.ident);event.accept();return
        super().mouseDoubleClickEvent(event)

    def leaveEvent(self,event):
        if self._wire_source is None:self.scene().set_hover(None)
        super().leaveEvent(event)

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
            self.scene().window.add_module(ref,self.mapToScene(self._pos(event)));event.acceptProposedAction()
        else:super().dropEvent(event)

    def set_zoom(self,value,anchor=None):
        self.scene().window.cancel_pending_fit()
        old=self.transform().m11();value=max(min(.15,old),min(3.,value))
        if abs(value-old)<.00001:return
        if anchor is None:anchor=self.viewport().rect().center()
        before=self.mapToScene(anchor)
        self.setTransformationAnchor(w.QGraphicsView.NoAnchor);self.scale(value/old,value/old)
        after=self.mapToScene(anchor)
        delta=after-before
        self.translate(delta.x(),delta.y())
        self.setTransformationAnchor(w.QGraphicsView.AnchorUnderMouse)
        self.zoomChanged.emit(self.transform().m11())

    def wheelEvent(self,event):
        delta=event.angleDelta().y() or event.pixelDelta().y()
        if delta:
            self.set_zoom(self.transform().m11()*pow(1.13,delta/120.),self._pos(event));event.accept()
        else:super().wheelEvent(event)
