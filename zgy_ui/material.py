# -*- coding: utf-8 -*-
"""Cached, coordinate-aligned frosted material — not a desktop capture.

A single procedural backdrop belongs to each tool root. Blur is baked from a
small image only when the theme/size changes. Glass panels sample that same
blurred image; they never blur the window or allocate a full-size offscreen
buffer per frame. No QGraphicsBlurEffect, native acrylic or host screenshot.
"""
import random
from .qt import QtCore as c, QtGui as g, QtWidgets as w

# The light field is intentionally restrained. Contrasting broad light pools
# make the frosted material perceptible without displaying stripes behind text.
ENVIRONMENTS={
    "daiqing-dark": {
        "base":"#081520","edge":"#050C15",
        "lights":((.10,.10,.66,"#397F98",.70),(.88,.18,.60,"#596D9A",.46),
                  (.78,.90,.52,"#1C8090",.58),(.33,.67,.33,"#274D67",.32)),
        "tint":(39,68,83,34),"frost":(192,228,244,43),"rim":(202,235,249,78),
        "shadow":(0,6,12,55),"grain":.021,
    },
    "daiqing-light": {
        "base":"#DBE8EF","edge":"#EEF4F8",
        "lights":((.17,.04,.77,"#91BBDB",.80),(.90,.29,.68,"#8CC8CC",.61),
                  (.72,.98,.72,"#B7BEDC",.65),(.05,.78,.63,"#B1DCE5",.63)),
        "tint":(247,252,255,69),"frost":(255,255,255,115),"rim":(255,255,255,195),
        "shadow":(38,71,91,35),"grain":.019,
    },
    "heritage": {
        "base":"#141E29","edge":"#0C131B",
        "lights":((.14,.10,.68,"#435C73",.62),(.91,.26,.53,"#83714B",.27),
                  (.81,.94,.60,"#4A6460",.42),(.26,.66,.64,"#354554",.34)),
        "tint":(65,69,77,33),"frost":(242,232,213,34),"rim":(242,232,213,69),
        "shadow":(0,4,9,53),"grain":.020,
    },
}


ENVIRONMENTS["liquid-dark"] = dict(ENVIRONMENTS["daiqing-dark"],
    base="#101A29",edge="#141E30",
    lights=((.12,.14,.66,"#426F87",.59),(.90,.14,.68,"#59648D",.40),
            (.73,.95,.63,"#327B80",.40),(.31,.70,.46,"#385774",.34)),
    tint=(27,44,61,100),frost=(206,235,250,52),rim=(222,245,255,50),
    shadow=(0,8,18,69))
ENVIRONMENTS["liquid-light"] = dict(ENVIRONMENTS["daiqing-light"],
    base="#E4EDF3",edge="#E8EDF4",
    lights=((.15,.06,.72,"#A0C2D9",.65),(.88,.16,.63,"#B7B1D5",.46),
            (.77,.94,.71,"#A0D1D0",.56),(.09,.76,.66,"#CBE8EB",.53)),
    tint=(249,253,255,102),frost=(255,255,255,112),rim=(255,255,255,183),
    shadow=(38,64,86,42))


def environment(name):
    return ENVIRONMENTS.get(name,ENVIRONMENTS["daiqing-dark"]) if isinstance(name,str) else ENVIRONMENTS["daiqing-dark"]


def _alpha(color,a):
    color=g.QColor(color);color.setAlphaF(max(0.,min(1.,a)));return color


def _grain_pixmap():
    size=48;im=g.QImage(size,size,g.QImage.Format_ARGB32)
    rnd=random.Random(712)
    for y in range(size):
        for x in range(size):
            # Fixed, high-frequency grain; no glitter or per-frame generation.
            v=rnd.randrange(0,256)
            im.setPixelColor(x,y,g.QColor(v,v,v,rnd.randrange(75,170)))
    return g.QPixmap.fromImage(im)


class MaterialBackdrop(w.QWidget):
    """Passive underlay; one cache per root, no timers and no input handling."""
    def __init__(self,root):
        super().__init__(root)
        self.root=root
        self.identifier="daiqing-dark"
        self.background=None;self.blurred=None
        self._key=None;self.build_count=0
        self._grain=None
        self._content_image=None
        self._optical_source=None
        self.optical_resizing=False
        self._resize_timer=c.QTimer(self)
        self._resize_timer.setSingleShot(True)
        self._resize_timer.setInterval(120)
        self._resize_timer.timeout.connect(self._resize_settled)
        self.setAttribute(c.Qt.WA_TransparentForMouseEvents,True)
        self.setAttribute(c.Qt.WA_OpaquePaintEvent,True)
        self.setFocusPolicy(c.Qt.NoFocus)
        self.setGeometry(root.rect());self.lower();self.show()
        root.installEventFilter(self)

    def set_theme(self,identifier):
        if identifier!=self.identifier:
            self.identifier=identifier;self._key=None
            self.optical_resizing=False;self._resize_timer.stop()
        self.setGeometry(self.root.rect());self.lower();self.update()

    def set_content_texture(self,image):
        # App-owned image only. The caller explicitly supplies a QImage.
        self._content_image=image.copy() if image is not None and not image.isNull() else None
        self._key=None;self._optical_source=None
        self.optical_resizing=False;self._resize_timer.stop();self.update()

    def _resize_settled(self):
        self.optical_resizing=False
        # PySide6 item views expose update(index), which can shadow
        # QWidget.update(). Use the native base overload and repaint only
        # visible descendants; hidden pages rebuild on their next show.
        w.QWidget.update(self.root)
        for widget in self.root.findChildren(w.QWidget):
            if widget.isVisible():w.QWidget.update(widget)

    def eventFilter(self,watched,event):
        if watched is self.root and event.type()==c.QEvent.Resize:
            self.setGeometry(self.root.rect())
            self._key=None
            if self.identifier.startswith("liquid-") and self.background is not None and self.root.isVisible():
                self.optical_resizing=True;self._resize_timer.start()
            self.update()
        elif watched is self.root and event.type()==c.QEvent.Hide:
            self._resize_timer.stop();self.optical_resizing=False
        elif watched is self.root and event.type()==c.QEvent.Show:
            self.lower()
        return False

    def ensure(self):
        # Lower resolution than the device surface, with a little supersampling
        # at small sizes; memory remains bounded on ultrawide screens.
        width=max(1,self.root.width());height=max(1,self.root.height())
        key=(width,height,self.identifier)
        if self._key==key and self.background is not None:return
        ratio=min(1.,(960. if self.identifier.startswith("liquid-") else 640.)/max(width,height))
        iw=max(16,int(width*ratio));ih=max(16,int(height*ratio))
        e=environment(self.identifier)
        im=g.QImage(iw,ih,g.QImage.Format_ARGB32_Premultiplied)
        im.fill(g.QColor(e["base"]))
        p=g.QPainter(im);p.setRenderHint(g.QPainter.Antialiasing,True)
        grad=g.QLinearGradient(0,0,iw*.8,ih)
        grad.setColorAt(0,g.QColor(e["base"]))
        grad.setColorAt(1,g.QColor(e["edge"]))
        p.fillRect(im.rect(),grad)
        # A few spatially separated diffuse light pools, rather than one flat
        # diagonal gradient. Frosted panes retain the light field underneath.
        span=max(iw,ih)
        for x,y,r,color,alpha in e["lights"]:
            radial=g.QRadialGradient(c.QPointF(iw*x,ih*y),span*r)
            radial.setColorAt(0,_alpha(color,alpha))
            radial.setColorAt(.45,_alpha(color,alpha*.42))
            radial.setColorAt(1,_alpha(color,0))
            p.fillRect(im.rect(),radial)
        # Broad, translucent color fields form an actual visual backdrop for
        # refraction. Their edges are deliberately soft when seen through the
        # panels, but not an animated ornament or wireframe.
        liquid=self.identifier.startswith("liquid-")
        if liquid:
            # A softly defocused, app-owned reflection field. The ribbon is
            # never a hard-edged graphic underneath important form content.
            rw=max(12,iw//18);rh=max(12,ih//18)
            ribbon_image=g.QImage(rw,rh,g.QImage.Format_ARGB32_Premultiplied)
            ribbon_image.fill(c.Qt.transparent)
            ribbon_painter=g.QPainter(ribbon_image)
            ribbon_painter.setRenderHint(g.QPainter.Antialiasing,True)
        else:
            rw,rh=iw,ih;ribbon_painter=p
        ribbon_painter.save();ribbon_painter.scale(rw,rh)
        sheet=g.QPainterPath(c.QPointF(.66,-.16))
        sheet.cubicTo(.42,.08,.46,.29,.73,.48)
        sheet.cubicTo(1.0,.66,1.04,.86,.75,1.16)
        sheet.lineTo(1.24,1.16)
        sheet.cubicTo(1.28,.66,.95,.43,.83,.20)
        sheet.cubicTo(.76,.05,.93,-.08,1.05,-.16)
        sheet.closeSubpath()
        ribbon=g.QLinearGradient(.55,.02,1.02,.99)
        colors=("#D9F8FE","#6F9FC0") if self.identifier in ("daiqing-light","liquid-light") else (
            ("#89C2D2","#2A627D") if self.identifier in ("daiqing-dark","liquid-dark") else ("#A48E65","#435F6D"))
        strength=.26 if liquid else .25 if self.identifier=="daiqing-light" else .16
        ribbon.setColorAt(0,_alpha(colors[0],strength))
        ribbon.setColorAt(.49,_alpha(colors[1],strength*.85))
        ribbon.setColorAt(1,_alpha(colors[0],strength*.13))
        ribbon_painter.setPen(c.Qt.NoPen);ribbon_painter.setBrush(ribbon);ribbon_painter.drawPath(sheet)
        if liquid:
            # Shape the background like a subdued satin ribbon, not a flat band.
            # The quiet directional gradient gives optical surfaces something
            # to bend without adding bright decorative lines behind content.
            ribbon_painter.save();ribbon_painter.setClipPath(sheet)
            satin=g.QLinearGradient(.43,.02,1.11,.36)
            for stop,alpha in ((0.,0.),(.18,0.),(.40,.09),(.64,.035),(1.,0.)):
                satin.setColorAt(stop,_alpha(colors[0],alpha))
            ribbon_painter.fillRect(c.QRectF(0,0,1,1),satin)
            ribbon_painter.restore()
        ribbon_painter.restore()
        if liquid:
            ribbon_painter.end()
            p.setRenderHint(g.QPainter.SmoothPixmapTransform,True)
            p.drawImage(c.QRectF(0,0,iw,ih),ribbon_image)
        if self._content_image is not None:
            p.setRenderHint(g.QPainter.SmoothPixmapTransform,True)
            p.drawImage(c.QRectF(0,0,iw,ih),self._content_image)
        p.end()
        self._optical_source=None
        # Baked soft focus: low-frequency convolution approximation by
        # downsample / smooth reconstruction of the static light field.
        blur=im.scaled(max(6,iw//16),max(6,ih//16),c.Qt.IgnoreAspectRatio,c.Qt.SmoothTransformation)
        blur=blur.scaled(iw,ih,c.Qt.IgnoreAspectRatio,c.Qt.SmoothTransformation)
        self.background=g.QPixmap.fromImage(im)
        self.blurred=g.QPixmap.fromImage(blur)
        if self._grain is None:self._grain=_grain_pixmap()
        self._key=key;self.build_count+=1

    def paintEvent(self,event):
        self.ensure()
        p=g.QPainter(self)
        p.setRenderHint(g.QPainter.SmoothPixmapTransform,True)
        p.drawPixmap(self.rect(),self.background)
        p.end()


def setup_material(root,identifier):
    backdrop=getattr(root,"_zgy_material_backdrop",None)
    if backdrop is None:
        backdrop=MaterialBackdrop(root)
        root._zgy_material_backdrop=backdrop
    backdrop.set_theme(identifier)
    return backdrop


def backdrop_for(widget):
    node=widget
    while node is not None:
        b=getattr(node,"_zgy_material_backdrop",None)
        if b is not None:return b
        node=node.parentWidget()
    return None


class ScrollMaterialController(c.QObject):
    """Coalesce optical redraws until the owning scroll viewport settles."""
    def __init__(self, scroll):
        super().__init__(scroll)
        self.scroll=scroll
        self.timer=c.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(110)
        self.timer.timeout.connect(self._settle)
        scroll.verticalScrollBar().valueChanged.connect(self._moved)
        scroll.horizontalScrollBar().valueChanged.connect(self._moved)
        scroll.installEventFilter(self)

    def _moved(self, _):
        if self.scroll.isVisible():self.timer.start()

    def _settle(self):
        viewport=self.scroll.viewport()
        if not viewport.isVisible():return
        w.QWidget.update(viewport)
        # Only exposed descendants; isVisible alone also includes rows clipped
        # outside the viewport. No widget walk during each scroll event.
        for widget in viewport.findChildren(w.QWidget):
            if widget.isVisible() and not widget.visibleRegion().isEmpty():
                w.QWidget.update(widget)

    def eventFilter(self, watched, event):
        if watched is self.scroll and event.type()==c.QEvent.Hide:
            self.timer.stop()
        return False


def scrolling_material(widget):
    """Only kit-owned scroll pages opt into the transient material preview."""
    while widget is not None:
        controller=getattr(widget,"_zgy_scroll_material",None)
        if isinstance(controller,ScrollMaterialController) and controller.timer.isActive():return True
        widget=widget.parentWidget()
    return False


class GlassSurface(w.QFrame):
    """Acrylic/frosted surface with a cached material texture.

    A pane's stationary background is rendered once per size/position/theme.
    Child animation repaints only reuse that pixmap. Invisible panes release
    their texture to keep memory bounded across many pages.
    """
    def __init__(self,parent=None,radius=16):
        super().__init__(parent)
        self.radius=float(radius)
        self.setProperty("zgyGlass",True)
        self.setAutoFillBackground(False)
        self._material_key=None
        self._material_pixmap=None
        self.material_builds=0
        self._scroll_preview=False

    def hideEvent(self,event):
        self._material_key=None;self._material_pixmap=None;self._scroll_preview=False
        super().hideEvent(event)

    def _render_material(self,backdrop,t,e,pos):
        width=max(1,self.width());height=max(1,self.height())
        # Frosted color and reflections are inherently low frequency. Cap each
        # pane's cache to 768px longest edge; text is still native Qt, not cached.
        scale=min(1.,768./max(width,height))
        iw=max(1,round(width*scale));ih=max(1,round(height*scale))
        im=g.QImage(iw,ih,g.QImage.Format_ARGB32_Premultiplied);im.fill(c.Qt.transparent)
        p=g.QPainter(im);p.setRenderHint(g.QPainter.Antialiasing,True)
        p.setRenderHint(g.QPainter.SmoothPixmapTransform,True)
        p.scale(iw/width,ih/height)
        r=c.QRectF(0,0,width,height).adjusted(1.5,1.5,-1.5,-2.5)
        if r.width()<2 or r.height()<2:
            p.end();return g.QPixmap.fromImage(im)
        radius=min(self.radius,r.width()/2,r.height()/2)
        p.setPen(c.Qt.NoPen)
        p.setBrush(g.QColor(*e["shadow"]))
        p.drawRoundedRect(r.translated(0,1.4),radius,radius)
        shape=g.QPainterPath();shape.addRoundedRect(r,radius,radius)
        p.save();p.setClipPath(shape)
        if backdrop:
            sx=backdrop.blurred.width()/max(1,backdrop.root.width())
            sy=backdrop.blurred.height()/max(1,backdrop.root.height())
            src=c.QRectF((pos.x()+r.x())*sx,(pos.y()+r.y())*sy,r.width()*sx,r.height()*sy)
            p.drawPixmap(r,backdrop.blurred,src)
        else:
            p.fillRect(r,g.QColor(t["surface"]))
        p.fillRect(r,g.QColor(*e["tint"]))
        if backdrop and backdrop.identifier.startswith("liquid-"):
            # A quieter body and broad internal reflection give cards their
            # own elevation over the backdrop, without an opaque panel.
            liquid_light=backdrop.identifier=="liquid-light"
            body=g.QLinearGradient(r.topLeft(),r.bottomLeft())
            body.setColorAt(0,g.QColor(241,250,255,26 if liquid_light else 19))
            body.setColorAt(.40,g.QColor(241,250,255,5))
            body.setColorAt(.82,g.QColor(4,15,28,0))
            body.setColorAt(1,g.QColor(4,15,28,15 if liquid_light else 30))
            p.fillRect(r,body)
        reflection=g.QLinearGradient(r.topLeft(),r.bottomRight())
        reflection.setColorAt(0,g.QColor(*e["frost"]))
        reflection.setColorAt(.44,_alpha(g.QColor(*e["frost"]),.012))
        reflection.setColorAt(1,_alpha(g.QColor(*e["frost"]),0))
        p.fillRect(r,reflection)
        sheen=g.QRadialGradient(c.QPointF(r.left()+r.width()*.13,r.top()-r.height()*.22),
                               max(48.,r.width()*.64))
        sheen.setColorAt(0,_alpha(g.QColor(*e["frost"]),.13 if backdrop and backdrop.identifier=="daiqing-light" else .065))
        sheen.setColorAt(.48,_alpha(g.QColor(*e["frost"]),.025))
        sheen.setColorAt(1,_alpha(g.QColor(*e["frost"]),0))
        p.fillRect(r,sheen)
        if backdrop and backdrop._grain:
            p.setOpacity(e["grain"])
            p.drawTiledPixmap(r,backdrop._grain,c.QPointF(0,0))
            p.setOpacity(1.)
        p.restore()
        edge=g.QLinearGradient(r.topLeft(),r.bottomRight())
        edge.setColorAt(0,g.QColor(*e["rim"]))
        edge.setColorAt(.40,_alpha(g.QColor(*e["rim"]),.05))
        edge.setColorAt(1,_alpha(g.QColor(*e["rim"]),.015))
        p.setBrush(c.Qt.NoBrush);p.setPen(g.QPen(g.QBrush(edge),0.85))
        p.drawPath(shape)
        if backdrop and backdrop.identifier.startswith("liquid-"):
            cap=g.QRadialGradient(c.QPointF(r.left()+r.width()*.23,r.top()),max(35.,r.width()*.62))
            cap.setColorAt(0,g.QColor(227,248,255,94 if backdrop.identifier=="liquid-dark" else 120))
            cap.setColorAt(.48,g.QColor(227,248,255,28));cap.setColorAt(1,g.QColor(227,248,255,0))
            p.setPen(g.QPen(g.QBrush(cap),1.05));p.drawPath(shape)
            inner=r.adjusted(1.5,1.5,-1.5,-1.5)
            if inner.width()>3 and inner.height()>3:
                inner_sheen=g.QLinearGradient(inner.topLeft(),inner.bottomLeft())
                inner_sheen.setColorAt(0,g.QColor(232,251,255,37));inner_sheen.setColorAt(.36,g.QColor(232,251,255,0));inner_sheen.setColorAt(1,g.QColor(0,8,17,26))
                p.setPen(g.QPen(g.QBrush(inner_sheen),.65));p.drawRoundedRect(inner,max(1,radius-1),max(1,radius-1))
        p.end()
        return g.QPixmap.fromImage(im)

    def paintEvent(self,event):
        from .theme import theme_for
        backdrop=backdrop_for(self)
        t=theme_for(self)
        e=environment(backdrop.identifier if backdrop else "daiqing-dark")
        if backdrop:
            backdrop.ensure()
            pos=self.mapTo(backdrop.root,c.QPoint(0,0))
            version=(id(backdrop),backdrop.build_count,pos.x(),pos.y())
        else:
            pos=c.QPoint(0,0)
            version=t["surface"]
        key=(self.width(),self.height(),self.radius,version)
        use_optical=bool(backdrop and backdrop.identifier.startswith("liquid-")
                     and (self.property("zgyLiquid") or self.property("dqRole")=="sidebar"))
        resizing=bool(use_optical and backdrop.optical_resizing)
        scrolling=bool(backdrop and scrolling_material(self))
        old=self._material_key
        same_shape_scene=bool(old and old[:3]==key[:3] and backdrop
                              and old[3][:2]==version[:2])
        reuse_scroll=scrolling and same_shape_scene and self._material_pixmap is not None
        if ((old!=key or self._material_pixmap is None or (self._scroll_preview and not scrolling))
                and not reuse_scroll and not (resizing and self._material_pixmap is not None)):
            optical=None
            if use_optical and not resizing and not scrolling:
                from .liquid import render_lens
                optical=render_lens(backdrop,c.QRectF(pos.x(),pos.y(),self.width(),self.height()),
                    self.radius,readable=True)
            self._material_pixmap=optical if optical is not None else self._render_material(backdrop,t,e,pos)
            # Force a proper refractive rebuild after a temporary Frost fallback.
            self._material_key=None if resizing else key
            self._scroll_preview=bool(scrolling)
            self.material_builds+=1
        p=g.QPainter(self)
        p.setRenderHint(g.QPainter.SmoothPixmapTransform,True)
        p.drawPixmap(self.rect(),self._material_pixmap)
        p.end()
