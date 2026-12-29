# -*- coding: utf-8 -*-
"""Portable and drag-installed configuration paths."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_preferences_shelf import PreferencesMock
from abc_hair_exporter import preferences


class ProjectConfigTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.host_pref = self.root / "Maya偏好"
        self.host_pref.mkdir()
        self.host = PreferencesMock(str(self.host_pref))

    def package(self, path, marker=False):
        pkg = path / "abc_hair_exporter"
        pkg.mkdir(parents=True)
        if marker:
            (path / ".abc_hair_exporter_install.json").write_text(json.dumps({
                "owner":"ABC Hair Exporter drag install v1", "version":path.name,
            }), encoding="utf-8")
        return patch.object(preferences, "__file__", str(pkg / "preferences.py"))

    def test_manual_project_owns_config_and_migrates_legacy_without_modifying_it(self):
        old = self.host_pref / preferences._FILENAME
        old_data = {"schema":1, "general":{"outputDir":"已有目录","csvOn":False}, "scenes":{}}
        old.write_text(json.dumps(old_data, ensure_ascii=False), encoding="utf-8")
        old_bytes = old.read_bytes()
        project = self.root / "解压项目 V1.9.1"
        with self.package(project):
            self.assertEqual(preferences.load(self.host, "outputDir", ""), "已有目录")
            self.assertFalse(preferences.load(self.host, "csvOn", True))
            path = project / "config" / preferences._FILENAME
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), old_data)
            self.assertTrue(preferences.save(self.host, {"outputDir":"新目录", "customName":"本场"}))
            self.assertTrue(preferences.reset(self.host))
            self.assertEqual(preferences.load(self.host, "outputDir", ""), "")
            self.assertEqual(preferences.load(self.host, "customName", ""), "")
        self.assertEqual(old.read_bytes(), old_bytes)

    def test_portable_project_path_ignores_old_install_marker(self):
        base = self.root / "ABC_Hair_Exporter"
        with self.package(base / "V1.9.2", marker=True):
            self.assertTrue(preferences.save(self.host, {"csvStep":3, "customName":"场景"}))
            self.assertEqual(preferences._path(), str(base / "V1.9.2" / "config" / preferences._FILENAME))
        self.assertFalse((base / "config").exists())
        with self.package(base / "V1.9.3"):
            self.host.old.clear()
            self.assertEqual(preferences.load(self.host, "csvStep", 1), 1)
            self.assertEqual(preferences.load(self.host, "customName", ""), "")

    def test_existing_installed_config_is_not_overwritten_by_portable_import(self):
        portable = self.root / "portable.json"
        portable.write_text('{"schema":1,"general":{"csvStep":7},"scenes":{}}', encoding="utf-8")
        with self.package(self.root / "ABC_Hair_Exporter" / "V1.9.1", marker=True):
            self.assertTrue(preferences.import_portable(self.host, str(portable)))
            self.assertEqual(preferences.load(self.host, "csvStep", 1), 7)
            self.assertTrue(preferences.save(self.host, {"csvStep":9}))
            self.assertTrue(preferences.import_portable(self.host, str(portable)))
            self.assertEqual(preferences.load(self.host, "csvStep", 1), 9)

    def test_bad_shared_config_does_not_create_empty_local_before_maya_fallback(self):
        project = self.root / "Manual"
        old = self.host_pref / preferences._FILENAME
        old.write_text('{"schema":1,"general":{"csvStep":3},"scenes":{}}', encoding="utf-8")
        bad = self.root / "bad.json"
        bad.write_text('{"schema":999,"broken":true}', encoding="utf-8")
        with self.package(project):
            self.assertTrue(preferences.import_portable(self.host, str(bad)))
            self.assertFalse(Path(preferences._path()).exists())
            self.assertEqual(preferences.load(self.host, "csvStep", 1), 3)

    def test_bad_config_location_does_not_write_back_to_maya_prefs(self):
        project = self.root / "Manual"
        with self.package(project):
            (project / "config").write_text("existing file", encoding="utf-8")
            self.assertFalse(preferences.save(self.host, {"csvStep":2}))
            self.assertIn("设置未能写入磁盘", self.host.warnings[-1])
            self.assertFalse((self.host_pref / preferences._FILENAME).exists())

    def test_reusable_names_survive_untitled_and_scene_switch(self):
        with self.package(self.root / "Portable"):
            self.host.scene = ""
            values = {"controllers":["|rig:ctrl"], "groupPath":"|rig:geo",
                      "hairTarget":"|rig:head", "csvNode":"rig:attrs",
                      "hairCtrlName":"myCube", "customName":"not a reusable filename"}
            self.assertTrue(preferences.save(self.host, values))
            for key in ("controllers","groupPath","hairTarget","csvNode","hairCtrlName"):
                default = [] if key == "controllers" else ""
                self.assertEqual(preferences.load(self.host, key, default), values[key])
            self.host.scene = str(self.root / "shotA.ma")
            self.assertEqual(preferences.load(self.host, "controllers", []), ["|rig:ctrl"])
            self.assertEqual(preferences.load(self.host, "customName", ""), "")
            preferences.save(self.host, {"controllers":["|a:ctrl"]})
            self.host.scene = str(self.root / "shotB.ma")
            preferences.save(self.host, {"controllers":[]})
            self.assertEqual(preferences.load(self.host, "controllers", ["default"]), [])
            self.host.scene = str(self.root / "shotA.ma")
            self.assertEqual(preferences.load(self.host, "controllers", []), ["|a:ctrl"])
            self.host.scene = str(self.root / "shotC.ma")
            self.assertEqual(preferences.load(self.host, "controllers", ["default"]), [])

    def test_v192_scene_config_is_recovered_on_new_scene_and_not_discarded(self):
        with self.package(self.root / "Portable"):
            self.host.scene = str(self.root / "original.ma")
            path = Path(preferences._path())
            path.parent.mkdir()
            scene = preferences._scene(self.host)
            old = {"schema":1,"general":{},"scenes":{scene:{"controllers":["|old:ctrl"],"customName":"original"}}}
            path.write_text(json.dumps(old), encoding="utf-8")
            self.host.scene = str(self.root / "another.ma")
            self.assertEqual(preferences.load(self.host,"controllers",[]), ["|old:ctrl"])
            self.assertEqual(preferences.load(self.host,"customName",""), "")
            for n in range(40):
                self.host.scene = str(self.root / ("shot%d.ma" % n))
                preferences.save(self.host, {"controllers":["|new:ctrl"]})
            self.host.scene = str(self.root / "original.ma")
            self.assertEqual(preferences.load(self.host,"controllers",[]),["|old:ctrl"])
            self.assertEqual(preferences.load(self.host,"customName",""),"original")

    def test_scene_only_exact_settings_promote_to_project_once(self):
        with self.package(self.root / "Portable"):
            self.host.scene = str(self.root / "old.ma")
            old_id = preferences._scene(self.host)
            self.host.scene = str(self.root / "new.ma")
            new_id = preferences._scene(self.host)
            path = Path(preferences._path())
            path.parent.mkdir()
            data = {"schema":1,"general":{},"scenes":{
                old_id:{"abcExact":False,"abcModels":[]},
                new_id:{"abcExact":True,"abcModels":["|渲染|body"]}}}
            path.write_text(json.dumps(data),encoding="utf-8")
            self.assertEqual(preferences.load(self.host,"abcModels",[]),["|渲染|body"])
            self.assertTrue(preferences.load(self.host,"abcExact",False))
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(stored["general"],{"abcExact":True,"abcModels":["|渲染|body"]})
            self.assertEqual(stored["scenes"],data["scenes"])
            self.host.scene = str(self.root / "old.ma")
            preferences.save(self.host,{"customName":"old"})
            self.assertEqual(preferences.load(self.host,"abcModels",[]),["|渲染|body"])
            preferences.save(self.host,{"abcExact":False,"abcModels":[]})
            self.host.scene = str(self.root / "new.ma")
            self.assertEqual(preferences.load(self.host,"abcModels",[]),[])
            self.assertFalse(preferences.load(self.host,"abcExact",True))

    def test_corrupt_config_never_silently_overwritten(self):
        with self.package(self.root / "Portable"):
            path=Path(preferences._path())
            path.parent.mkdir()
            path.write_bytes(b"{invalid")
            self.assertEqual(preferences.load(self.host,"csvStep",1),1)
            self.assertFalse(preferences.save(self.host,{"csvStep":8}))
            self.assertEqual(path.read_bytes(),b"{invalid")

    def test_old_blank_untitled_record_does_not_mask_saved_reference(self):
        with self.package(self.root / "Portable"):
            self.host.scene=str(self.root/"actorA.ma")
            scene=preferences._scene(self.host)
            old={"referenceNode":"actorARN","referenceSource":"A.ma","referenceNamespace":":A","referenceOn":True}
            path=Path(preferences._path());path.parent.mkdir()
            path.write_text(json.dumps({"schema":1,"general":{"referencePath":"render.mb"},
                             "scenes":{scene:old,"__untitled__":{"referenceNode":"","referenceSource":"","referenceNamespace":"","referenceOn":False}}}),encoding="utf-8")
            self.host.scene=""
            for key,value in old.items():
                self.assertEqual(preferences.load(self.host,key,False if key=="referenceOn" else ""),value)
            self.assertTrue(preferences.save(self.host,old))
            data=json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(data["general"]["referenceNode"],"actorARN")
            self.host.scene=str(self.root/"actorB.ma")
            second={"referenceNode":"actorBRN","referenceSource":"B.ma","referenceNamespace":":B","referenceOn":False}
            self.assertTrue(preferences.save(self.host,second))
            self.host.scene=""
            for key,value in second.items():
                self.assertEqual(preferences.load(self.host,key,False if key=="referenceOn" else ""),value)
            self.host.scene=str(self.root/"actorA.ma")
            for key,value in old.items():
                self.assertEqual(preferences.load(self.host,key,False if key=="referenceOn" else ""),value)
            self.assertTrue(preferences.reset(self.host))
            self.assertEqual(preferences.load(self.host,"referenceNode",""),"")

    def test_reference_checkbox_remembered_without_any_picked_rig(self):
        with self.package(self.root / "Portable"):
            self.host.scene=""
            self.assertTrue(preferences.save(self.host,{"referenceOn":True}))
            self.assertTrue(preferences.load(self.host,"referenceOn",False))
            self.host.scene=str(self.root/"new.ma")
            self.assertTrue(preferences.load(self.host,"referenceOn",False))
            self.assertEqual(preferences.load(self.host,"referenceNode",""),"")
