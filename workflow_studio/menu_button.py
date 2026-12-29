"""Studio menu trigger with font-independent, vertically centered chevron."""
from zgy_ui.qt import QtCore as c,QtGui as g,QtWidgets as w
from zgy_ui.widgets import MotionButton
from zgy_ui.theme import theme_for

class MenuTrigger(MotionButton):
    def __init__(self,text):
        # Four trailing ASCII spaces reserve the icon slot while the Kit
        # renders the ordinary material and hover/pressed feedback.
        super().__init__(text+"    ")
        self.setMinimumWidth(max(66,g.QFontMetrics(self.font()).horizontalAdvance(text)+35))
        self.setCursor(c.Qt.PointingHandCursor)
        self.setAccessibleName(text+"菜单")
    def paintEvent(self,event):
        super().paintEvent(event)
        painter=g.QPainter(self);painter.setRenderHint(g.QPainter.Antialiasing,True)
        color=g.QColor(theme_for(self)["text"]);color.setAlpha(215 if self.isEnabled() else 90)
        painter.setPen(g.QPen(color,1.45,c.Qt.SolidLine,c.Qt.RoundCap,c.Qt.RoundJoin))
        x=self.width()-13;y=self.height()/2
        painter.drawPolyline(g.QPolygonF([c.QPointF(x-3.5,y-1.7),c.QPointF(x,y+1.7),c.QPointF(x+3.5,y-1.7)]))
        painter.end()

def menu_button(text):
    obj=MenuTrigger(text);menu=w.QMenu(obj)
    def open_menu():
        menu.setMinimumWidth(obj.width())
        menu.popup(obj.mapToGlobal(c.QPoint(0,obj.height()+4)))
    obj.clicked.connect(open_menu)
    obj.popup_menu=menu
    return obj,menu
