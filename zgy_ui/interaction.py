# -*- coding: utf-8 -*-
"""Small, app-scoped optical feedback. Geometry and hit targets never move."""
from .qt import QtCore as c,QtGui as g,QtWidgets as w
from .motion import MotionValue
from .theme import theme_for,is_liquid


def _clamp(value):
    return max(0.,min(1.,float(value)))


class InteractionState(c.QObject):
    """Native input remains authoritative; two bounded presentation scalars."""
    def __init__(self,widget,changed=None):
        super().__init__(widget)
        self.widget=widget;self.point=c.QPointF(widget.rect().center())
        self._changed=changed or widget.update
        self.hover=MotionValue(widget,0.,lambda _:self._changed())
        self.press=MotionValue(widget,0.,lambda _:self._changed())
        self.press._anim.setEasingCurve(c.QEasingCurve.OutCubic)
        widget.setMouseTracking(True)
        widget.installEventFilter(self)
        if isinstance(widget,w.QAbstractButton):
            widget.pressed.connect(self.down);widget.released.connect(self.up)

    def down(self):
        if self.widget.isEnabled():
            self.press._anim.setEasingCurve(c.QEasingCurve.OutCubic)
            self.press.to(1.,95)

    def up(self):
        self.press._anim.setEasingCurve(c.QEasingCurve.OutBack)
        self.press.to(0.,190)

    def reset(self):
        self.hover.to(0.,immediate=True);self.press.to(0.,immediate=True)
        self.point=c.QPointF(self.widget.rect().center())

    def _point(self,event):
        if hasattr(event,"position"):point=event.position()
        elif hasattr(event,"pos"):point=c.QPointF(event.pos())
        else:return
        if (point-self.point).manhattanLength()>=.7:
            self.point=c.QPointF(point)
            if self.widget.isEnabled():self._changed()

    def eventFilter(self,watched,event):
        if watched is not self.widget:return False
        t=event.type()
        if t==c.QEvent.Enter and watched.isEnabled():
            self.point=c.QPointF(watched.rect().center());self._point(event)
            self.hover.to(1.,145)
        elif t==c.QEvent.MouseMove and watched.isEnabled():
            self._point(event)
            if self.hover.target==0.:self.hover.to(1.,145)
        elif t==c.QEvent.MouseButtonPress and event.button()==c.Qt.LeftButton:
            self._point(event)
            if not isinstance(watched,w.QAbstractButton):self.down()
        elif t==c.QEvent.MouseButtonRelease and event.button()==c.Qt.LeftButton:
            if not isinstance(watched,w.QAbstractButton):self.up()
        elif t==c.QEvent.Leave:
            self.hover.to(0.,175);self.up()
        elif t==c.QEvent.Hide or t==c.QEvent.WindowDeactivate or (t==c.QEvent.EnabledChange and not watched.isEnabled()):
            self.reset()
        return False


def surface_rect(rect,feedback):
    """Presentation-only 1–2 logical-pixel lift/compression, no layout changes."""
    press=_clamp(feedback.press.value)
    hover=_clamp(feedback.hover.value)*(1.-press)
    r=c.QRectF(rect)
    dx=min(2.0,r.width()*.019)*press
    dy=min(1.5,r.height()*.038)*press
    r.adjust(dx,dy,-dx,-dy)
    # OutBack may briefly cross zero on release. Preserve a tiny rebound
    # in translation instead of clipping it into a dead stop.
    rebound=max(0.,min(.12,-feedback.press.value))
    r.translate(0.,.85*press-.55*hover-1.6*rebound)
    return r


def paint_feedback(painter,rect,radius,feedback,primary=False,quiet=False,point=None):
    """A local moving highlight and inner pressure shading, clipped to glass."""
    if not feedback.widget.isEnabled():return
    hover=_clamp(feedback.hover.value);press=_clamp(feedback.press.value)
    if hover<=.001 and press<=.001:return
    r=c.QRectF(rect)
    if r.width()<2 or r.height()<2:return
    radius=max(1.,min(float(radius),r.width()/2,r.height()/2))
    point=feedback.point if point is None else point
    point=point if r.contains(point) else r.center()
    if not is_liquid(feedback.widget):
        # Flat themes retain responsive semantic feedback without optical glints.
        painter.save();painter.setPen(c.Qt.NoPen)
        shade=g.QColor(theme_for(feedback.widget)["accent"]);shade.setAlpha(int(13*hover+18*press))
        painter.setBrush(shade);painter.drawRoundedRect(r,radius,radius);painter.restore();return
    # The light follows local pointer motion, not a captured frame or desktop.
    p=c.QPointF(max(r.left(),min(r.right(),point.x())),max(r.top(),min(r.bottom(),point.y())))
    path=g.QPainterPath();path.addRoundedRect(r,radius,radius)
    painter.save();painter.setClipPath(path,c.Qt.IntersectClip)
    falloff=max(14.,min(r.width()*.58,r.height()*1.9))
    tokens=theme_for(feedback.widget)
    light_theme=g.QColor(tokens["canvas"]).lightnessF()>.55
    # A broad, soft glow and a smaller focal reflection move together.
    # Light themes need less white; a tiny cool shadow defines the pressure.
    glint=g.QRadialGradient(p,falloff)
    peak=(18 if primary else 32)*hover+9*press
    peak*=.72 if light_theme else 1.
    if quiet:peak*=.65
    light=g.QColor(235,248,255,int(min(52,peak)))
    glint.setColorAt(0,light);light.setAlpha(int(light.alpha()*.30));glint.setColorAt(.48,light)
    light.setAlpha(0);glint.setColorAt(1,light)
    painter.fillRect(r,glint)
    focal=g.QRadialGradient(p,max(8.,falloff*.38))
    bright=g.QColor(255,255,255,int((14 if primary else 20)*hover*(.65 if quiet else 1.)))
    focal.setColorAt(0,bright);bright.setAlpha(0);focal.setColorAt(1,bright)
    painter.fillRect(r,focal)
    if press>.001:
        shade=g.QLinearGradient(r.left(),r.top(),r.left(),r.bottom())
        darkness=g.QColor(0,8,16,int((18 if primary else 25)*press))
        shade.setColorAt(0,darkness);darkness.setAlpha(0);shade.setColorAt(.56,darkness)
        darkness.setAlpha(int(8*press));shade.setColorAt(1,darkness)
        painter.fillRect(r,shade)
    # Bright only in the immediate pointer neighborhood. A real edge glint,
    # not an always-on or glowing uniform outline.
    rim=g.QRadialGradient(p,max(14.,falloff*.85))
    edge=g.QColor(236,249,255,int((72 if not quiet else 42)*hover+24*press))
    rim.setColorAt(0,edge);edge.setAlpha(0);rim.setColorAt(1,edge)
    painter.setPen(g.QPen(g.QBrush(rim),1.0));painter.setBrush(c.Qt.NoBrush)
    painter.drawRoundedRect(r.adjusted(.6,.6,-.6,-.6),max(1.,radius-.6),max(1.,radius-.6))
    painter.restore()
