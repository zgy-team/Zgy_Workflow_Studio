"""48 nodes / 60 wires: isolated Qt pointer dispatch and repaint timing."""
import sys,os,time,statistics,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]));os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from workflow_studio.graph_editor import GraphWindow
from workflow_studio.templates import build
from workflow_studio.graph import GraphWorkflow
if w.__name__.startswith("PySide6"):from PySide6 import QtTest
else:from PySide2 import QtTest
app=w.QApplication([]);font=Path("C:/Windows/Fonts/msyh.ttc")
if font.exists():
 i=g.QFontDatabase.addApplicationFont(str(font))
 if i>=0:app.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(i)[0],10))
def stats(x):return round(statistics.median(x),2),round(sorted(x)[int(len(x)*.95)-1],2),round(max(x),2)
with tempfile.TemporaryDirectory(prefix="studio_perf_fixture_") as d:
 win=GraphWindow(d,host_filter="maya");win.resize(1400,760);win.show();app.processEvents()
 base=build("maya-fbx").document();nodes=[];edges=[]
 for i in range(12):
  a,b=(i%3)*1020,(i//3)*390
  for raw in base["nodes"]:
   n=dict(raw,id="g%d_"%i+raw["id"],x=raw["x"]+a,y=raw["y"]+b);nodes.append(n)
  for raw in base["edges"]:edges.append(dict(raw,source="g%d_"%i+raw["source"],target="g%d_"%i+raw["target"]))
 win.load_value(GraphWorkflow.parse(dict(schema=2,name="Perf fixture",nodes=nodes,edges=edges,composites=[])))
 v=win.view;v.set_zoom(.8);v.centerOn(530,290);app.processEvents();vp=v.viewport()
 def move(p,btn):
  start=time.perf_counter();e=g.QMouseEvent(c.QEvent.MouseMove,c.QPointF(p),c.QPointF(vp.mapToGlobal(p)),c.Qt.NoButton,btn,c.Qt.NoModifier)
  app.sendEvent(vp,e);vp.repaint();app.processEvents()
  return (time.perf_counter()-start)*1000
 mid=vp.rect().center();QtTest.QTest.mousePress(vp,c.Qt.MiddleButton,c.Qt.NoModifier,mid)
 pan=[move(mid+c.QPoint(i%24,8 if i%48<24 else -8),c.Qt.MiddleButton) for i in range(120)]
 QtTest.QTest.mouseRelease(vp,c.Qt.MiddleButton,c.Qt.NoModifier,mid)
 v.centerOn(530,290);app.processEvents();node=win.scene.items_by_id["g0_frames"];p=v.mapFromScene(node.scenePos()+c.QPointF(120,14))
 assert vp.rect().contains(p),(p,vp.rect())
 QtTest.QTest.mousePress(vp,c.Qt.LeftButton,c.Qt.NoModifier,p)
 drag=[move(p+c.QPoint(i%24,6 if i%48<24 else -6),c.Qt.LeftButton) for i in range(120)]
 QtTest.QTest.mouseRelease(vp,c.Qt.LeftButton,c.Qt.NoModifier,p)
 print(w.__name__,"pan p50/p95/max",stats(pan),"drag",stats(drag),flush=True)
 win.close()
