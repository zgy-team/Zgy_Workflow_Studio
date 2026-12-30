"""Original Studio semantic pictograms, shared by Qt workspaces.
24-unit rounded strokes, theme-tinted and cached at 1x/2x for standard Qt icons.
No external icon/font dependencies and no per-frame rasterisation.
"""
from functools import lru_cache
from zgy_ui.qt import QtCore as c,QtGui as g
from zgy_ui.theme import theme_for

def glyph(ref):
    name=ref.split("@",1)[0]
    variants=(("scene.source","folder"),("context.output","output"),("context.selection","select"),
              ("context.frames","frames"),("export.abc","cube"),("export.hair-fbx","hair"),
              ("export.obj-snapshot","mesh"),("export.selection-fbx","bones"),("export.fbx","bones"),("export.csv","grid"),("capture.playblast","camera"),("capture.camera-preview","camera"),
              ("scene.reference-swap","link"),("scene.bake","wave"),("inspect.timing","clock"),("inspect.transform","transform"),("inspect.mesh-budget","mesh"),("inspect.mesh-topology","mesh"),("inspect.mesh-material","mesh"),("inspect.skin-coverage","mesh"),("inspect.armature-action","clock"),("inspect.scene","inspect"),
              ("media.transcode","media"),("files.organize","folder"),("archive.zip","zip"))
    for suffix,kind in variants:
        if name.endswith(suffix):return kind
    return "layers"

def paint_icon(p,kind,rect,color):
    """Native, original 24-unit stroke pictograms; opaque accent lane."""
    p.save();p.translate(rect.left(),rect.top());p.scale(rect.width()/24,rect.height()/24)
    p.setPen(g.QPen(color,1.75,c.Qt.SolidLine,c.Qt.RoundCap,c.Qt.RoundJoin));p.setBrush(c.Qt.NoBrush)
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
    elif kind=="mesh":
        path([(4,5),(20,5),(20,19),(4,19)],True)
        path([(4,5),(12,12),(20,5)]);path([(4,19),(12,12),(20,19)])
        line((12,5),(12,19))
    elif kind=="clock":
        circle(12,12,8);path([(12,6),(12,12),(16,14)])
    elif kind=="transform":
        circle(12,12,2);path([(12,10),(12,3),(9,6)]);line((12,3),(15,6))
        path([(14,12),(21,12),(18,9)]);line((21,12),(18,15))
        path([(10,14),(4,20),(4,15)]);line((4,20),(9,20))
    elif kind=="play":
        path([(8,4),(20,12),(8,20)],True)
    elif kind=="stop":
        box(5,5,14,14,2.5)
    elif kind=="check":
        box(4,4,16,16,3);path([(7,12),(11,16),(17,8)])
    elif kind=="save":
        path([(4,4),(17,4),(20,7),(20,20),(4,20)],True)
        box(8,4,8,6,1);box(8,14,8,6,1)
    elif kind=="add":
        box(4,4,16,16,3);line((8,12),(16,12));line((12,8),(12,16))
    elif kind in {"undo","redo"}:
        if kind=="redo":p.translate(24,0);p.scale(-1,1)
        q=g.QPainterPath(c.QPointF(4,11));q.cubicTo(c.QPointF(9,3),c.QPointF(21,6),c.QPointF(20,15));q.cubicTo(c.QPointF(19,19),c.QPointF(15,20),c.QPointF(12,20));p.drawPath(q)
        path([(4,5),(4,11),(10,11)])
    elif kind=="layout":
        box(3,4,7,6,1.5);box(14,4,7,6,1.5);box(8.5,15,7,6,1.5)
        path([(6.5,10),(6.5,12.5),(12,12.5),(12,15)]);path([(17.5,10),(17.5,12.5),(12,12.5)])
    elif kind=="fit":
        for pts in [[(3,8),(3,3),(8,3)],[(16,3),(21,3),(21,8)],[(21,16),(21,21),(16,21)],[(8,21),(3,21),(3,16)]]:path(pts)
        box(8,8,8,8,1)
    elif kind=="library":
        box(3,4,4,16,1);box(9,4,4,16,1);path([(15,5),(19,4),(22,19),(18,20)],True)
    elif kind=="sliders":
        for y,x in ((6,8),(12,16),(18,11)):
            line((4,y),(x-2,y));line((x+2,y),(20,y));circle(x,y,2)
    elif kind=="log":
        box(4,3,16,18,2)
        for y in (8,12,16):line((8,y),(16,y))
    else:
        box(3,4,12,12,3);box(9,9,12,12,3)
    p.restore()

def accent_for(dcc,theme):
    dark=g.QColor(theme["canvas"]).lightness()<128
    tags={"Maya":("#74BBD9","#205D87"),"Blender":("#DDB17C","#985A22"),"Common":("#A9C9A1","#3E7148"),"通用":("#A9C9A1","#3E7148")}
    return g.QColor(next((colors[0 if dark else 1] for prefix,colors in tags.items() if dcc.startswith(prefix)),theme["accent"]))

@lru_cache(maxsize=256)
def _icon(kind,color,disabled,size):
    icon=g.QIcon()
    for rgba,mode in ((color,g.QIcon.Normal),(disabled,g.QIcon.Disabled)):
        for ratio in (1,2):
            pix=g.QPixmap(size*ratio,size*ratio);pix.setDevicePixelRatio(ratio);pix.fill(c.Qt.transparent)
            painter=g.QPainter(pix);painter.setRenderHint(g.QPainter.Antialiasing)
            paint_icon(painter,kind,c.QRectF(1,1,size-2,size-2),g.QColor(rgba));painter.end()
            icon.addPixmap(pix,mode)
    return icon

def icon(kind,widget,dcc="",size=18):
    theme=theme_for(widget)
    return _icon(kind,accent_for(dcc,theme).name(),g.QColor(theme["disabled"]).name(),size)

def bind(button,kind):
    button.setProperty("studioIcon",kind);button.setIconSize(c.QSize(16,16))
    refresh(button);return button

def refresh(button):
    kind=button.property("studioIcon")
    if kind:
        theme=theme_for(button)
        role=button.property("dqRole")
        color=theme["accent_text"] if role=="primary" else theme["danger"] if role=="danger" else theme["text"]
        button.setIcon(_icon(kind,g.QColor(color).name(),g.QColor(theme["disabled"]).name(),16))

def refresh_buttons(parent):
    from zgy_ui.qt import QtWidgets as w
    for button in parent.findChildren(w.QAbstractButton):refresh(button)
