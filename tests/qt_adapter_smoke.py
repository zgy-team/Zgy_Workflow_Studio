# -*- coding: utf-8 -*-
"""Actual Qt widgets, synthetic Maya native window/layout; no Maya session."""
import os
import sys
import time
import statistics
if os.environ.get("ABC_NO_NUMPY"):
    sys.modules["numpy"] = None
from types import ModuleType, SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide2 import QtCore, QtGui, QtWidgets
    import shiboken2 as shiboken
except ImportError:
    from PySide6 import QtCore, QtGui, QtWidgets
    import shiboken6 as shiboken

maya = ModuleType("maya")
cmds_module = ModuleType("maya.cmds")
mel = ModuleType("maya.mel")
omui = ModuleType("maya.OpenMayaUI")
maya.cmds, maya.mel, maya.OpenMayaUI = cmds_module, mel, omui
sys.modules.update({"maya": maya, "maya.cmds": cmds_module, "maya.mel": mel,
                    "maya.OpenMayaUI": omui})

from abc_hair_exporter import core, ui
from zgy_ui.theme import THEME_IDS, THEMES, theme
import abc_hair_exporter.qt_controller as adapter
app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


class Maya:
    def __init__(self):
        self.native = None
        self.holder = None
        self.width_height = None
        self.warnings = []
        self.jobs = {}
        self.missing_qt = False
        self.fail_attach = False
        self.widgets = {}
        self.attached = []

    def window(self, name, **kw):
        if kw.get("exists"):
            return self.native is not None
        if kw.get("query"):
            return self.width_height
        self.native = QtWidgets.QWidget()
        self.width_height = kw["widthHeight"]
        self.native.resize(*self.width_height)
        self.close_hook = kw["closeCommand"]
        return name

    def formLayout(self, *args, **kw):
        if kw.get("edit"):
            edges = kw["attachForm"]
            assert len(edges) == 4 and {side for _, side, _ in edges} == {"left", "top", "right", "bottom"}
            assert all(offset == 0 for _, _, offset in edges)
            parent, name = self.widgets[args[0]], edges[0][0]
            if self.fail_attach and name == "form|host|qtBody":
                raise RuntimeError("fake Maya rejects registered form attachment")
            parent.layout().addWidget(self.widgets[name])
            self.attached.append((args[0], name))
            return
        if kw.get("parent") == "form":
            self.holder = QtWidgets.QWidget(self.native)
            layout = QtWidgets.QVBoxLayout(self.holder)
            name = "form|host"
            self.widgets[name] = self.holder
        else:
            # Maya's root layout may be represented by the window itself.
            layout = QtWidgets.QVBoxLayout(self.native)
            name = "form"
            self.widgets[name] = self.native
        layout.setContentsMargins(0, 0, 0, 0)
        return name

    def scriptJob(self, **kw):
        if kw.get("listEvents"):
            return ["SceneOpened", "NewSceneOpened", "SceneSaved", "playbackRangeChanged"]
        event, callback = kw["event"]
        self.jobs[event] = callback

    def showWindow(self, _name):
        self.native.show()

    def deleteUI(self, _name, **_kw):
        self.native.hide()
        self.native.deleteLater()
        self.native = None

    def warning(self, message):
        self.warnings.append(message)

    def ls(self, **_kw):
        return ["|actor|face"]

    def objExists(self, path):
        return bool(path)

    def playbackOptions(self, **kw):
        return 12 if kw.get("minTime") else 36


maya_ui = Maya()
core.cmds = maya_ui
def register_child(body, parent):
    widget = shiboken.wrapInstance(body, QtWidgets.QWidget)
    assert widget.parentWidget() is shiboken.wrapInstance(parent, QtWidgets.QWidget)
    maya_ui.widgets["form|host|qtBody"] = widget
    return "form|host|qtBody"


omui.MQtUtil = SimpleNamespace(
    findLayout=lambda host: None if maya_ui.missing_qt else int(shiboken.getCppPointer(maya_ui.widgets[host])[0]),
    findWindow=lambda _name: int(shiboken.getCppPointer(maya_ui.native)[0]),
    addWidgetToMayaLayout=register_child,
)
actual_preferences = (core._opt_load, core._opt_save, core._opt_save_many)
saved = []
settings = {"outputDir": "/tmp/synthetic", "abcOn": False, "hairOn": False,
            "csvOn": True, "csvStep": 2, "csvNode": "|demo|node", "controllers": ["|fixture|old"],
            "windowWidth": 472, "windowHeight": 682}
core._opt_load = lambda key, default: settings.get(key, default)
core._opt_save = lambda key, value: saved.append((key, value))
core._opt_save_many = lambda values: saved.append(dict(values))
core._export_names = lambda *_args: ("scene", "scene_12_36")
core._output_dir_error = lambda path: "" if path else "missing"
captures = []
core.export_group_to_abc = lambda **opts: captures.append(opts) or None
adapter.install_shelf = lambda: captures.append("shelf")
background_events = []


class Job:
    def __init__(self, config, callback):
        self.config = config
        self.callback = callback
        self.log_path = "/tmp/synthetic/background.log"
        self.process = None
        self.cancel_requested = False

    def start(self):
        self.process = object()
        background_events.append(self.config)

    def cancel(self):
        self.cancel_requested = True
        return True


core._BackgroundJob = Job
initial_palette_color = app.palette().color(QtGui.QPalette.Window)
native_theme = "QWidget { background-color: #454545; }"
app.setStyleSheet(native_theme)
assert ui.show_export_ui() == "abcExportWin"
modern = ui._UI_INSTANCE
app.processEvents()
assert modern.parentWidget() is maya_ui.holder
assert maya_ui.holder.layout().indexOf(modern) == 0
assert modern.isVisible() and modern.width() > 320
assert maya_ui.attached == [("form", "form|host"), ("form|host", "form|host|qtBody")]
for width, height in ((472, 682), (410, 520), (740, 804)):
    maya_ui.native.resize(width, height)
    app.processEvents()
    assert maya_ui.holder.size() == maya_ui.native.size()
    assert modern.size() == maya_ui.native.size()
    assert modern.pos() == QtCore.QPoint(0, 0)
    close = modern.controls["close"]
    footer_bottom = close.mapTo(modern, QtCore.QPoint(0, close.height())).y()
    assert 0 <= modern.height() - footer_bottom <= 40, (modern.height(), footer_bottom)
    footer_panel = close.parentWidget()
    panel_bottom = footer_panel.mapTo(modern, QtCore.QPoint(0, footer_panel.height())).y()
    assert 0 <= modern.height() - panel_bottom <= 15
    body_canvas = modern.grab().toImage().pixelColor(1, 1)
    assert body_canvas != QtGui.QColor("#454545") and body_canvas.alpha()==255, body_canvas.name()
assert app.styleSheet() == native_theme
assert app.palette().color(QtGui.QPalette.Window) == initial_palette_color
assert maya_ui.native.palette().color(QtGui.QPalette.Window) == QtGui.QColor(theme()["canvas"])
assert maya_ui.native.property("abcHairNativeCanvas")
assert maya_ui.holder.property("abcHairNativeCanvas")
assert modern.controls["shelf"].isVisible()
assert modern._get("csvStep") == 2
body=modern.controls["body"]
# Verify actual render_lens is reached through the ABC UI, not just a kit demo.
from abc_hair_exporter._zgy_ui import liquid, material
assert liquid.available() != bool(os.environ.get("ABC_NO_NUMPY"))
if liquid.available():
    import numpy as np
    import gc
    for i in range(100):
        source=np.zeros((11,13,4),dtype=np.uint8)
        source[:,:,:]=(19,77,138,255)
        image=liquid.rgba_image(source[:,::2,:])
        source[:,:,:]=0
        del source
        gc.collect()
        assert image.pixelColor(3,4).getRgb()==(19,77,138,255)
    print("RGBA Qt-owned image lifetime 100/100 PASS")
lens_calls = []
original_render_lens = liquid.render_lens
def traced_lens(*args, **kwargs):
    pixmap = original_render_lens(*args, **kwargs)
    lens_calls.append(pixmap is not None)
    return pixmap
liquid.render_lens = traced_lens
maya_ui.native.resize(760,760)
app.processEvents()
for theme_index in (3,4):
    lens_calls[:] = []
    modern.controls["uiTheme"].setCurrentIndex(theme_index)
    app.processEvents()
    modern.grab()
    assert lens_calls, "Liquid must invoke the optical path"
    assert any(lens_calls) == liquid.available(), lens_calls
    counts=len(lens_calls)
    samples=[]
    for i in range(30):
        started=time.perf_counter()
        modern.grab()
        samples.append((time.perf_counter()-started)*1000)
    assert len(lens_calls)==counts, "static repaint must cache optical material"
    print("LIQUID PROOF:",THEME_IDS[theme_index], "NumPy",liquid.available(),
          "optical success",sum(lens_calls),"static repaint p50/p95 ms:",
          round(statistics.median(samples),2),round(sorted(samples)[28],2))
liquid.render_lens=original_render_lens
modern.controls["uiTheme"].setCurrentIndex(0)
before_settings=modern._capture_export_config()
for i,theme_id in enumerate(THEME_IDS):
    modern.controls["uiTheme"].setCurrentIndex(i)
    app.processEvents()
    assert modern.property("dqTheme")==theme_id
    assert maya_ui.native.palette().color(QtGui.QPalette.Window)==QtGui.QColor(THEMES[theme_id]["canvas"])
    assert app.styleSheet()==native_theme
    assert modern._capture_export_config()==before_settings
    body.setCurrentIndex(5)
    body.setCurrentIndex(0)
modern.controls["uiTheme"].setCurrentIndex(0)
assert ("uiTheme",0) in saved or {"uiTheme":0} in saved
# Full-width and compact navigation, with mouse actions and intact pages.
for width, expected_mode in ((760,2),(520,1),(350,0)):
    maya_ui.native.resize(width,760);app.processEvents()
    assert body._mode==expected_mode,(width,body.width(),body._mode)
    if expected_mode:
        body._buttons[3].click()
    else:
        body._buttons[3].click()
    assert body.currentIndex()==3
body.setCurrentIndex(0)
assert modern.controls["csvPreview"].text().startswith("12")
assert "scene_12_36.csv" in modern.controls["filePreview"].toPlainText()
# Queue uses stable identity rather than row number when refreshed/reordered.
import tempfile
from abc_hair_exporter.batch_queue import Queue, Entry
with tempfile.TemporaryDirectory() as queue_root:
    old_queue = modern.batch
    modern.batch = Queue(queue_root)
    for name in ("shotA","shotB"):
        directory=modern.batch.new_directory()
        cfg={"output_dir":queue_root,"use_auto_timeline":True,"enable_csv":True}
        job={"source_file":name+".ma","source_scene":name+".ma"}
        modern.batch.add(Entry(name,name,directory,cfg,job))
    modern._queue_refresh()
    qlist=modern.controls["queueList"]
    assert qlist.count()==2
    assert "各场景播放范围" in qlist.item(1).toolTip()
    qlist.item(1).setSelected(True)
    modern._queue_up()
    assert modern.batch.entries[0].label=="shotB" and modern._queue_indices()==[0]
    assert modern.controls["queueProgress"].maximum()==2
    assert modern.controls["queueStatWait"].text()=="2"
    assert qlist.item(0).data(QtCore.Qt.UserRole)["status"]=="等待"
    modern.controls["body"].setCurrentIndex(5)
    app.processEvents()
    assert modern.controls["queueFooterHint"].isVisible()
    assert not modern.controls["export"].isVisible()
    assert not modern.controls["cancelExport"].isVisible()
    assert modern.controls["queueStart"].isVisible()
    assert qlist.visualItemRect(qlist.item(0)).height()>=46
    modern.grab()  # exercise actual row delegate paint, not just model data
    modern.batch.begin()
    current=modern.batch.next()
    modern.batch.finish(current,["output"],"",False,"")
    modern.batch.request_pause()
    modern._queue_refresh()
    assert modern.controls["queueProgress"].value()==1
    assert modern.controls["queueStatDone"].text()=="1"
    assert qlist.item(0).data(QtCore.Qt.UserRole)["status"]=="完成"
    modern._queue_clear_completed()
    assert modern.batch.entries[0].label=="shotA"
    # Representative queue preview: all data synthetic, drawn by the real controller.
    if os.environ.get("ABC_THEME_SHOTS"):
        from pathlib import Path
        preview_q=Queue(str(Path(queue_root)/"preview"))
        for name,state,kinds,error in (
                ("S01_镜头角色表演_take03.ma","完成",("enable_abc","enable_hair_ctrl"),""),
                ("S02_角色特写_动画修复.mb","等待",("enable_abc","enable_csv"),""),
                ("S03_毛发缓存测试.ma","等待",("enable_abc",),""),
                ("S04_长文件名_文件路径和命名空间核对.mb","失败",("enable_csv",),"文件未匹配")):
            directory=preview_q.new_directory()
            cfg={key:True for key in kinds}
            cfg.update(output_dir=queue_root,use_auto_timeline=True)
            preview_q.add(Entry(name+" [文件]",name,directory,cfg,{"source_file":name,"source_scene":name},state=state,error=error))
        preview_q.begin()
        preview_q.next()
        modern.batch=preview_q
        modern.running=core._EXPORT_RUNNING=True
        core._BACKGROUND_JOB=SimpleNamespace(process=object(),cancel_requested=False)
        modern._queue_refresh()
        modern._queue_feedback("已添加 4 个场景 · 默认不覆盖")
        modern._set_status("正在导出：S02_角色特写_动画修复.mb")
        for theme_index,theme_id in enumerate(THEME_IDS):
            modern.controls["uiTheme"].setCurrentIndex(theme_index)
            for width,height in ((760,760),(520,760),(350,712)):
                maya_ui.native.resize(width,height)
                app.processEvents()
                modern.grab().save(str(Path(os.environ["ABC_THEME_SHOTS"])/("queue-%s-%sx%s.png"%(theme_id,width,height))))
        modern.controls["uiTheme"].setCurrentIndex(0)
        preview_q._release()
        modern.running=core._EXPORT_RUNNING=False
        core._BACKGROUND_JOB=None
    modern.batch=old_queue
    modern._queue_refresh()
    modern.controls["body"].setCurrentIndex(0)
    app.processEvents()
    assert modern.controls["export"].isVisible()
    assert not modern.controls["queueFooterHint"].isVisible()
    if os.environ.get("ABC_THEME_SHOTS"):
        before={k:modern._get(k) for k in ("abcOn","hairOn","csvOn")}
        for k in before: modern._set_quiet(k,True)
        modern._sync_enabled()
        modern._set_status("就绪 · 导出 ABC / FBX / CSV")
        for i,theme_id in enumerate(THEME_IDS):
            modern.controls["uiTheme"].setCurrentIndex(i)
            maya_ui.native.resize(760,760);app.processEvents()
            modern.grab().save(str(Path(os.environ["ABC_THEME_SHOTS"])/("overview-%s.png"%theme_id)))
        for k,v in before.items(): modern._set_quiet(k,v)
        modern._sync_enabled()
        modern.controls["uiTheme"].setCurrentIndex(0)
# Only the advanced panel visibility changes, not the remembered controls.
modern._set("abcOn",True)
modern._set("preRollFrames",37)
modern._set("preRollOn",False)
modern._sync_enabled()
assert modern.controls["preOptionsPanel"].isHidden()
modern._set("preRollOn",True)
modern._sync_enabled()
assert not modern.controls["preOptionsPanel"].isHidden()
assert modern._get("preRollFrames")==37
modern._set("preRollOn",False)
modern._set("abcOn",False)
modern._sync_enabled()
modern.controls["shelf"].click()
assert captures[-1] == "shelf"
modern.controls["csvStep"].setValue(3)
assert saved[-1] == ("csvStep", 3)
modern._set("backgroundOn", False)
modern.controls["export"].click()
assert captures[-1]["enable_csv"] is True and captures[-1]["csv_step"] == 3
assert captures[-1]["enable_abc"] is False and captures[-1]["enable_hair_ctrl"] is False
assert captures[-1]["custom_name"] == ""
assert not modern.running and modern.controls["export"].isEnabled()
modern._set("referenceOn", True)
modern._sync_enabled()
assert modern._get("backgroundOn") and not modern.controls["backgroundOn"].isEnabled()
assert modern.controls["referenceSource"].isReadOnly()
assert not modern.controls["referencePath"].isReadOnly()
modern._set("referenceOn", False)
modern._sync_enabled()
assert modern.controls["backgroundOn"].isEnabled()
modern._set("backgroundOn", True)
modern.execute()
assert modern.running and background_events[-1]["csv_step"] == 3
assert not modern.controls["export"].isEnabled()
for done in (1,12,48,60):
    modern._progress_update({"stage":"ABC","done":done,"total":120,"detail":"逐帧导出"})
    assert modern.controls["progress"].value() == round(done/120*1000)
    assert str(done)+"/120" in modern.controls["progressLabel"].text()
assert modern.controls["progress"].isVisible()
modern._progress_update({"stage":"Hair 烘焙","detail":"Maya 内部烘焙"})
assert modern.controls["progress"].minimum() == modern.controls["progress"].maximum() == 0
assert "处理中" in modern.controls["progressLabel"].text()
assert modern.controls["cancelExport"].isEnabled()
modern.controls["cancelExport"].click()
assert core._BACKGROUND_JOB.cancel_requested and not modern.controls["cancelExport"].isEnabled()
modern._background_done(None, "synthetic", "/tmp/synthetic/background.log")
assert not modern.running and modern.controls["export"].isEnabled()
assert "synthetic" in modern.controls["result"].toPlainText()
assert modern.controls["progress"].value() == 0
assert "未完成" in modern.controls["progressLabel"].text()
# Display two independent ranges without mutating the scene or bound preferences.
for key,value in {"timelineMode":1,"startFrame":0,"endFrame":155,"hairOn":True,
                  "hairZeroPreFrame":True}.items():
    modern._set_quiet(key,value)
saved_before_preview = list(saved)
modern._update_preview()
assert modern.controls["hairPreview"].text() == "0 ~ 155 · 156 帧"
assert modern.controls["fbxPreview"].text() == "-1 ~ 155 · 157 帧"
assert modern.controls["fbxNotes"].text() == "含动画开始前一帧；第 -1 帧归零"
modern._set_quiet("hairZeroPreFrame",False)
modern._update_preview()
assert modern.controls["fbxPreview"].text() == "-1 ~ 155 · 157 帧"
assert modern.controls["fbxNotes"].text() == "含动画开始前一帧"
for key,value in {"abcOn":True,"preRollOn":True,"preRollFrames":20}.items():
    modern._set_quiet(key,value)
modern._update_preview()
assert modern.controls["hairPreview"].text() == "0 ~ 155 · 156 帧"
assert modern.controls["fbxPreview"].text() == "-20 ~ 155 · 176 帧"
assert modern.controls["fbxNotes"].text() == "含计划预热前置帧"
modern._set_quiet("endFrame",-1)
modern._update_preview()
assert modern.controls["hairPreview"].text() == "无效帧范围"
assert modern.controls["fbxPreview"].text() == "无效帧范围"
assert modern.controls["fbxNotes"].isHidden()
for key,value in {"timelineMode":0,"abcOn":False,"preRollOn":False,"hairOn":False}.items():
    modern._set_quiet(key,value)
modern._update_preview()
assert modern.controls["fbxPreview"].text() == "未启用"
assert saved == saved_before_preview
# Exact mode uses the same UI workflow; model list is scrollable and persisted.
resolve_real = core.abc_selection.resolve
core.abc_selection.resolve = lambda _cmds, nodes: {"nodes": list(nodes),
    "shapes": [node + "|shape" for node in nodes],
    "roots": ["|actor"]}
modern._set("abcOn", True)
modern.controls["abcExact"].setChecked(True)
assert modern.controls["abcRootPanel"].isHidden()
assert not modern.controls["abcExactPanel"].isHidden()
modern._pick_abc_models()
assert modern.abc_models == ["|actor|face"]
assert modern.controls["abcModelList"].count() == 1
assert "匹配：1" in modern.controls["abcModelCount"].text()
assert modern._capture_export_config()["abc_models"] == ["|actor|face"]
modern.controls["abcExact"].setChecked(False)
assert not modern.controls["abcRootPanel"].isHidden()
assert modern.controls["abcExactPanel"].isHidden()
assert modern.abc_models == ["|actor|face"]
core.abc_selection.resolve = resolve_real
settings.pop("controllers")
settings.pop("csvNode")
saved[:] = []
maya_ui.jobs["SceneOpened"]()
assert modern.controllers == [] and modern._get("csvNode") == modern._csv_default_node()
assert saved == []
maya_ui.jobs["SceneSaved"]()
assert saved[-1]["windowWidth"] == 472 and saved[-1]["windowHeight"] == 682
modern.close()
assert maya_ui.native is None
# Real Qt buttons and real project JSON, not the saved-call stub.
import tempfile
import json
from pathlib import Path
from unittest.mock import patch
with tempfile.TemporaryDirectory() as tmp:
    pref = core.preferences
    core._opt_load, core._opt_save, core._opt_save_many = actual_preferences
    maya_ui.scene = str(Path(tmp) / "old.ma")
    maya_ui.file = lambda **kw: maya_ui.scene
    maya_ui.internalVar = lambda **kw: tmp
    maya_ui.optionVar = lambda **kw: False
    maya_ui.confirmDialog = lambda **kw: "恢复"
    with patch.object(pref, "_project_root", return_value=tmp):
        path = Path(pref._path())
        path.parent.mkdir()
        prior = pref._scene(maya_ui)
        path.write_text(json.dumps({"schema":1,"general":{"abcExact":False,"abcModels":[]},
            "scenes":{prior:{"abcExact":False,"abcModels":[]}}}), encoding="utf-8")
        maya_ui.scene = str(Path(tmp) / "render.ma")
        core.abc_selection.resolve = lambda _cmds,nodes: {
            "nodes":list(nodes),"shapes":[n+"|shape" for n in nodes],"roots":["|actor"]}
        win = adapter.create_modern_window(); win._build()
        win.controls["abcOn"].setChecked(True)
        win.controls["uiTheme"].setCurrentIndex(1)
        assert json.loads(path.read_text())["general"]["uiTheme"]==1
        win.controls["abcExact"].setChecked(True)
        win._pick_abc_models()
        assert json.loads(path.read_text())["general"]["abcModels"] == ["|actor|face"]
        assert json.loads(path.read_text())["general"]["abcExact"] is True
        maya_ui.scene = str(Path(tmp) / "old.ma")
        core.abc_selection.resolve = lambda *_a: (_ for _ in ()).throw(ValueError("未匹配"))
        maya_ui.jobs["SceneOpened"]()
        assert win.controls["abcModelList"].item(0).text() == "[未匹配] |actor|face"
        assert win.controls["abcExact"].isChecked()
        maya_ui.scene = ""
        maya_ui.jobs["NewSceneOpened"]()
        win.close()
        reopened = adapter.create_modern_window(); reopened._build()
        assert reopened.controls["uiTheme"].currentIndex()==1
        assert reopened.property("dqTheme")=="daiqing-light"
        for idx in (3,4):
            reopened.controls["uiTheme"].setCurrentIndex(idx)
            assert json.loads(path.read_text())["general"]["uiTheme"]==idx
            reopened.close()
            reopened = adapter.create_modern_window(); reopened._build()
            assert reopened.controls["uiTheme"].currentIndex()==idx
            assert reopened.property("dqTheme")==THEME_IDS[idx]
        assert reopened.controls["abcExact"].isChecked()
        assert reopened.abc_models == ["|actor|face"]
        assert reopened.controls["abcModelList"].count() == 1
        reopened._clear_abc_models()
        maya_ui.scene = str(Path(tmp) / "old.ma")
        maya_ui.jobs["SceneOpened"]()
        assert reopened.controls["abcModelList"].count() == 0
        reopened.close()
        assert json.loads(path.read_text())["general"]["abcModels"] == []
        core.abc_selection.resolve = resolve_real
    core._opt_load = lambda key, default: settings.get(key, default)
    core._opt_save = lambda key, value: saved.append((key, value))
    core._opt_save_many = lambda values: saved.append(dict(values))
print("Qt exact list project JSON, stale scene, missing nodes, close/reopen and explicit clear PASS")
# Missing Qt host should abandon the incomplete shell, preserve native fallback,
# and keep normal commands from calling any exporter merely by opening a window.
maya_ui.missing_qt = True
native_called = []
ui.ABCExporterWindow._build = lambda self: native_called.append(True) or "fallback"
assert ui.show_export_ui() == "fallback"
assert native_called == [True] and maya_ui.native is None
assert "回退" in maya_ui.warnings[-1]
maya_ui.missing_qt = False
maya_ui.fail_attach = True
assert ui.show_export_ui() == "fallback"
assert native_called == [True, True] and maya_ui.native is None
print("Qt fills native shell and paints canvas at three sizes; fixed footer, shared workflow and native fallback PASS")
