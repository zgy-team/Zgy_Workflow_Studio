"""Responsive module card gallery, independent from the execution model.

Paint only the card that changes. Qt-owned widgets maintain genuine drag,
keyboard focus and accessible names; no capture, no per-frame layout work.
"""
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from .bounded_scroll import BoundedScrollArea
from zgy_ui.theme import theme_for
from zgy_ui.motion import MotionValue
from collections import OrderedDict

MIME="application/x-zgy-workflow-module-ref"
META_ROLE=int(c.Qt.UserRole)+1
GROUPS={"上下文":"场景与上下文","导出":"导出模块","组合":"组合与复用","制作":"制作与检查","后处理":"媒体与整理"}
ORDER=("上下文","导出","组合","制作","后处理")
# Semantic names, not third-party DCC logos. The DCC is always plain text.
def _glyph(ref):
    name=ref.split("@",1)[0]
    variants=(("scene.source","folder"),("context.output","output"),("context.selection","select"),
              ("context.frames","frames"),("export.abc","cube"),("export.hair-fbx","hair"),
              ("export.obj-snapshot","cube"),("export.selection-fbx","bones"),("export.fbx","bones"),("export.csv","grid"),("capture.playblast","camera"),("capture.camera-preview","camera"),
              ("scene.reference-swap","link"),("scene.bake","wave"),("inspect.timing","frames"),("inspect.scene","inspect"),
              ("media.transcode","media"),("files.organize","folder"),("archive.zip","zip"))
    for suffix,kind in variants:
        if name.endswith(suffix):return kind
    return "layers"

def _short(ref):
    kind=_glyph(ref)
    return {"folder":"指定场景或目录","output":"配置输出目标","select":"精确对象清单","frames":"设置帧范围",
            "cube":"几何缓存导出","bones":"动画数据导出","hair":"毛发控制器","grid":"逐帧属性数据",
            "camera":"生成预览画面","link":"替换场景引用","wave":"动画预处理","inspect":"验证场景数据",
            "media":"处理视频产物","zip":"产物归档","layers":"可复用工作流"}.get(kind,"工作流模块")

def item_for(registry,ref):
    spec=registry.get(ref);enabled=registry.enabled(ref)
    dcc=registry.dcc_label(ref);category=getattr(spec,"category","组合")
    if category=="媒体":category="制作"
    item=w.QListWidgetItem(dcc+" · "+spec.label)
    item.setData(c.Qt.UserRole,ref)
    raw=getattr(spec,"raw",None)
    subtitle=("v"+raw["version"]+" · "+("已审核" if raw["visibility"]=="public" else "本地")) if isinstance(raw,dict) else _short(ref)
    item.setData(META_ROLE,dict(title=spec.label,dcc=dcc,category=category,description=spec.description,
                                subtitle=subtitle,glyph=_glyph(ref),tags=sorted(registry.dcc_tags(ref)),kind="module" if isinstance(raw,dict) else "atomic"))
    item.setToolTip(ref+"\n"+spec.description+("\n许可："+raw.get("license","未声明（旧格式）") if isinstance(raw,dict) else ""))
    if not enabled:item.setFlags(item.flags()&~(c.Qt.ItemIsEnabled|c.Qt.ItemIsDragEnabled))
    return item

def _blend(a,b,f):
    return g.QColor(round(a.red()*(1-f)+b.red()*f),round(a.green()*(1-f)+b.green()*f),
                    round(a.blue()*(1-f)+b.blue()*f),round(a.alpha()*(1-f)+b.alpha()*f))

def _stroke_icon(p,kind,rect,color):
    """Native, original 24-unit stroke pictograms; opaque accent lane."""
    p.save();p.translate(rect.left(),rect.top());p.scale(rect.width()/24,rect.height()/24)
    p.setPen(g.QPen(color,1.55,c.Qt.SolidLine,c.Qt.RoundCap,c.Qt.RoundJoin));p.setBrush(c.Qt.NoBrush)
    def line(a,b):p.drawLine(c.QPointF(*a),c.QPointF(*b))
    def path(points,close=False):
        q=g.QPainterPath(c.QPointF(*points[0]))
        for pt in points[1:]:q.lineTo(c.QPointF(*pt))
        if close:q.closeSubpath()
        p.drawPath(q)
    def box(x,y,ww,hh,r=2):p.drawRoundedRect(c.QRectF(x,y,ww,hh),r,r)
    def circle(x,y,r=2):p.drawEllipse(c.QPointF(x,y),r,r)
    def arrow(a,b):
        line(a,b);line((b[0]-3,b[1]-3),b);line((b[0]-3,b[1]+3),b)
    if kind=="folder":
        path([(3,6),(3,19),(21,19),(21,8),(12,8),(10,5),(3,5)],True);line((3,9),(21,9))
    elif kind=="output":
        box(3,5,13,14);arrow((10,12),(22,12))
    elif kind=="select":
        for pts in [[(3,8),(3,3),(8,3)],[(16,3),(21,3),(21,8)],[(21,16),(21,21),(16,21)],[(8,21),(3,21),(3,16)]]:path(pts)
        box(8,8,8,8,1.5)
    elif kind=="frames":
        box(3,5,18,14);line((7,8),(7,16));line((12,9),(12,16));line((17,8),(17,16));circle(12,12,2)
    elif kind=="cube":
        path([(12,2.5),(21,7.5),(21,16.5),(12,21.5),(3,16.5),(3,7.5)],True)
        path([(3,7.5),(12,12.5),(21,7.5)]);line((12,12.5),(12,21.5))
    elif kind in {"bones","hair"}:
        if kind=="bones":
            path([(5,5),(12,11),(19,5)]);line((12,11),(12,19))
            for x,y in [(5,5),(12,11),(19,5),(12,19)]:circle(x,y,2.1)
        else:
            for x in (5,12,19):
                q=g.QPainterPath(c.QPointF(x,3));q.cubicTo(c.QPointF(x-4,9),c.QPointF(x+4,14),c.QPointF(x,21));p.drawPath(q)
    elif kind=="grid":
        box(3,4,18,16)
        for x in (9,15):line((x,4),(x,20))
        for y in (9,14):line((3,y),(21,y))
    elif kind=="camera":
        box(3,7,13,11);path([(16,10),(21,7),(21,18),(16,15)],True);circle(9.5,12.5,2.4)
    elif kind=="link":
        box(3,5,8,13,3);box(13,6,8,13,3);line((9,9),(15,9));line((9,15),(15,15))
    elif kind=="wave":
        path([(3,14),(7,9),(11,17),(16,6),(21,12)],False);line((3,21),(21,21))
    elif kind=="inspect":
        circle(10,10,6);line((14.5,14.5),(21,21));path([(7,10),(9,12),(13,8)])
    elif kind=="media":
        box(3,4,18,16);path([(10,8),(16,12),(10,16)],True)
    elif kind=="zip":
        box(4,3,16,18);line((12,3),(12,14));line((12,6),(15,6));line((9,9),(12,9));box(10,14,4,4,1)
    else:
        box(3,4,12,12,3);box(9,9,12,12,3)
    p.restore()

class ModuleCard(w.QAbstractButton):
    def __init__(self,item,gallery,parent=None):
        super().__init__(parent)
        self.item=item;self.gallery=gallery
        self.meta=item.data(META_ROLE)
        self.setFocusPolicy(c.Qt.StrongFocus)
        self.setSizePolicy(w.QSizePolicy.Expanding,w.QSizePolicy.Fixed)
        self.setMinimumSize(102,68);self.setFixedHeight(68)
        self.setCursor(c.Qt.OpenHandCursor if item.flags()&c.Qt.ItemIsDragEnabled else c.Qt.ArrowCursor)
        self.setAccessibleName(self.meta["dcc"]+" "+self.meta["title"])
        self.setAccessibleDescription(self.meta["description"]+" "+item.data(c.Qt.UserRole))
        self.setToolTip(item.toolTip())
        self.setEnabled(bool(item.flags()&c.Qt.ItemIsEnabled))
        self._press=None;self._hover=0.
        self._motion=MotionValue(self,0.,self._set_hover)
        self.clicked.connect(lambda:self.gallery._select(self.item))
    def _set_hover(self,value):self._hover=float(value);self.update()
    def _animate(self,value):
        if not self.isEnabled():return
        self._motion.to(value,"hover")
    def enterEvent(self,event):self._animate(1.);super().enterEvent(event)
    def leaveEvent(self,event):self._animate(0.);super().leaveEvent(event)
    def hideEvent(self,event):self._motion.to(0.,immediate=True);super().hideEvent(event)
    def mousePressEvent(self,event):
        if event.button()==c.Qt.LeftButton:
            self._press=event.position().toPoint() if hasattr(event,"position") else event.pos()
            self.gallery._select(self.item)
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if self._press is not None and event.buttons()&c.Qt.LeftButton:
            pos=event.position().toPoint() if hasattr(event,"position") else event.pos()
            if (pos-self._press).manhattanLength()>=w.QApplication.startDragDistance():
                self._press=None;self.setDown(False)
                if self.item.flags()&c.Qt.ItemIsDragEnabled:
                    mime=c.QMimeData();mime.setData(MIME,self.item.data(c.Qt.UserRole).encode())
                    drag=g.QDrag(self);drag.setMimeData(mime);drag.setPixmap(self.grab())
                    (getattr(drag,"exec",None) or drag.exec_)(c.Qt.CopyAction)
                return
        super().mouseMoveEvent(event)
    def mouseReleaseEvent(self,event):self._press=None;super().mouseReleaseEvent(event)
    def mouseDoubleClickEvent(self,event):
        if self.isEnabled() and event.button()==c.Qt.LeftButton:
            self.gallery._select(self.item);self.gallery.itemDoubleClicked.emit(self.item);event.accept();return
        super().mouseDoubleClickEvent(event)
    def keyPressEvent(self,event):
        if event.key() in (c.Qt.Key_Return,c.Qt.Key_Enter) and self.isEnabled():
            self.gallery._select(self.item);self.gallery.itemDoubleClicked.emit(self.item);event.accept();return
        super().keyPressEvent(event)
    def paintEvent(self,event):
        t=theme_for(self);p=g.QPainter(self);p.setRenderHint(g.QPainter.Antialiasing)
        rect=c.QRectF(self.rect()).adjusted(1,1,-1,-1)
        text=g.QColor(t["text"]);muted=g.QColor(t["muted"]);disabled=g.QColor(t["disabled"])
        dark=g.QColor(t["canvas"]).lightness()<128
        colors={"maya":"#74BBD9" if dark else "#205D87","blender":"#DDB17C" if dark else "#985A22",
                "common":"#A9C9A1" if dark else "#3E7148"}
        tags=self.meta["tags"];accent=g.QColor(colors.get(tags[0],t["accent"]) if len(tags)==1 else t["accent"])
        enabled=self.isEnabled();selected=self.gallery.currentItem() is self.item
        base=g.QColor(t["surface"]);panel=g.QColor(t["panel"]);border=g.QColor(t["border"])
        fill=_blend(base,accent,.08*self._hover+(.12 if selected else 0)) if enabled else panel
        p.setBrush(fill);p.setPen(g.QPen(accent if enabled and (selected or self.hasFocus()) else _blend(border,accent,self._hover*.5 if enabled else 0),1.4 if selected or self.hasFocus() else .8))
        p.drawRoundedRect(rect,8,8)
        icon_rect=c.QRectF(7,8,24,24);p.setPen(c.Qt.NoPen)
        color=_blend(base,accent,.18 if enabled else .04);p.setBrush(color);p.drawRoundedRect(icon_rect,7,7)
        _stroke_icon(p,self.meta["glyph"],icon_rect.adjusted(4,4,-4,-4),accent if enabled else disabled)
        titlefont=self.font();titlefont.setPixelSize(12);titlefont.setBold(True);p.setFont(titlefont)
        p.setPen(text if enabled else disabled)
        p.drawText(c.QRectF(38,6,max(1,rect.width()-44),32),c.Qt.AlignLeft|c.Qt.AlignVCenter|c.Qt.TextWordWrap,self.meta["title"])
        font=self.font();font.setPixelSize(10);font.setBold(True);p.setFont(font)
        fm=p.fontMetrics();badge=self.meta["dcc"];badge_w=min(max(30,fm.horizontalAdvance(badge)+10),int(rect.width()-25))
        badge_rect=c.QRectF(8,43,badge_w,17)
        p.setPen(c.Qt.NoPen);p.setBrush(_blend(panel,accent,.14 if enabled else .03));p.drawRoundedRect(badge_rect,6,6)
        p.setPen(accent if enabled else disabled);p.drawText(badge_rect,c.Qt.AlignCenter,fm.elidedText(badge,c.Qt.ElideRight,max(1,badge_w-4)))
        tiny=self.font();tiny.setPixelSize(10);p.setFont(tiny);fm=p.fontMetrics()
        p.setPen(muted if enabled else disabled)
        subtitle_x=badge_rect.right()+5;subtitle_w=max(1,int(rect.right()-subtitle_x-12))
        p.drawText(c.QRectF(subtitle_x,43,subtitle_w,17),c.Qt.AlignLeft|c.Qt.AlignVCenter,
                   fm.elidedText(self.meta["subtitle"] if enabled else "待实现",c.Qt.ElideRight,subtitle_w))
        # Small functional state indicator, no decorative blinking.
        dot=g.QColor(t["good"] if enabled else t["disabled"]);p.setBrush(dot);p.setPen(c.Qt.NoPen);p.drawEllipse(c.QPointF(rect.right()-9,rect.bottom()-8),2.1,2.1)
        if self.isDown():
            color=g.QColor(t["accent"]);color.setAlpha(20);p.setBrush(color);p.drawRoundedRect(rect.adjusted(2,2,-2,-2),10,10)
        p.end()

class CategoryChip(w.QAbstractButton):
    def __init__(self,text,parent=None):
        super().__init__(parent);self.setText(text);self.setCheckable(True)
        self.setMinimumWidth(32);self.setFixedHeight(24);self.setFocusPolicy(c.Qt.StrongFocus)
        self.setSizePolicy(w.QSizePolicy.Expanding,w.QSizePolicy.Fixed)
        self.setCursor(c.Qt.PointingHandCursor)
    def paintEvent(self,event):
        t=theme_for(self);p=g.QPainter(self);p.setRenderHint(g.QPainter.Antialiasing)
        rect=c.QRectF(self.rect()).adjusted(.75,.75,-.75,-.75)
        selected=self.isChecked();hover=self.underMouse()
        base=g.QColor(t["panel"]);accent=g.QColor(t["accent"])
        color=_blend(base,accent,.17 if selected else .09 if hover else .01)
        p.setBrush(color);p.setPen(g.QPen(accent if selected or self.hasFocus() else g.QColor(t["border"]),1 if selected else .7))
        p.drawRoundedRect(rect,7,7)
        font=self.font();font.setPixelSize(11);font.setBold(selected);p.setFont(font)
        p.setPen(g.QColor(t["text"] if selected else t["muted"]))
        p.drawText(rect,c.Qt.AlignCenter,self.text());p.end()

class ModuleGallery(w.QWidget):
    itemDoubleClicked=c.Signal(object)
    currentItemChanged=c.Signal(object,object)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setMinimumWidth(138)
        self._items=[];self._current=None;self._cards={}
        self._columns=0;self._groups=[];self._category="all";self._grouping="category";self._kind="all";self._module_first=False
        outer=w.QVBoxLayout(self);outer.setContentsMargins(0,0,0,0);outer.setSpacing(6)
        self.category_bar=w.QWidget();self.category_layout=w.QGridLayout(self.category_bar)
        self.category_layout.setContentsMargins(0,0,0,0);self.category_layout.setSpacing(3)
        self.category_buttons=w.QButtonGroup(self);self.category_buttons.setExclusive(True)
        self._chips={}
        for category,caption in (("all","全部"),("上下文","场景"),("导出","导出"),("制作","制作"),("组合","组合"),("后处理","后期")):
            chip=CategoryChip(caption)
            chip.setToolTip(GROUPS.get(category,"所有模块"));chip.setAccessibleName("模块类型："+caption)
            chip.clicked.connect(lambda _=False,key=category:self.set_category(key))
            self.category_buttons.addButton(chip);self._chips[category]=chip
        self._chips["all"].setChecked(True);outer.addWidget(self.category_bar)
        self.kind_bar=w.QWidget();kind_layout=w.QHBoxLayout(self.kind_bar);kind_layout.setContentsMargins(0,0,0,0);kind_layout.setSpacing(3)
        self._kind_group=w.QButtonGroup(self);self._kind_group.setExclusive(True);self._kind_chips={}
        for key,title in (("all","全部"),("atomic","命令"),("module","模块")):
            chip=CategoryChip(title);chip.clicked.connect(lambda _=False,k=key:self.set_kind(k))
            self._kind_group.addButton(chip);kind_layout.addWidget(chip);self._kind_chips[key]=chip
        self._kind_chips["all"].setChecked(True);outer.addWidget(self.kind_bar);self.kind_bar.hide()
        self.scroll=BoundedScrollArea(preferred=(220,260),minimum=(48,48))
        self.scroll.setHorizontalScrollBarPolicy(c.Qt.ScrollBarAlwaysOff);self.scroll.setFrameShape(w.QFrame.NoFrame)
        outer.addWidget(self.scroll,1)
        self._timer=c.QTimer(self);self._timer.setSingleShot(True);self._timer.setInterval(0);self._timer.timeout.connect(self.rebuild)
        self._body=None;self._selected_ref=None;self._chip_columns=0
        self._layout_chips()
        self.rebuild()
    def sizeHint(self):
        hint=super().sizeHint();return c.QSize(max(138,min(hint.width(),320)),max(140,min(hint.height(),340)))
    def minimumSizeHint(self):
        hint=super().minimumSizeHint();return c.QSize(max(138,hint.width()),min(120,hint.height()))
    def viewport(self):return self.scroll.viewport()
    def verticalScrollBar(self):return self.scroll.verticalScrollBar()
    def count(self):return len(self._items)
    def item(self,index):return self._items[index] if 0<=index<len(self._items) else None
    def currentItem(self):return self._current
    def currentRow(self):return self._items.index(self._current) if self._current in self._items else -1
    def setCurrentRow(self,index):
        item=self.item(index)
        if item is not None and item.flags()&c.Qt.ItemIsEnabled:self._select(item)
    def setCurrentItem(self,item):
        if item in self._items and item.flags()&c.Qt.ItemIsEnabled:self._select(item)
    def _select(self,item):
        if item is self._current:return
        old=self._current;self._current=item;self._selected_ref=item.data(c.Qt.UserRole) if item else None
        for key in (old,item):
            if key is not None:
                card=self._cards.get(key.data(c.Qt.UserRole))
                if card:card.update()
        self.currentItemChanged.emit(item,old)
    def clear(self):
        self._items=[];self._current=None;self._timer.start()
    def addItem(self,item):
        if not item.data(META_ROLE):raise ValueError("Gallery item metadata missing")
        self._items.append(item)
        if item.data(c.Qt.UserRole)==self._selected_ref and item.flags()&c.Qt.ItemIsEnabled and (self._category=="all" or self._category==item.data(META_ROLE)["category"]):self._current=item
        self._timer.start()
    def _layout_chips(self):
        # Compact chip controls stay pinned while the module cards scroll.
        cols=6 if self.width()>=245 else 3
        if cols==self._chip_columns:return
        self._chip_columns=cols
        for index,chip in enumerate(self._chips.values()):
            self.category_layout.removeWidget(chip)
            self.category_layout.addWidget(chip,index//cols,index%cols)
        for col in range(6):self.category_layout.setColumnStretch(col,1 if col<cols else 0)

    def set_category(self,value):
        if value not in self._chips:raise ValueError("Unknown module category")
        self._category=value;self._chips[value].setChecked(True)
        if self._current and value!="all" and self._current.data(META_ROLE)["category"]!=value:self._select(None)
        self.rebuild();self.verticalScrollBar().setValue(0)

    def set_grouping(self,grouping,module_first=False):
        if grouping not in ("category","kind"):raise ValueError("Invalid module grouping")
        self._grouping=grouping;self._module_first=module_first;self.category_bar.setVisible(grouping=="category");self.kind_bar.setVisible(grouping=="kind")
        if grouping=="kind":self._category="all"
        self.rebuild()

    def set_kind(self,kind):
        if kind not in self._kind_chips:raise ValueError("Invalid module kind")
        self._kind=kind;self._kind_chips[kind].setChecked(True)
        if self._current is not None and kind!="all" and self._current.data(META_ROLE)["kind"]!=kind:self._select(None)
        self.rebuild();self.verticalScrollBar().setValue(0)

    def _column_count(self):
        # 2 or 3 tiles at comfortable widths; narrow panels degrade to cards,
        # not a dropdown, and never force horizontal scrolling.
        return max(1,min(3,(max(0,self.viewport().width()-6)+8)//126))
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"_timer"):
            self._layout_chips()
            if self._column_count()!=self._columns:self._timer.start()
    def rebuild(self):
        scroll=self.verticalScrollBar().value();columns=self._column_count();self._columns=columns
        # Keep the scroll area and its native controls; only replace the group body.
        body=w.QWidget();body.setObjectName("moduleGalleryBody")
        layout=w.QVBoxLayout(body);layout.setContentsMargins(3,4,3,8);layout.setSpacing(6);self._cards={}
        groups=OrderedDict()
        for item in self._items:
            category=item.data(META_ROLE)["category"]
            if self._grouping=="kind":
                kind=item.data(META_ROLE)["kind"]
                if self._kind=="all" or self._kind==kind:groups.setdefault(kind,[]).append(item)
            elif self._category=="all" or self._category==category:groups.setdefault(category,[]).append(item)
        self._groups=[]
        order=(("module","atomic") if self._module_first else ("atomic","module")) if self._grouping=="kind" else ORDER
        captions={"atomic":"基础命令","module":"已封装模块"} if self._grouping=="kind" else GROUPS
        for category in sorted(groups,key=lambda key:(order.index(key) if key in order else len(order),key)):
            items=sorted(groups[category],key=lambda item:0 if item.flags()&c.Qt.ItemIsEnabled else 1);self._groups.append(category)
            heading=w.QLabel("%s  ·  %d"%(captions.get(category,category),len(items)));headfont=heading.font();headfont.setBold(True);headfont.setPixelSize(12);heading.setFont(headfont)
            heading.setProperty("dqRole","muted");layout.addWidget(heading)
            grid=w.QGridLayout();grid.setHorizontalSpacing(7);grid.setVerticalSpacing(7);grid.setContentsMargins(0,0,0,0)
            for col in range(columns):grid.setColumnStretch(col,1)
            for i,item in enumerate(items):
                card=ModuleCard(item,self,body);self._cards[item.data(c.Qt.UserRole)]=card
                grid.addWidget(card,i//columns,i%columns)
            layout.addLayout(grid)
        if not groups:
            caption=w.QLabel("没有匹配的模块");caption.setAlignment(c.Qt.AlignCenter);layout.addWidget(caption)
        layout.addStretch(1)
        self.scroll.setWidget(body);self._body=body
        self.verticalScrollBar().setValue(scroll)
