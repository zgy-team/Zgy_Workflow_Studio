"""Pure editor contract: drafts, persistence, launch and structured receipts."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from export_workbench import ValidationError
from export_workbench.editor_model import (EditorStore, new_draft, validate_draft, read_draft, write_draft,
                                          host_specs, preflight, command_text, prepare_run, arguments)
from export_workbench.receipt import write_receipt, verified, validate_request


class EditorModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source=self.root/"scene.blend";self.source.write_bytes(b"synthetic fixture")
        self.output=self.root/"output";self.output.mkdir()
        self.raw=dict(new_draft("blender"),source=str(self.source),output_dir=str(self.output),
                      name="shot",formats=["abc","fbx","zip"],targets=["Body","Head"],frames=[101,103],
                      options={"global_scale":.25,"export_hair":False})

    def test_foreign_paths_draft_roundtrip_without_host_access(self):
        draft=dict(self.raw,source="Z:/shared/scene.blend",output_dir="/other/device/out")
        p=self.root/"profile.json"
        write_draft(p,draft)
        self.assertEqual(read_draft(p),draft)
        with self.assertRaises(ValidationError):
            preflight(draft)
        old=p.read_bytes()
        with self.assertRaises(FileExistsError):
            write_draft(p,self.raw)
        self.assertEqual(p.read_bytes(),old)
        write_draft(p,self.raw,allow_replace=True)
        self.assertEqual(read_draft(p),self.raw)

    def test_draft_rejects_unknown_format_host_option_and_duplicate_json(self):
        for changes in (
            dict(host="unregistered"),dict(formats=["hair-fbx"]),dict(options={"unknown":True}),
            dict(options={"global_scale":float("nan")}),dict(options={"global_scale":10001}),dict(frames=[True,2]),
            dict(targets=["A\nB"]),dict(source="bad\0path"),dict(schema=True),
        ):
            with self.subTest(changes=changes),self.assertRaises((ValidationError,TypeError)):
                validate_draft(dict(self.raw,**changes))
        p=self.root/"duplicate.json";p.write_text('{"schema":1,"schema":1}',encoding="utf8")
        with self.assertRaises(ValidationError):read_draft(p)
        p.write_bytes(b" "*1048577)
        with self.assertRaises(ValidationError):read_draft(p)

    def test_capability_driven_metadata_is_consistent(self):
        specs=host_specs()
        maya=specs["maya"];blender=specs["blender"]
        self.assertEqual(set(maya["target_formats"]),{"abc"})
        self.assertEqual(set(blender["target_formats"]),{"abc","fbx"})
        self.assertIn("hair-fbx",maya["formats"])
        self.assertNotIn("hair-fbx",blender["formats"])
        for cap in specs.values():
            for spec in cap["options"]:
                self.assertLessEqual(set(spec["formats"]),set(cap["formats"]))
                self.assertLessEqual(set(spec["required_for"]),set(cap["formats"]))
                self.assertIn(spec["kind"],{"string","strings","boolean","integer","number"})

    def test_plan_conflicts_and_no_dcc_process(self):
        preview=preflight(self.raw)
        self.assertEqual([p.name for p in preview.outputs],["shot.abc","shot.fbx","shot.zip"])
        self.assertFalse(preview.conflicts)
        collision=preview.outputs[1];collision.write_bytes(b"existing")
        self.assertEqual(preflight(self.raw).conflicts,(collision,))
        with self.assertRaises(FileExistsError):prepare_run(self.raw,"")
        self.assertEqual(collision.read_bytes(),b"existing")

    def test_config_isolated_persistence_and_concurrent_guard(self):
        legacy=self.root/"config"/"abc_hair_exporter_preferences.json"
        legacy.parent.mkdir();legacy.write_bytes(b"legacy-sentinel")
        path=legacy.parent/"workbench_editor"
        first=EditorStore(path);second=EditorStore(path)
        first.load();second.load()
        state=first.defaults();state["draft"]=self.raw;state["executables"]={"blender":"C:/apps/blender.exe"}
        state["drafts"]={"maya":new_draft()};state["last_profile"]="foreign.json";state["theme"]="liquid-light"
        first.save(state)
        self.assertEqual(EditorStore(path).load(),state)
        with self.assertRaises(RuntimeError):second.save(second.defaults())
        self.assertEqual(legacy.read_bytes(),b"legacy-sentinel")

    def test_bad_config_is_preserved(self):
        store=EditorStore(self.root/"store")
        store.directory.mkdir();store.path.write_bytes(b"bad-json")
        with self.assertRaises(ValueError):store.load()
        with self.assertRaises(RuntimeError):store.save(store.defaults())
        self.assertEqual(store.path.read_bytes(),b"bad-json")

    def test_prepare_request_snapshot_and_argv_no_shell(self):
        with patch("export_workbench.editor_model.resolve_program",return_value="C:/test/blender.exe"):
            request=prepare_run(self.raw,"C:/test/blender.exe")
        try:
            self.assertEqual(request.program,"C:/test/blender.exe")
            self.assertEqual(request.args[0],"--background")
            self.assertIn("--disable-autoexec",request.args)
            self.assertEqual(request.args[-2],"--receipt")
            self.assertEqual(request.receipt.parent,request.directory)
            self.assertEqual(read_draft(request.directory/"job.json"),self.raw)
            self.assertEqual(request.env["BLENDER_USER_CONFIG"],str(request.directory/"blender_config"))
            self.assertNotIn("cmd.exe",request.args)
            self.assertFalse(request.receipt.exists())
            self.assertEqual(list(self.output.iterdir()),[])
        finally:request.close()
        self.assertFalse(request.directory.exists())

    def test_receipt_token_files_and_strict_match(self):
        token="a"*32
        p=self.root/"receipt.json"
        output=self.output/"result.abc"
        output.write_bytes(b"test")
        write_receipt(token,p,[output])
        self.assertTrue(verified(token,p,[output]))
        self.assertFalse(verified("b"*32,p,[output]))
        self.assertFalse(verified(token,p,[output,self.output/"other.abc"]))
        with self.assertRaises(ValueError):write_receipt(token,p,[output])
        output.write_bytes(b"")
        self.assertFalse(verified(token,p,[output]))
        p.write_text('{"schema":1,"schema":1,"run_id":"'+token+'","outputs":[]}',encoding="utf8")
        self.assertFalse(verified(token,p,[]))

    def test_command_display_quotes_apostrophe_and_spaces(self):
        cmd=command_text("maya","D:/demo path/job's.json","C:/host path/mayapy.exe",True)
        self.assertTrue(cmd.startswith("& 'C:/host path/mayapy.exe' "))
        self.assertIn("'D:/demo path/job''s.json'",cmd)
        self.assertIn("run_export_job.py",cmd)
