# -*- coding: utf-8 -*-
"""用 Maya 命令替身验证窗口按钮、场景切换和重开设置，不写 Maya 场景。"""
import os
import tempfile
import unittest
from unittest.mock import patch

from test_exporter import maya  # Initialize the Maya command doubles.
from abc_hair_exporter import ui


class UICommands:
    def __init__(self, root):
        self.root = root
        self.scene = os.path.join(root, "角色 A.ma")
        self.values, self.callbacks = {}, {}
        self.warnings = []

    def __getattr__(self, name):
        def invoke(*args, **flags):
            control = args[0] if args else "{}{}".format(name, len(self.values))
            if flags.get("exists"):
                return control in self.values
            if flags.pop("query", False):
                return self.values[control].get(next(iter(flags)))
            if flags.pop("edit", False):
                self.values[control].update(flags)
            else:
                self.values[control] = dict(flags)
            return control
        return invoke

    def showWindow(self, control):
        return control

    def internalVar(self, **flags):
        return self.root

    def file(self, **flags):
        return self.scene

    def scriptJob(self, listEvents=False, event=None, **kwargs):
        if listEvents:
            return ["SceneOpened", "NewSceneOpened", "SceneSaved", "playbackRangeChanged"]
        name, callback = event
        self.callbacks[name] = callback

    def optionVar(self, **flags):
        return False

    def playbackOptions(self, **flags):
        return 24 if flags.get("maxTime") else 1

    def warning(self, text):
        self.warnings.append(text)

    def change(self, control, attr, value):
        self.values[control][attr] = value
        self.values[control]["changeCommand"](value)

    def objExists(self, node):
        return True


class WorkflowTests(unittest.TestCase):
    def test_controller_pick_in_unsaved_scene_survives_reopen(self):
        with tempfile.TemporaryDirectory() as root:
            commands = UICommands(root)
            commands.scene = ""
            commands.ls = lambda **flags: ["|rig|ctrlA", "|rig|ctrlB"]
            with patch.object(ui.core, "cmds", commands), patch.object(ui.core.preferences, "_project_root", return_value=root):
                dialog = ui.ABCExporterWindow()
                dialog._build()
                dialog._pick_controllers()
                self.assertEqual(dialog.controllers, ["|rig|ctrlA","|rig|ctrlB"])
                dialog.save()
                reopened = ui.ABCExporterWindow()
                reopened._build()
                self.assertEqual(reopened.controllers, dialog.controllers)
                commands.scene = os.path.join(root,"new shot.ma")
                commands.callbacks["SceneOpened"]()
                self.assertEqual(reopened.controllers, dialog.controllers)
                reopened._clear_controllers()
                self.assertEqual(ui.ABCExporterWindow().controllers, [])
                reopened.running = True
                reopened._progress_update({"stage":"CSV","done":12,"total":100,"detail":"读取属性"})
                self.assertEqual(commands.values[reopened.controls["progress"]]["progress"],120)
                self.assertIn("12/100",commands.values[reopened.controls["progressLabel"]]["label"])
                reopened._progress_update({"stage":"FBX","detail":"正在写入"})
                self.assertIn("处理中",commands.values[reopened.controls["progressLabel"]]["label"])
                reopened._progress_finish(None)
                self.assertEqual(commands.values[reopened.controls["progress"]]["progress"],0)

    def test_reference_picker_and_path_persist_even_when_scene_does_not_match(self):
        import types
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            commands = UICommands(root)
            render = str(Path(root) / "render rig.mb")
            Path(render).write_bytes(b"fixture")
            ref = {"node":"actorRN","source":str(Path(root)/"anim.ma"),"namespace":":actor"}
            commands.fileDialog2 = lambda **flags:[render]
            jobs = []
            class Job:
                def __init__(self, config, callback):
                    self.config = config
                    self.log_path = "log"
                def start(self):
                    jobs.append(self.config)
            with patch.object(ui.core,"cmds",commands), patch.object(ui.core.preferences,"_project_root",return_value=root), patch.object(ui.core.reference_swap,"pick",return_value=ref), patch.object(ui.core.reference_swap,"prepare",side_effect=lambda host,request:request), patch.object(ui.core,"_BackgroundJob",Job), patch.object(ui.core,"_BACKGROUND_JOB",None), patch.object(ui.core,"_EXPORT_RUNNING",False), patch.object(ui.core,"_PIPELINE_RUNNING",False):
                dialog = ui.ABCExporterWindow()
                dialog._build()
                dialog._pick_reference()
                dialog._browse_reference()
                commands.change(dialog.controls["referenceOn"],"value",True)
                self.assertTrue(dialog._get("backgroundOn"))
                self.assertFalse(commands.values[dialog.controls["backgroundOn"]]["enable"])
                dialog._set("outputDir",root)
                self.assertEqual(dialog._reference_request(),dict(ref,path=render))
                dialog.save()
                reopened = ui.ABCExporterWindow()
                reopened._build()
                self.assertEqual(reopened._reference_request(),dict(ref,path=render))
                # Even if another addon toggles background off, execute must force the worker.
                reopened._set("backgroundOn",False)
                reopened.execute()
                self.assertEqual(jobs[0]["reference_replace"],dict(ref,path=render))
                ui.core._BACKGROUND_JOB = None
                reopened._unlock_export()
                commands.scene = str(Path(root)/"new.ma")
                commands.callbacks["SceneOpened"]()
                self.assertTrue(reopened._get("referenceOn"))
                self.assertEqual(reopened._get("referenceNode"),"actorRN")
                self.assertEqual(reopened._get("referencePath"),render)
                self.assertIn("未匹配",commands.values[reopened.controls["referenceStatus"]]["label"])
                commands.scene=""
                commands.callbacks["NewSceneOpened"]()
                self.assertTrue(reopened._get("referenceOn"))
                self.assertEqual(reopened._get("referenceSource"),ref["source"])
                reopened.save()
                freshest=ui.ABCExporterWindow();freshest._build()
                self.assertEqual(freshest._reference_request(),dict(ref,path=render))


    def test_queue_auto_next_pause_and_persist_ui_job_settings(self):
        from pathlib import Path
        from abc_hair_exporter.batch_queue import Queue
        with tempfile.TemporaryDirectory() as root:
            commands = UICommands(root)
            sources = [str(Path(root) / ("shot_{}.ma".format(i))) for i in range(3)]
            for path in sources:
                Path(path).write_bytes(b"scene")
            commands.fileDialog2 = lambda **kw: sources
            jobs = []
            class Job:
                def __init__(self,config,callback):
                    self.config=config; self.callback=callback
                    self.process=None;self.log_path=None
                def start(self):
                    self.log_path=str(Path(self.directory)/"export.log")
                    jobs.append(self)
            def prepare(config,source,directory):
                return {"source_file":source,"config":dict(config),"snapshot":str(Path(directory)/"scene.mb")}
            with patch.object(ui.core,"cmds",commands),patch.object(ui.core.preferences,"_project_root",return_value=root),patch.object(ui.core,"_prepare_file_job",side_effect=prepare),patch.object(ui.core,"_BackgroundJob",Job),patch.object(ui.core,"_BACKGROUND_JOB",None),patch.object(ui.core,"_EXPORT_RUNNING",False),patch.object(ui.core,"_PIPELINE_RUNNING",False):
                dialog=ui.ABCExporterWindow()
                dialog._build()
                dialog._set("outputDir",root)
                dialog._set("csvOn",True)
                dialog._set("csvStep",3)
                dialog._set("enableZip",False)
                dialog._queue_add_files()
                self.assertEqual(len(dialog.batch.entries),3)
                self.assertEqual([e.config["csv_step"] for e in dialog.batch.entries],[3,3,3])
                disk=Queue(root)
                self.assertEqual(len(disk.entries),3)
                dialog._set("csvStep",7)
                dialog._queue_start()
                self.assertEqual(len(jobs),1)
                dialog._queue_start()
                self.assertEqual(len(jobs),1)
                jobs[0].callback([None,"a.abc","a_info.txt",None,"a.csv"],"",jobs[0].log_path)
                self.assertEqual(len(jobs),2)
                jobs[0].callback(None,"late",jobs[0].log_path)
                self.assertEqual(len(jobs),2)
                jobs[1].callback(None,"fixture error",jobs[1].log_path)
                self.assertEqual(len(jobs),2)
                self.assertFalse(dialog.running)
                dialog._queue_start()
                self.assertEqual(len(jobs),3)
                self.assertEqual(jobs[2].config["csv_step"],3)
                jobs[2].callback([None,"c.abc","c_info.txt",None,"c.csv"],"",jobs[2].log_path)
                self.assertFalse(dialog.running)
                self.assertEqual([e.state for e in Queue(root).entries],["完成","失败","完成"])

    def test_all_registered_settings_roundtrip_local_file(self):
        from pathlib import Path
        import json
        with tempfile.TemporaryDirectory() as root:
            commands=UICommands(root)
            commands.scene=""
            with patch.object(ui.core,"cmds",commands),patch.object(ui.core.preferences,"_project_root",return_value=root):
                dialog=ui.ABCExporterWindow();dialog._build()
                values={}
                for key,default in dialog.defaults.items():
                    value=(not default if type(default) is bool else (5 if type(default) is int else "local fixture"))
                    if key=="timelineMode":value=1
                    if key=="outputDir":value=root
                    dialog._set(key,value)
                    values[key]=value
                dialog.controllers=["|rig|ctrl"]
                dialog.save()
                for key,value in values.items():
                    self.assertEqual(ui.core._opt_load(key,dialog.defaults[key]),value,key)
                self.assertEqual(ui.core._opt_load("controllers",[]),["|rig|ctrl"])
                path=Path(root)/"config"/ui.core.preferences._FILENAME
                self.assertTrue(path.is_file())
                payload=json.loads(path.read_text(encoding="utf-8"))
                self.assertTrue(set(values)<=set(payload["general"])|set(payload["scenes"]["__untitled__"]))


    def test_empty_maya_can_enqueue_disk_scene_with_saved_reference(self):
        from pathlib import Path
        with tempfile.TemporaryDirectory() as root:
            commands=UICommands(root)
            commands.scene=""
            render=str(Path(root)/"render.mb")
            scene=str(Path(root)/"shot.ma")
            Path(render).write_bytes(b"render")
            Path(scene).write_bytes(b"scene")
            commands.fileDialog2=lambda **flags:[scene]
            with patch.object(ui.core,"cmds",commands),patch.object(ui.core.preferences,"_project_root",return_value=root),patch.object(ui.core.reference_swap,"prepare",side_effect=ValueError("当前未加载源引用")) as live,patch.object(ui.core,"_prepare_file_job",side_effect=lambda config,source,directory:{"config":config,"source_file":source,"snapshot":str(Path(directory)/"scene.mb")}) as disk:
                dialog=ui.ABCExporterWindow();dialog._build()
                for key,value in {"referenceOn":True,"referenceNode":"actorRN","referenceSource":str(Path(root)/"anim.ma"),"referenceNamespace":":actor","referencePath":render,"outputDir":root}.items():
                    dialog._set(key,value)
                dialog._queue_add_current()
                live.assert_called_once()
                self.assertFalse(dialog.batch.entries)
                dialog._queue_add_files()
                self.assertEqual(len(dialog.batch.entries),1)
                self.assertEqual(dialog.batch.entries[0].config["reference_replace"]["node"],"actorRN")
                self.assertEqual(live.call_count,1)
                disk.assert_called_once()

    def test_settings_shelf_and_cross_scene_restore(self):
        with tempfile.TemporaryDirectory() as root:
            commands = UICommands(root)
            with patch.object(ui.core, "cmds", commands), patch.object(ui.core.preferences, "_project_root", return_value=root), patch.object(ui, "install_shelf") as shelf:
                dialog = ui.ABCExporterWindow()
                dialog._build()
                controls = dialog.controls
                self.assertEqual(commands.values[controls["shelf"]]["label"], "添加到工具架")
                commands.values[controls["shelf"]]["command"]()
                shelf.assert_called_once()
                commands.change(controls["csvOn"], "value", True)
                commands.change(controls["abcOn"], "value", False)
                commands.change(controls["customName"], "text", "固定 A")
                commands.change(controls["hairResetCurves"], "value", True)
                commands.change(controls["outputDir"], "text", root)
                self.assertEqual(ui.core._opt_load("customName", ""), "固定 A")
                self.assertEqual(ui.core._opt_load("outputDir", ""), root)
                self.assertTrue(ui.core._opt_load("hairResetCurves", False))
                self.assertFalse(ui.core._opt_load("abcOn", True))

                a = commands.scene
                commands.scene = os.path.join(root, "角色 B.ma")
                commands.callbacks["SceneOpened"]()
                self.assertEqual(dialog._get("customName"), "")
                self.assertFalse(dialog._get("hairResetCurves"))
                self.assertEqual(dialog._get("outputDir"), root)
                self.assertTrue(dialog._get("csvOn"))
                self.assertIn("角色 B", commands.values[controls["filePreview"]]["text"])
                commands.scene = a
                commands.callbacks["SceneOpened"]()
                self.assertEqual(dialog._get("customName"), "固定 A")
                self.assertTrue(dialog._get("hairResetCurves"))

                commands.values[dialog.window]["widthHeight"] = (610, 540)
                dialog.save()
                reopened = ui.ABCExporterWindow()
                reopened._build()
                self.assertEqual(commands.values[reopened.window]["widthHeight"], (610, 540))
                self.assertEqual(reopened._get("customName"), "固定 A")


if __name__ == "__main__":
    unittest.main()
