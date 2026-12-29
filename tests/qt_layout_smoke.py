# -*- coding: utf-8 -*-
"""布局测试不接 Maya，仅检查实际 Qt 几何及回调接线。"""
import os
from abc_hair_exporter.qt_layout import QtWidgets as w, build_window, sync_timeline_readout

app = w.QApplication([])


class Mock(w.QWidget):
    def __init__(self):
        super(Mock,self).__init__()
        self.controls = {}
        self.events = []
        for kind in ("abc","pre","pose","hair","csv"):
            setattr(self, kind+"_controls", [])
        self.tabs = build_window(self)
        self.controls["outputDir"].setText(r"D:\project\scene\animation\cache")
        self.controls["outputDirStatus"].setText("目录有效 · 自动记忆")
        self.controls["abcPreview"].setText("0 ~ 155 · 156 帧")
        self.controls["hairPreview"].setText("0 ~ 155 · 156 帧")
        self.controls["fbxPreview"].setText("-1 ~ 155 · 157 帧")
        self.controls["fbxNotes"].setText("含动画开始前一帧；第 -1 帧归零")
        self.controls["fbxNotes"].show()
        self.controls["csvPreview"].setText("0 ~ 155 · 步长 2 / 78 行")
        self.controls["hairWarning"].hide()

    def bind(self, key, widget, default, callback=None):
        self.controls[key] = widget
        if isinstance(widget,w.QLineEdit):
            widget.setText(default)
        if isinstance(widget,w.QCheckBox):
            widget.setChecked(default)
        if isinstance(widget,w.QComboBox):
            widget.setCurrentIndex(default)
        if isinstance(widget,w.QSpinBox):
            widget.setValue(default)

    def _csv_default_node(self):
        return "示例节点"

    def _install_shelf_button(self):
        self.events.append("shelf")

    def execute(self):
        self.events.append("export")

    def __getattr__(self,name):
        if name == "_zgy_material_backdrop":
            raise AttributeError(name)
        if name.startswith("_"):
            return lambda *args: self.events.append(name)
        raise AttributeError(name)


window = Mock()
window.show()
controls = window.controls
assert all(key in controls for key in ("cancelExport","resumeExport","queueResume"))
assert not controls["cancelExport"].isEnabled()
controls["startFrame"].setValue(-34)
controls["endFrame"].setValue(1200)
changes = []
controls["startFrame"].valueChanged.connect(lambda value:changes.append(("start",value)))
controls["endFrame"].valueChanged.connect(lambda value:changes.append(("end",value)))
sync_timeline_readout(window,(0,155))
assert controls["sceneRange"].text() == "场景有效范围：0 ~ 155"
assert controls["sceneRange"].isVisible() and not controls["startFrame"].isVisible()
controls["timelineMode"].setCurrentIndex(1)
sync_timeline_readout(window,(0,155))
assert not controls["sceneRange"].isVisible() and controls["startFrame"].isVisible()
assert controls["startFrame"].value() == -34 and controls["endFrame"].value() == 1200
controls["timelineMode"].setCurrentIndex(0)
sync_timeline_readout(window,(-80,2040))
assert controls["sceneRange"].text() == "场景有效范围：-80 ~ 2040"
assert controls["startFrame"].value() == -34 and controls["endFrame"].value() == 1200
assert changes == [], changes
sync_timeline_readout(window,(0,155))
for width, height in ((472,712),(400,712),(350,712),(350,440)):
    window.resize(width,height)
    app.processEvents()
    assert window.size().width() == width
    assert controls["shelf"].width() >= controls["shelf"].sizeHint().width(), width
    assert controls["shelf"].isVisible() and controls["export"].isVisible()
    assert [window.tabs.tabText(i) for i in range(window.tabs.count())] == ["总览","ABC","Hair","CSV","引用","队列","结果","设置"]

    overview = window.tabs.widget(0)
    scroll_bar = overview.verticalScrollBar()
    if height == 712 and width >= 472:
        assert overview.widget().width() <= overview.viewport().width()+1
        viewport = overview.viewport()
        preview_keys = ("abcPreview","hairPreview","fbxPreview","fbxNotes","csvPreview")
        coordinates = [controls[k].mapTo(viewport,controls[k].rect().topLeft()) for k in preview_keys]
        assert len({pt.x() for pt in coordinates}) == 1
        assert [pt.y() for pt in coordinates] == sorted({pt.y() for pt in coordinates})
        for k in preview_keys:
            overview.ensureWidgetVisible(controls[k])
            app.processEvents()
            assert viewport.rect().contains(controls[k].mapTo(viewport,controls[k].rect().bottomRight())), (k,width,height)
        for key in ("abcOn", "hairOn", "csvOn","outputDir","timelineMode","sceneRange","backgroundOn"):
            widget = controls[key]
            overview.ensureWidgetVisible(widget)
            app.processEvents()
            assert viewport.rect().contains(widget.mapTo(viewport,widget.rect().bottomRight())), (key,width,height)
    else:
        # At phone-sized width, the compact navigation menu uses one row.
        # The form may scroll vertically, but every action remains reachable.
        assert overview.horizontalScrollBar().maximum()==0
        assert controls["export"].isVisible()
    if os.environ.get("ABC_LAYOUT_SHOTS") and height == 712:
        window.grab().save(os.path.join(os.environ["ABC_LAYOUT_SHOTS"],"abc-{}x{}.png".format(width,height)))

controls["shelf"].click()
controls["export"].click()
assert window.events == ["shelf","export"]
controls["spaceEstimate"].click()
assert window.events[-1]=="_estimate_space"
# Expanded estimates remain readable without forcing the entire overview to widen.
controls["spacePreview"].setText("预计成品：40.00 GiB ~ 90.00 GiB（1 形状 / 120 帧）\n额外峰值空间：80.00 GiB ~ 180.00 GiB\n磁盘可用 50.00 GiB · 保留 4.00 GiB\n预计空间不足；替换绑定后会重新检查。")
controls["spacePreview"].show()
controls["spaceRisk"].show()
window.resize(350,712)
app.processEvents()
overview=window.tabs.widget(0)
overview.ensureWidgetVisible(controls["spacePreview"])
app.processEvents()
assert overview.verticalScrollBar().maximum()>0
assert controls["spacePreview"].width()<=overview.viewport().width()
assert controls["spacePreview"].wordWrap() and controls["export"].isVisible()
assert window.size().width()==350
controls["spacePreview"].hide()
controls["spaceRisk"].hide()

for key in ("startFrame","endFrame"):
    assert controls[key].minimum() <= -250 and controls[key].maximum() >= 10000
assert controls["csvStep"].minimum() == 1 and controls["preRollFrames"].minimum() == 0
window.tabs.setCurrentIndex(1)
assert controls["controllerList"].isVisible() and controls["groupPath"].isVisible()
window.tabs.setCurrentIndex(2)
assert controls["hairTarget"].isVisible() and controls["hairResetCurves"].isVisible()
window.tabs.setCurrentIndex(3)
assert controls["csvStep"].isVisible() and controls["csvNode"].isVisible()
window.tabs.setCurrentIndex(4)
assert controls["referenceNode"].isVisible() and controls["referenceNode"].isReadOnly()
assert controls["referencePath"].isVisible() and not controls["referencePath"].isReadOnly()
assert controls["referenceStatus"].isVisible()
window.tabs.setCurrentIndex(5)
assert controls["queueList"].isVisible() and controls["queueAddCurrent"].isVisible()
assert controls["queueList"].acceptDrops() and controls["queueList"].viewport().acceptDrops()
assert controls["queueProgress"].isVisible() and controls["queueDropHint"].isVisible()
for width,height in ((472,712),(400,712),(350,712),(350,440)):
    window.resize(width,height)
    app.processEvents()
    queue_page=window.tabs.widget(5)
    assert window.width()==width
    assert controls["queueList"].width()<=queue_page.viewport().width()
    assert queue_page.horizontalScrollBar().maximum()==0
    if os.environ.get("ABC_LAYOUT_SHOTS") and height==712:
        window.grab().save(os.path.join(os.environ["ABC_LAYOUT_SHOTS"],"queue-{}x{}.png".format(width,height)))

window.tabs.setCurrentIndex(6)
assert controls["filePreview"].isVisible() and controls["result"].isVisible()
# All eight pages remain width-bounded with long production-style paths.
long_path=r"D:\project\animation\character\very_long_asset_name_for_render_binding_v003.mb"
for key in ("outputDir","groupPath","referenceSource","referencePath","hairTarget","csvNode"):
    controls[key].setText(long_path)
controls["filePreview"].setPlainText(long_path*3)
controls["result"].setPlainText(long_path*4)
for width,height in ((350,440),(350,712),(472,712),(740,804)):
    window.resize(width,height)
    for index in range(window.tabs.count()):
        window.tabs.setCurrentIndex(index)
        app.processEvents()
        page=window.tabs.widget(index)
        assert window.width()==width,(width,height,index,window.width())
        assert page.horizontalScrollBar().maximum()==0,(width,height,index)
        assert page.widget().width() <= page.viewport().width()+1,(width,height,index,page.widget().width(),page.viewport().width())
        for name,widget in controls.items():
            if widget.isVisible() and page.widget().isAncestorOf(widget):
                top=widget.mapTo(page.viewport(),widget.rect().topLeft())
                end=widget.mapTo(page.viewport(),widget.rect().bottomRight())
                assert top.x() >= -1 and end.x() <= page.viewport().width(),(width,height,index,name,top.x(),end.x(),page.viewport().width())
        assert controls["close"].isVisible()
        if index==5:
            assert controls["queueStart"].isVisible() and not controls["export"].isVisible()
        else:
            assert controls["export"].isVisible()
print("Qt visible overview at 472x712 and accessible scroll at narrow sizes; all eight tabs at 350/472/740 and short height; scoped footer, shelf/export wiring passed")
