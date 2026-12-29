# -*- coding: utf-8 -*-
"""Reusable glass cards, responsive sidebar and control primitives."""
import math
from .qt import QtCore as c, QtGui as g, QtWidgets as w
from .theme import theme_for,is_liquid
from .motion import MotionValue, blend, active_motion_count, motion_scale
from .material import GlassSurface,ScrollMaterialController
from .interaction import InteractionState,surface_rect,paint_feedback


def role(widget, value):
    widget.setProperty("dqRole", value)
    return widget


def label(text, kind=None, wrap=True):
    obj = w.QLabel(text)
    obj.setWordWrap(wrap)
    return role(obj, kind) if kind else obj


def button(text, callback, kind=None):
    obj = MotionButton(text)
    obj.setCursor(c.Qt.PointingHandCursor)
    obj.clicked.connect(lambda checked=False: callback())
    return role(obj, kind) if kind else obj


def row(layout, *widgets):
    r = w.QHBoxLayout()
    r.setSpacing(7)
    for widget in widgets:
        r.addWidget(widget)
    layout.addLayout(r)
    return r


class MotionButton(w.QPushButton):
    """Qt button with an optional optical surface; native hit box and signals."""
    def __init__(self, text="", parent=None):
        super().__init__(text,parent)
        from .liquid import LensCache
        self._optics=LensCache(self)
        self._interaction=InteractionState(self)
        self._hover=self._interaction.hover;self._press=self._interaction.press
        self._keyboard_focus=False

    def focusInEvent(self,event):
        self._keyboard_focus=event.reason()!=c.Qt.MouseFocusReason
        super().focusInEvent(event);self.update()

    def focusOutEvent(self,event):
        self._keyboard_focus=False;super().focusOutEvent(event);self.update()

    def mousePressEvent(self,event):
        self._keyboard_focus=False;super().mousePressEvent(event)

    def hideEvent(self,event):
        self._optics.clear();self._interaction.reset();super().hideEvent(event)

    def paintEvent(self,event):
        from .material import backdrop_for
        backdrop=backdrop_for(self)
        liquid=bool(backdrop and backdrop.identifier.startswith("liquid-"))
        role_name=self.property("dqRole")
        # Preserve Qt behavior and specialized rendering for icon, menu,
        # checkable, disclosure and disabled controls.
        custom=liquid and self.isEnabled() and self.icon().isNull() and not self.menu() and not self.isCheckable() and role_name!="disclosure"
        t=theme_for(self);r=c.QRectF(self.rect()).adjusted(1.5,1.5,-1.5,-1.5)
        if not custom:
            super().paintEvent(event)
            if not self.isEnabled():return
            p=g.QPainter(self);p.setRenderHint(g.QPainter.Antialiasing,True)
            paint_feedback(p,r,9,self._interaction,primary=role_name=="primary",quiet=True)
            p.end();return
        lens=self._optics.sample(r,min(10.,r.height()/2),readable=True)
        visual=surface_rect(r,self._interaction)
        radius=min(10.,visual.height()/2)
        p=g.QPainter(self);p.setRenderHint(g.QPainter.Antialiasing,True);p.setRenderHint(g.QPainter.SmoothPixmapTransform,True)
        p.setPen(c.Qt.NoPen)
        primary=role_name=="primary"
        hover=max(0.,min(1.,self._hover.value));press=max(0.,min(1.,self._press.value))
        ghost=role_name=="ghost"
        # A ghost stays quiet until interaction; primary stays unmistakable.
        opacity=(.26+.46*hover+.20*press) if ghost else 1.
        p.save();p.setOpacity(opacity)
        shadow=g.QColor(0,8,17,30+int(14*hover));p.setBrush(shadow)
        p.drawRoundedRect(visual.translated(0,1.2),radius,radius)
        if lens is not None:p.drawPixmap(visual,lens,c.QRectF(lens.rect()))
        else:
            p.setBrush(g.QColor(t["surface"]));p.drawRoundedRect(visual,radius,radius)
        p.restore()
        if primary:
            fill=g.QLinearGradient(visual.topLeft(),visual.bottomLeft())
            upper=g.QColor(t["primary_start"]);upper.setAlpha(228)
            lower=g.QColor(t["primary_end"]);lower.setAlpha(214)
            fill.setColorAt(0,upper);fill.setColorAt(1,lower);p.setBrush(fill);p.drawRoundedRect(visual,radius,radius)
            # A small directional caustic survives the semantic tint. It
            # reads as a curved meniscus, not an outline around the button.
            spec=g.QRadialGradient(c.QPointF(visual.left()+visual.width()*.25,visual.top()),
                                    max(16.,visual.width()*.55))
            spec.setColorAt(0,g.QColor(248,253,255,25))
            spec.setColorAt(.48,g.QColor(248,253,255,8))
            spec.setColorAt(1,g.QColor(248,253,255,0))
            p.setBrush(spec);p.drawRoundedRect(visual,radius,radius)
        elif role_name=="danger":
            fill=g.QColor(t["danger_bg"]);fill.setAlpha(150);p.setBrush(fill);p.drawRoundedRect(visual,radius,radius)
        elif not ghost:
            fill=g.QColor(t["accent"]);fill.setAlpha(15);p.setBrush(fill);p.drawRoundedRect(visual,radius,radius)
        paint_feedback(p,visual,radius,self._interaction,primary=primary)
        if self.hasFocus() and self._keyboard_focus:
            edge=g.QColor(t["accent_text"] if primary else t["accent"]);edge.setAlpha(180)
            p.setPen(g.QPen(edge,1.1));p.setBrush(c.Qt.NoBrush);p.drawRoundedRect(r.adjusted(1,1,-1,-1),radius,radius)
        color=t["accent_text"] if primary else t["danger"] if role_name=="danger" else t["text"]
        p.setFont(self.font());p.setPen(g.QColor(color))
        text=g.QFontMetrics(self.font()).elidedText(self.text(),c.Qt.ElideRight,max(1,int(r.width()-8)))
        p.drawText(r,c.Qt.AlignCenter,text);p.end()


class GlassCheckBox(w.QCheckBox):
    """Native checkbox semantics; Liquid task tiles get a material surface."""
    def __init__(self,text="",parent=None):
        super().__init__(text,parent)
        from .liquid import LensCache
        self._task_optics=LensCache(self)
        self._interaction=InteractionState(self)
        self._hover=self._interaction.hover;self._press=self._interaction.press
        self._selection=MotionValue(self,0.,lambda _:self.update())
        self.stateChanged.connect(self._state_changed)
        self._keyboard_focus=False

    def _state_changed(self,_):
        state=self.checkState()
        target=0. if state==c.Qt.Unchecked else .5 if state==c.Qt.PartiallyChecked else 1.
        self._selection.to(target,"selection")

    def hitButton(self,pos):
        # The entire task tile is visibly actionable, not just its label.
        if self.property("dqRole")=="task":return self.rect().contains(pos)
        return super().hitButton(pos)

    def focusInEvent(self,event):
        self._keyboard_focus=event.reason()!=c.Qt.MouseFocusReason
        super().focusInEvent(event);self.update()

    def focusOutEvent(self,event):
        self._keyboard_focus=False;super().focusOutEvent(event);self.update()

    def hideEvent(self,event):
        self._task_optics.clear();self._interaction.reset();super().hideEvent(event)

    def _task_material(self,p,opt,indicator):
        t=theme_for(self);enabled=self.isEnabled()
        r=c.QRectF(self.rect()).adjusted(1.5,1.5,-1.5,-1.5)
        radius=min(10.,r.height()/2)
        lens=self._task_optics.sample(r,radius,readable=True) if enabled else None
        visual=surface_rect(r,self._interaction)
        radius=min(radius,visual.height()/2)
        pos=max(0.,min(1.,self._selection.value))
        p.setPen(c.Qt.NoPen)
        p.save();p.setOpacity(.56+.44*pos if enabled else .50)
        if lens is not None:p.drawPixmap(visual,lens,c.QRectF(lens.rect()))
        else:
            p.setBrush(g.QColor(t["surface"]));p.drawRoundedRect(visual,radius,radius)
        p.restore()
        tint=g.QColor(t["accent"]);tint.setAlpha(int((10+62*pos) if enabled else 15*pos))
        p.setBrush(tint);p.drawRoundedRect(visual,radius,radius)
        paint_feedback(p,visual,radius,self._interaction,quiet=True)
        if self.hasFocus() and self._keyboard_focus and enabled:
            edge=g.QColor(t["accent"]);edge.setAlpha(170)
            p.setBrush(c.Qt.NoBrush);p.setPen(g.QPen(edge,1.,c.Qt.DotLine))
            p.drawRoundedRect(r.adjusted(1,1,-1,-1),radius,radius)
        # The style owns indicator and label; no text capture or distortion.
        mark=w.QStyleOptionButton(opt);mark.rect=indicator
        self.style().drawPrimitive(w.QStyle.PE_IndicatorCheckBox,mark,p,self)
        label_opt=w.QStyleOptionButton(opt)
        label_opt.rect=self.style().subElementRect(w.QStyle.SE_CheckBoxContents,opt,self)
        self.style().drawControl(w.QStyle.CE_CheckBoxLabel,label_opt,p,self)

    def paintEvent(self,event):
        from .material import backdrop_for
        opt=w.QStyleOptionButton();self.initStyleOption(opt)
        indicator=self.style().subElementRect(w.QStyle.SE_CheckBoxIndicator,opt,self)
        task=self.property("dqRole")=="task"
        backdrop=backdrop_for(self)
        custom=task and backdrop and backdrop.identifier.startswith("liquid-")
        if not custom:super().paintEvent(event)
        if not custom and not self.isEnabled():return
        p=g.QPainter(self);p.setRenderHint(g.QPainter.Antialiasing,True)
        p.setRenderHint(g.QPainter.SmoothPixmapTransform,True)
        if custom:self._task_material(p,opt,indicator)
        else:
            rect=c.QRectF(self.rect()).adjusted(2,2,-2,-2) if task else c.QRectF(indicator).adjusted(-1,-1,1,1)
            radius=min(8.,rect.height()/2) if task else 5.
            paint_feedback(p,rect,radius,self._interaction,quiet=True)
        # Native check mark appears immediately. Animate only the surrounding
        # reflection, never the tick, text, or hit rectangle.
        if self.isEnabled() and self._selection.running:
            pulse=math.sin(math.pi*max(0.,min(1.,self._selection.value)))
            ir=c.QRectF(indicator)
            halo=g.QRadialGradient(ir.center(),max(7.,ir.width()*.80))
            tint=g.QColor(theme_for(self)["accent"]);tint.setAlpha(int(56*pulse))
            halo.setColorAt(0,tint);tint.setAlpha(0);halo.setColorAt(1,tint)
            p.setPen(c.Qt.NoPen);p.setBrush(halo)
            outer=g.QPainterPath();outer.addEllipse(ir.adjusted(-3,-3,3,3))
            inner=g.QPainterPath();inner.addRoundedRect(ir,4,4)
            p.drawPath(outer.subtracted(inner))
        p.end()


class GlassCard(GlassSurface):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        role(self, "card")
        self.content = w.QVBoxLayout(self)
        self.content.setContentsMargins(16, 13, 16, 13)
        self.content.setSpacing(8)
        # Typography alone defines the group; no colored stripe or divider.
        self.content.addWidget(label(title, "heading", False))


def scroll_page():
    scroll = w.QScrollArea()
    scroll.setFrameShape(w.QFrame.NoFrame)
    scroll.setLineWidth(0)
    scroll.viewport().setProperty("dqViewport",True)
    scroll.viewport().setAutoFillBackground(False)
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(c.Qt.ScrollBarAlwaysOff)
    page = role(w.QWidget(), "page")
    layout = w.QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 3, 3)
    layout.setSpacing(8)
    scroll.setWidget(page)
    scroll._zgy_scroll_material=ScrollMaterialController(scroll)
    return scroll, layout


def paint_icon(p, icon, rect, color):
    """Small hand-drawn vector glyphs, no emoji/assets or font dependencies."""
    p.save()
    p.translate(rect.x(), rect.y())
    p.scale(rect.width()/24.0, rect.height()/24.0)
    p.setRenderHint(g.QPainter.Antialiasing, True)
    p.setPen(g.QPen(g.QColor(color), 1.65, c.Qt.SolidLine, c.Qt.RoundCap, c.Qt.RoundJoin))
    p.setBrush(c.Qt.NoBrush)
    L = lambda x1,y1,x2,y2: p.drawLine(c.QPointF(x1,y1),c.QPointF(x2,y2))
    R = lambda x,y,a,b: p.drawRoundedRect(c.QRectF(x,y,a,b),1.7,1.7)
    E = lambda x,y,a,b: p.drawEllipse(c.QRectF(x,y,a,b))
    if icon == "overview":
        for x,y in ((3,3),(13,3),(3,13),(13,13)): R(x,y,8,8)
    elif icon == "mesh":
        path=g.QPainterPath(c.QPointF(12,2.5));path.lineTo(21,7.5);path.lineTo(21,17);path.lineTo(12,22);path.lineTo(3,17);path.lineTo(3,7.5);path.closeSubpath()
        p.drawPath(path); L(3,7.5,12,12.5);L(21,7.5,12,12.5);L(12,12.5,12,22)
    elif icon == "hair":
        for shift in (0,4,8):
            path=g.QPainterPath(c.QPointF(5+shift,20));path.cubicTo(3+shift,13,17+shift,12,10+shift,3);p.drawPath(path)
    elif icon == "csv":
        R(3,4,18,16);L(3,9,21,9);L(3,14,21,14);L(9,4,9,20);L(15,4,15,20)
    elif icon == "reference":
        L(3,8,19,8);L(16,5,19,8);L(16,11,19,8);L(21,16,5,16);L(8,13,5,16);L(8,19,5,16)
    elif icon == "queue":
        for y in (5,12,19):
            E(3,y-1.5,3,3);L(9,y,21,y)
    elif icon == "result":
        R(5,3,14,18);L(8,8,16,8);L(8,12,16,12);L(8,16,12,16)
    else:
        R(4,4,16,16);L(8,12,16,12)
    p.restore()


class NavButton(w.QAbstractButton):
    """Native focus/check semantics; the shared track draws the moving lens."""
    def __init__(self, text, icon, parent=None):
        super().__init__(parent)
        self.setText(text);self.icon_name=icon
        self.expanded=False;self.mode=1
        self.setCheckable(True)
        self.setCursor(c.Qt.PointingHandCursor)
        self.setFocusPolicy(c.Qt.StrongFocus)
        self.setToolTip(text);self.setAccessibleName(text)
        self.setMouseTracking(True)
        self._keyboard_focus=False
        self._navigate=None;self._reveal=None
        self._interaction=InteractionState(self,self._feedback_changed)
        self._hover=self._interaction.hover;self._press=self._interaction.press
        self.toggled.connect(lambda _:self.update())
        self.setSizePolicy(w.QSizePolicy.Expanding,w.QSizePolicy.Fixed)

    def _feedback_changed(self):
        self.update()
        if self.isChecked() and self.parentWidget() is not None:self.parentWidget().update()

    def focusInEvent(self,event):
        self._keyboard_focus=event.reason()!=c.Qt.MouseFocusReason
        if self._keyboard_focus and self._reveal:self._reveal()
        self.update();super().focusInEvent(event)

    def focusOutEvent(self,event):
        self._keyboard_focus=False;self.update();super().focusOutEvent(event)

    def mousePressEvent(self,event):
        self._keyboard_focus=False
        super().mousePressEvent(event)

    def keyPressEvent(self,event):
        if self._navigate and event.key() in (c.Qt.Key_Left,c.Qt.Key_Right,c.Qt.Key_Up,c.Qt.Key_Down,c.Qt.Key_Home,c.Qt.Key_End):
            self._navigate(event.key());event.accept();return
        super().keyPressEvent(event)

    def set_mode(self,mode):
        self.mode=mode;self.expanded=mode==2
        self.setMinimumWidth(34 if mode==0 else 38)
        self.setFixedHeight(40 if mode==2 else 44)
        self.updateGeometry();self.update()

    def set_expanded(self,expanded):self.set_mode(2 if expanded else 1)

    def sizeHint(self):
        return c.QSize(102 if self.expanded else 42,40 if self.expanded else 44)

    def minimumSizeHint(self):
        return c.QSize(34 if self.mode==0 else 38,40 if self.expanded else 44)

    def paintEvent(self,event):
        t=theme_for(self)
        p=g.QPainter(self);p.setRenderHint(g.QPainter.Antialiasing,True)
        active=self.isChecked()
        r=c.QRectF(self.rect()).adjusted(1.5,1.5,-1.5,-1.5)
        if self._hover.value>0 and not active:
            fill=g.QColor(t["accent"]);fill.setAlphaF(.08*max(0.,min(1.,self._hover.value)))
            p.setBrush(fill);p.setPen(c.Qt.NoPen);p.drawRoundedRect(r,10,10)
        paint_feedback(p,surface_rect(r,self._interaction),10,self._interaction,quiet=False)
        if self.hasFocus() and self._keyboard_focus:
            p.setBrush(c.Qt.NoBrush);edge=g.QColor(t["accent"]);edge.setAlphaF(.80)
            p.setPen(g.QPen(edge,1.2));p.drawRoundedRect(r.adjusted(1,1,-1,-1),9,9)
        color=t["text"] if active else blend(t["muted"],t["text"],.30*self._hover.value)
        if not self.isEnabled():color=t["disabled"]
        if self.expanded:
            paint_icon(p,self.icon_name,c.QRectF(12,(self.height()-19)/2,19,19),color)
            text_rect=c.QRectF(40,0,max(1,self.width()-44),self.height())
            align=c.Qt.AlignLeft|c.Qt.AlignVCenter
        else:
            size=17 if self.mode==0 else 20
            paint_icon(p,self.icon_name,c.QRectF((self.width()-size)/2,4,size,size),color)
            text_rect=c.QRectF(1,23,max(1,self.width()-2),18)
            align=c.Qt.AlignHCenter|c.Qt.AlignVCenter
        font=g.QFont(self.font());font.setPixelSize(13 if self.expanded else 10);font.setBold(active)
        p.setFont(font);p.setPen(g.QColor(color))
        p.drawText(text_rect,align,g.QFontMetrics(font).elidedText(self.text(),c.Qt.ElideRight,int(text_rect.width())))
        p.end()


class NavigationTrack(w.QWidget):
    """Single cached lens, retargetable rect interpolation behind native tabs."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setProperty("dqRole","block")
        self.setAutoFillBackground(False)
        self.buttons=[];self._caches=[];self.index=-1;self.horizontal=False
        self._from=c.QRectF();self._to=c.QRectF()
        self._motion=MotionValue(self,1.,lambda _:self.update())
        self._motion._anim.setEasingCurve(c.QEasingCurve.OutCubic)

    def add(self,button):
        from .liquid import LensCache
        self.buttons.append(button);self._caches.append(LensCache(self))

    def bounds(self,index):
        if not 0<=index<len(self.buttons):return c.QRectF()
        return c.QRectF(self.buttons[index].geometry()).adjusted(1.5,1.5,-1.5,-1.5)

    def indicatorRect(self):
        if self._to.isEmpty():return c.QRectF()
        t=max(0.,min(1.,self._motion.value))
        a,b=self._from,self._to
        rect=c.QRectF(a.x()+(b.x()-a.x())*t,a.y()+(b.y()-a.y())*t,
                      a.width()+(b.width()-a.width())*t,a.height()+(b.height()-a.height())*t)
        if self._motion.running:
            elastic=3.6*4*t*(1-t)
            if self.horizontal:rect.adjust(-elastic/2,.5*elastic/4,elastic/2,-.5*elastic/4)
            else:rect.adjust(.5*elastic/4,-elastic/2,-.5*elastic/4,elastic/2)
        if 0<=self.index<len(self.buttons):
            interaction=self.buttons[self.index]._interaction
            # Geometry remains exact at idle, and only the selected lens compresses.
            press=max(0.,min(1.,interaction.press.value))
            if press>0:
                dx=min(1.8,rect.width()*.035)*press
                rect.adjust(dx,1.0*press,-dx,-.65*press)
        return rect

    def select(self,index,animate=True):
        if not 0<=index<len(self.buttons):return
        target=self.bounds(index);previous=self.indicatorRect()
        changed=index!=self.index
        self.index=index
        self._from=previous if not previous.isEmpty() else target
        self._to=target
        if changed and animate and not previous.isEmpty() and previous!=target:
            self._motion.to(0.,immediate=True);self._motion.to(1.,270)
        else:
            self._from=target;self._motion.to(1.,immediate=True)
        self.update()

    def resetGeometry(self):
        if self.index>=0:self.select(self.index,False)

    def hideEvent(self,event):
        for cache in self._caches:cache.clear()
        self._motion.settle()
        super().hideEvent(event)

    def paintEvent(self,event):
        if self.index<0:return
        target=self.bounds(self.index)
        if target!=self._to:self.resetGeometry()
        if target.isEmpty():return
        t=theme_for(self);p=g.QPainter(self)
        p.setRenderHint(g.QPainter.Antialiasing,True);p.setRenderHint(g.QPainter.SmoothPixmapTransform,True)
        # Pre-bake visible endpoints whenever the layout/material changes.
        # Moving the single selected sample never recomputes optics per animation tick.
        viewport=self.visibleRegion().boundingRect()
        selected=None
        for i,cache in enumerate(self._caches):
            b=self.bounds(i)
            if b.isEmpty() or (i!=self.index and not b.intersects(c.QRectF(viewport))):continue
            radius=min(13.,b.width()/2,b.height()/2)
            sample=cache.sample(b,radius,readable=False)
            if i==self.index:selected=sample
        r=self.indicatorRect();radius=min(13.,r.width()/2,r.height()/2)
        if selected is not None:
            p.drawPixmap(r,selected,c.QRectF(selected.rect()))
            tint=g.QColor(t["accent"]);tint.setAlpha(43)
        else:
            tint=g.QColor(t["selected"]);tint.setAlpha(228 if is_liquid(self) else 255)
        p.setPen(c.Qt.NoPen);p.setBrush(tint);p.drawRoundedRect(r,radius,radius)
        if selected is None and is_liquid(self):
            light=g.QColor(t["accent"]);light.setAlpha(36)
            sheen=g.QLinearGradient(r.topLeft(),r.bottomLeft());sheen.setColorAt(0,light);light.setAlpha(0);sheen.setColorAt(1,light)
            p.setBrush(sheen);p.drawRoundedRect(r,radius,radius)
        p.end()


class PageCue(w.QWidget):
    """A small top-edge light cue, never a full-page dark matte.

    The native stack stays visible at full contrast on every frame. Only the
    local highlight and the rail's selected lens animate.
    """
    def __init__(self,parent):
        super().__init__(parent)
        self.setAttribute(c.Qt.WA_TransparentForMouseEvents,True)
        self.setProperty("dqRole","pageCue")
        self.setAutoFillBackground(False)
        self.setFocusPolicy(c.Qt.NoFocus)
        self._motion=MotionValue(self,0.,lambda _:self.update())
        self._motion.settled.connect(self._finish)
        parent.installEventFilter(self)
        self._fit();self.hide()

    def _fit(self):
        parent=self.parentWidget()
        self.setGeometry(0,0,parent.width(),min(28,parent.height()))

    def eventFilter(self,watched,event):
        if watched is self.parentWidget() and event.type()==c.QEvent.Resize:
            self._fit()
        return False

    def _finish(self,target):
        if target<=0:self.hide()

    def play(self):
        if (not is_liquid(self) or not self.parentWidget().isVisible() or motion_scale(self)==0
                or active_motion_count(self)>3):
            self._motion.to(0.,immediate=True);return
        self._fit()
        self.show();self.raise_()
        self._motion.to(.08,immediate=True)
        self._motion.to(0.,180)

    def paintEvent(self,event):
        if self._motion.value<=0:return
        p=g.QPainter(self)
        # A neutral light veil only at the top edge. Never paint over the
        # side/bottom gutters or darken the newly selected page.
        color=g.QColor("#FFFFFF");color.setAlphaF(self._motion.value)
        clear=g.QColor(color);clear.setAlpha(0)
        grad=g.QLinearGradient(0,0,0,max(1,self.height()))
        grad.setColorAt(0,color);grad.setColorAt(1,clear)
        p.fillRect(self.rect(),grad);p.end()


class SidebarPages(w.QWidget):
    """Stable stacked pages: wide sidebar, compact rail, narrow visible tabs."""
    currentChanged=c.Signal(int)

    def __init__(self,parent=None):
        super().__init__(parent)
        self._names=[];self._buttons=[];self._mode=None
        self._body=w.QBoxLayout(w.QBoxLayout.LeftToRight,self)
        self._body.setContentsMargins(0,0,0,0);self._body.setSpacing(10)
        self.rail=role(GlassSurface(radius=17),"sidebar")
        self.rail_layout=w.QVBoxLayout(self.rail)
        self.rail_layout.setContentsMargins(7,12,7,10);self.rail_layout.setSpacing(5)
        self.rail_heading=label("工作台","muted",False)
        self.rail_heading.setAlignment(c.Qt.AlignCenter);self.rail_layout.addWidget(self.rail_heading)
        self.rail_scroll=w.QScrollArea()
        self.rail_scroll.setFrameShape(w.QFrame.NoFrame);self.rail_scroll.setLineWidth(0)
        self.rail_scroll.viewport().setProperty("dqViewport",True)
        self.rail_scroll.viewport().setAutoFillBackground(False)
        self.rail_scroll.setWidgetResizable(True)
        self.rail_scroll.setHorizontalScrollBarPolicy(c.Qt.ScrollBarAlwaysOff)
        self.rail_scroll.setVerticalScrollBarPolicy(c.Qt.ScrollBarAsNeeded)
        self.rail_scroll.setSizePolicy(w.QSizePolicy.Ignored,w.QSizePolicy.Ignored)
        self.nav_host=NavigationTrack()
        self.nav_layout=w.QBoxLayout(w.QBoxLayout.TopToBottom,self.nav_host)
        self.nav_layout.setContentsMargins(0,0,0,0);self.nav_layout.setSpacing(5)
        self.nav_layout.addStretch(1)
        self.rail_scroll.setWidget(self.nav_host);self.rail_layout.addWidget(self.rail_scroll,1)
        self.rail_scroll.viewport().installEventFilter(self)
        self.rail_scroll.horizontalScrollBar().valueChanged.connect(lambda _:self.nav_host.update())
        self.rail_scroll.verticalScrollBar().valueChanged.connect(lambda _:self.nav_host.update())
        self.brand=label("ZGY  /  UI","subtitle",False);self.brand.setAlignment(c.Qt.AlignCenter)
        self.rail_layout.addWidget(self.brand)
        self._body.addWidget(self.rail)
        self.stack=w.QStackedWidget()
        self.stack.setFrameShape(w.QFrame.NoFrame);self.stack.setLineWidth(0)
        self.stack.setProperty("dqRole","pageStack")
        self.stack.setAutoFillBackground(False)
        self.stack.setSizePolicy(w.QSizePolicy.Expanding,w.QSizePolicy.Expanding)
        self.stack.currentChanged.connect(self._selection)
        self._body.addWidget(self.stack,1)
        self.page_cue=PageCue(self.stack)
        self.group=w.QButtonGroup(self);self.group.setExclusive(True)
        self._layout_idle=c.QTimer(self);self._layout_idle.setSingleShot(True);self._layout_idle.timeout.connect(self._layout_ready)
        self._set_mode(1)

    def eventFilter(self,watched,event):
        if watched is self.rail_scroll.viewport() and self._mode==0 and event.type()==c.QEvent.Wheel:
            delta=event.pixelDelta().x() or event.pixelDelta().y() or event.angleDelta().x() or event.angleDelta().y()
            bar=self.rail_scroll.horizontalScrollBar()
            if delta and bar.maximum()>0:bar.setValue(bar.value()-delta);event.accept();return True
        return super().eventFilter(watched,event)

    def addTab(self,widget,name,icon="overview"):
        index=len(self._names);self._names.append(name)
        b=NavButton(name,icon);self.group.addButton(b,index)
        b.clicked.connect(lambda checked=False,i=index:self.setCurrentIndex(i))
        b._navigate=lambda key,i=index:self._key_move(i,key)
        b._reveal=lambda i=index:self._reveal(i)
        self.nav_layout.insertWidget(self.nav_layout.count()-1,b,1 if self._mode==0 else 0)
        self._buttons.append(b);self.nav_host.add(b);b.set_mode(self._mode)
        self.stack.addWidget(widget)
        self._update_track_minimum()
        self._selection(self.stack.currentIndex(),emit=False)
        self._schedule_layout()
        return index

    def _key_move(self,index,key):
        if not self._buttons:return
        count=len(self._buttons)
        dest=0 if key==c.Qt.Key_Home else count-1 if key==c.Qt.Key_End else (index+(-1 if key in (c.Qt.Key_Left,c.Qt.Key_Up) else 1))%count
        direction=-1 if key in (c.Qt.Key_Left,c.Qt.Key_Up,c.Qt.Key_End) else 1
        for _ in range(count):
            if self._buttons[dest].isEnabled():break
            dest=(dest+direction)%count
        else:return
        self.setCurrentIndex(dest);self._buttons[dest].setFocus(c.Qt.TabFocusReason)

    def _reveal(self,index):
        if 0<=index<len(self._buttons):
            self.rail_scroll.ensureWidgetVisible(self._buttons[index],2,2)

    def _selection(self,index,emit=True):
        if 0<=index<len(self._buttons):
            self._buttons[index].setChecked(True)
            self._reveal(index)
            self.nav_host.select(index,emit)
            if emit:self.page_cue.play();self.currentChanged.emit(index)

    def _schedule_layout(self):
        if not self._layout_idle.isActive():self._layout_idle.start(0)

    def _layout_ready(self):
        self.nav_layout.activate()
        self._reveal(self.currentIndex());self.nav_host.resetGeometry()

    def _update_track_minimum(self):
        narrow=self._mode==0
        self.nav_host.setMinimumWidth(len(self._buttons)*34+max(0,len(self._buttons)-1)*2 if narrow else 0)
        self.nav_host.setMinimumHeight(44 if narrow else 0)

    def _set_mode(self,mode):
        if mode==self._mode:return
        self._mode=mode;narrow=mode==0
        self._body.setDirection(w.QBoxLayout.TopToBottom if narrow else w.QBoxLayout.LeftToRight)
        self._body.setSpacing(7 if narrow else 13)
        self.rail.setMinimumSize(0,0);self.rail.setMaximumSize(16777215,16777215)
        if narrow:
            self.rail.setFixedHeight(58)
            self.rail_layout.setContentsMargins(4,3,4,3)
        else:
            self.rail.setFixedWidth(124 if mode==2 else 56)
            self.rail_layout.setContentsMargins(7,12,7,10)
        self.rail_heading.setVisible(mode==2);self.brand.setVisible(mode==2)
        self.rail_scroll.setHorizontalScrollBarPolicy(c.Qt.ScrollBarAsNeeded if narrow else c.Qt.ScrollBarAlwaysOff)
        self.rail_scroll.setVerticalScrollBarPolicy(c.Qt.ScrollBarAlwaysOff if narrow else c.Qt.ScrollBarAsNeeded)
        self.nav_layout.setDirection(w.QBoxLayout.LeftToRight if narrow else w.QBoxLayout.TopToBottom)
        self.nav_layout.setSpacing(2 if narrow else 5);self.nav_host.horizontal=narrow
        for i,b in enumerate(self._buttons):b.set_mode(mode);self.nav_layout.setStretch(i,1 if narrow else 0)
        self.nav_layout.setStretch(len(self._buttons),0 if narrow else 1)
        self._update_track_minimum();self._schedule_layout()

    def resizeEvent(self,event):
        width=event.size().width()
        self._set_mode(0 if width<418 else 2 if width>=660 else 1)
        self._schedule_layout()
        super().resizeEvent(event)

    def count(self):return self.stack.count()
    def widget(self,index):return self.stack.widget(index)
    def tabText(self,index):return self._names[index] if 0<=index<len(self._names) else ""
    def currentIndex(self):return self.stack.currentIndex()
    def setCurrentIndex(self,index):self.stack.setCurrentIndex(index)
