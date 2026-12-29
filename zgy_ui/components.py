# -*- coding: utf-8 -*-
"""Opt-in animated components. Existing standard Qt controls remain compatible."""
from .qt import QtCore as c, QtGui as g, QtWidgets as w
from .theme import theme_for
from .motion import MotionValue,blend,motion_scale
from .widgets import role, label, button, MotionButton
from .material import GlassSurface


class AnimatedSwitch(w.QCheckBox):
    """Accessible checkbox semantics with an animated slide indicator."""
    def __init__(self,text="",parent=None):
        super().__init__(text,parent)
        self.setCursor(c.Qt.PointingHandCursor)
        self._thumb=MotionValue(self,float(self.isChecked()),lambda _:self.update())
        self.toggled.connect(lambda checked:self._thumb.to(float(checked),"selection"))

    def sizeHint(self):
        base=super().sizeHint()
        width=g.QFontMetrics(self.font()).horizontalAdvance(self.text())+54
        return c.QSize(max(width,base.width()),max(27,base.height()))

    def hitButton(self,pos):
        return self.rect().contains(pos)

    def paintEvent(self,event):
        t=theme_for(self);p=g.QPainter(self);p.setRenderHint(g.QPainter.Antialiasing,True)
        track=c.QRectF(2,(self.height()-20)/2,38,20)
        pos=self._thumb.value
        color=blend(t["input"],t["accent"],pos)
        border=blend(t["border"],t["accent"],pos)
        if not self.isEnabled():color=g.QColor(t["surface"]);border=g.QColor(t["border"])
        p.setPen(c.Qt.NoPen);p.setBrush(color);p.drawRoundedRect(track,10,10)
        knob=blend(t["muted"],t["accent_text"],pos)
        if not self.isEnabled():knob=g.QColor(t["disabled"])
        p.setPen(c.Qt.NoPen);p.setBrush(knob)
        p.drawEllipse(c.QRectF(track.left()+3+18*pos,track.top()+3,14,14))
        if self.hasFocus():
            p.setBrush(c.Qt.NoBrush);p.setPen(g.QPen(g.QColor(t["accent"]),1))
            p.drawRoundedRect(track.adjusted(-1,-1,1,1),11,11)
        p.setFont(self.font());p.setPen(g.QColor(t["text"] if self.isEnabled() else t["disabled"]))
        p.drawText(c.QRectF(47,0,max(1,self.width()-47),self.height()),c.Qt.AlignVCenter|c.Qt.AlignLeft,
            g.QFontMetrics(self.font()).elidedText(self.text(),c.Qt.ElideRight,max(0,self.width()-47)))
        p.end()


class AnimatedProgressBar(w.QProgressBar):
    """Only the painted fill eases; value(), signals and text are always real."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self._visual=MotionValue(self,float(self.minimum()),lambda _:self.update())
        self.valueChanged.connect(self._on_value)

    def _on_value(self,value):
        if self.maximum()<=self.minimum():
            self._visual.to(float(self.minimum()),immediate=True);return
        # New jobs/reset and completion snap. Interpolation never overstates completion.
        immediate=value<=self._visual.value or value==self.maximum()
        self._visual.to(float(max(self.minimum(),value)),"progress",immediate=immediate)

    def setRange(self,minimum,maximum):
        super().setRange(minimum,maximum)
        if hasattr(self,"_visual"):
            self._visual.to(float(max(self.minimum(),self.value())),immediate=True)

    def paintEvent(self,event):
        opt=w.QStyleOptionProgressBar()
        self.initStyleOption(opt)
        if self.minimum()==self.maximum()==0 and motion_scale(self)==0:
            opt.minimum=0;opt.maximum=100;opt.progress=30
            opt.text="处理中" if self.isTextVisible() else ""
        elif self.maximum()>self.minimum():
            opt.progress=min(self.value(),max(self.minimum(),round(self._visual.value)))
        p=g.QPainter(self)
        # Keep the text readable over both the dark track and light fill.
        if self.orientation()==c.Qt.Horizontal and opt.textVisible and opt.text:
            text=opt.text;opt.textVisible=False
            self.style().drawControl(w.QStyle.CE_ProgressBar,opt,p,self)
            t=theme_for(self)
            p.setPen(g.QColor(t["text"]))
            p.drawText(opt.rect,c.Qt.AlignCenter,text)
            if opt.maximum>opt.minimum:
                fraction=max(0.,min(1.,(opt.progress-opt.minimum)/(opt.maximum-opt.minimum)))
                inner=self.style().subElementRect(w.QStyle.SE_ProgressBarContents,opt,self)
                filled=c.QRectF(inner)
                width=filled.width()*fraction
                right=(opt.direction==c.Qt.RightToLeft) != self.invertedAppearance()
                if right:filled.setLeft(filled.right()-width)
                else:filled.setWidth(width)
                p.setClipRect(filled)
                p.setPen(g.QColor(t["accent_text"]))
                p.drawText(opt.rect,c.Qt.AlignCenter,text)
        else:
            self.style().drawControl(w.QStyle.CE_ProgressBar,opt,p,self)
        p.end()


class DisclosureButton(MotionButton):
    def __init__(self,text,parent=None):
        super().__init__(text,parent);role(self,"disclosure");self.setCheckable(True)
        self._angle=MotionValue(self,0.,lambda _:self.update())
        self.toggled.connect(lambda checked:self._angle.to(90. if checked else 0.,"selection"))

    def paintEvent(self,event):
        super().paintEvent(event)
        t=theme_for(self);p=g.QPainter(self)
        p.setRenderHint(g.QPainter.Antialiasing,True)
        p.translate(self.width()-15,self.height()/2)
        p.rotate(self._angle.value)
        p.setPen(g.QPen(g.QColor(t["muted"]),1.7,c.Qt.SolidLine,c.Qt.RoundCap,c.Qt.RoundJoin))
        path=g.QPainterPath(c.QPointF(-2.5,-4.));path.lineTo(2.5,0);path.lineTo(-2.5,4.)
        p.drawPath(path);p.end()


class CollapsiblePanel(GlassSurface):
    """Stable content widget; a short clipped height transition for small forms."""
    expandedChanged=c.Signal(bool)

    def __init__(self,title,content=None,parent=None,expanded=True):
        super().__init__(parent);role(self,"card")
        self._expanded=bool(expanded)
        outer=w.QVBoxLayout(self);outer.setContentsMargins(14,11,14,11);outer.setSpacing(7)
        self.header=DisclosureButton(title)
        self.header.clicked.connect(lambda checked=False:self.setExpanded(bool(checked)))
        self.header.setAccessibleName(title);self._title=title
        outer.addWidget(self.header)
        self.clip=w.QWidget()
        self.clip.setMinimumHeight(0)
        self.clip_layout=w.QVBoxLayout(self.clip);self.clip_layout.setContentsMargins(0,0,0,0)
        self.clip_layout.setSizeConstraint(w.QLayout.SetNoConstraint)
        self.content=content if content is not None else w.QWidget()
        self.clip_layout.addWidget(self.content)
        outer.addWidget(self.clip)
        initial=max(0,self.content.sizeHint().height()) if self._expanded else 0
        self._height=MotionValue(self,initial,self._apply_height)
        self._height.settled.connect(self._finish)
        self._sync_header()
        self.clip.setVisible(self._expanded)
        if not self._expanded:self.clip.setMaximumHeight(0)

    def _sync_header(self):
        self.header.setText(self._title)
        self.header.setChecked(self._expanded)

    def _apply_height(self,value):
        self.clip.setMaximumHeight(max(0,round(value)))

    def _finish(self,_):
        if self._expanded:
            self.clip.setMaximumHeight(16777215)
        else:
            self.clip.setMaximumHeight(0);self.clip.hide()

    def isExpanded(self):return self._expanded

    def toggle(self):self.setExpanded(not self._expanded)

    def setExpanded(self,expanded):
        expanded=bool(expanded)
        if expanded==self._expanded:
            self._sync_header();return
        # Collapse starts at the actual laid-out height, not a stale size hint.
        current=self.clip.height() if self.clip.isVisible() else 0
        self._height.to(float(max(0,current)),immediate=True)
        self._expanded=expanded
        self._sync_header()
        self.clip.setMaximumHeight(max(0,current))
        if expanded:
            self.clip.show()
        target=max(self.content.minimumSizeHint().height(),self.content.sizeHint().height(),1) if expanded else 0
        self._height.to(float(target),"panel")
        self.expandedChanged.emit(expanded)


class ToastBar(w.QFrame):
    """Small inline transient notification, not a global or modal popup."""
    def __init__(self,parent=None):
        super().__init__(parent);role(self,"toast")
        row=w.QHBoxLayout(self);row.setContentsMargins(10,5,8,5);row.setSpacing(6)
        self.message=label("","preview")
        row.addWidget(self.message,1)
        row.addWidget(button("关闭",self.dismiss,"ghost"))
        self._effect=w.QGraphicsOpacityEffect(self);self._effect.setOpacity(0.);self.setGraphicsEffect(self._effect)
        effect=self._effect
        self._opacity=MotionValue(self,0.,effect.setOpacity)
        self._opacity.settled.connect(self._finish)
        self._timer=c.QTimer(self);self._timer.setSingleShot(True);self._timer.timeout.connect(self.dismiss)
        self.hide()

    def show_message(self,text,timeout_ms=2200,tone="info"):
        self._timer.stop()
        self.message.setText(str(text))
        tone=tone if tone in ("info","success","warning","danger") else "info"
        if self.property("dqTone")!=tone:
            self.setProperty("dqTone",tone)
            self.style().unpolish(self);self.style().polish(self)
        self._effect.setEnabled(True)
        self.show()
        self._opacity.to(1.,"toast")
        if self.isVisible() and timeout_ms>0:self._timer.start(int(timeout_ms))

    def dismiss(self):
        self._timer.stop()
        self._effect.setEnabled(True)
        self._opacity.to(0.,"toast")

    def _finish(self,target):
        if target<=0:self.hide()
        self._effect.setEnabled(False)

    def hideEvent(self,event):
        self._timer.stop()
        if self._opacity.target!=0:self._opacity.to(0.,immediate=True)
        super().hideEvent(event)
