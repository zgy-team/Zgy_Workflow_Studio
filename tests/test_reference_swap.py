# -*- coding: utf-8 -*-
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_exporter import Fake
from workflow_studio.runtime.adapters.maya.engine import reference_swap as ref, core

class RefFake(Fake):
    def __init__(self, root):
        super().__init__()
        self.root = root
        self.scene = str(root / "animation.ma")
        self.source = str(root / "anim rig.ma")
        self.render = str(root / "render rig.mb")
        self.other = str(root / "other rig.ma")
        for p in (self.scene,self.source,self.render,self.other):
            Path(p).write_bytes(b"original")
        self.records = {"actorRN": [self.source,":actor"],"otherRN":[self.source,":other"]}
        self.success_edits = ["connectAttr anim.output actor:ctrl.rotateX"]
        self.fail_edits = []
        self.add_failure = False
        self.drop_edit = False
        self.no_geometry = False
        self.add("actorRN","reference")
        self.add("otherRN","reference")
        self.add("actor:ctrl","transform")
        self.add("other:ctrl","transform")
        self.sel = ["actor:ctrl"]
        self.loads = []
        self.workspace = lambda *a,**kw: str(root)
        self.evaluationManager = lambda *a,**kw: ["parallel"]

    def referenceQuery(self, node, **kw):
        rn = node if node in self.records else "actorRN" if node=="actor:ctrl" else "otherRN" if node=="other:ctrl" else None
        if kw.get("isNodeReferenced"):
            return bool(rn)
        assert rn, node
        if kw.get("referenceNode"):
            return rn
        if kw.get("isLoaded"):
            return True
        if kw.get("filename"):
            return self.records[rn][0]
        if kw.get("namespace"):
            return self.records[rn][1]
        if kw.get("editStrings"):
            return self.fail_edits[:] if kw.get("failedEdits") else self.success_edits[:]
        raise ValueError(kw)

    def file(self,*args,**kw):
        if kw.get("query"):
            return self.scene
        if kw.get("exportAll"):
            self.events.append(("snapshot",kw))
            Path(args[0]).write_bytes(b"snapshot")
        elif kw.get("open"):
            self.scene = args[0]
            self.events.append(("open",self.scene))
        elif kw.get("loadReference"):
            self.loads.append((args[0],kw["loadReference"]))
            self.records[kw["loadReference"]][0] = args[0]
            if self.add_failure:
                self.fail_edits.append("connectAttr failed")
            if self.drop_edit:
                self.success_edits.clear()
            if not self.no_geometry:
                self.add("renderGeo","transform")
            self.events.append(("replace",args[0]))
        else:
            super().file(*args,**kw)

class ReferenceTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.f = RefFake(self.root)
        self.request = dict(ref.pick(self.f),path=self.f.render)
        self.config = dict(group_name="renderGeo", use_auto_timeline=True,
                           manual_start=None, manual_end=None, output_dir=str(self.root),
                           add_timestamp=False, enable_zip=False, enable_abc=True,
                           enable_hair_ctrl=False, enable_pre_roll=False, controllers=[],
                           reference_replace=self.request)
        self.addCleanup(setattr,core,"_SOURCE_SCENE_NAME",None)
        self.addCleanup(setattr,core,"_SOURCE_FPS",None)

    def test_pick_duplicate_reference_instances_are_not_confused(self):
        self.assertEqual(self.request["node"],"actorRN")
        self.f.sel = ["actor:ctrl","other:ctrl"]
        with self.assertRaisesRegex(ValueError,"多个引用"):
            ref.pick(self.f)
        self.f.sel = ["Geometry"]
        with self.assertRaisesRegex(ValueError,"非引用"):
            ref.pick(self.f)

    def test_reject_stale_source_wrong_extension_missing_and_main_scene(self):
        self.f.records["actorRN"][1] = ":renamed"
        with self.assertRaisesRegex(ValueError,"命名空间"):
            ref.prepare(self.f,self.request)
        self.f.records["actorRN"][1] = ":actor"
        for path in (str(self.root/"absent.ma"), str(self.root/"not-maya.txt"), self.f.scene, self.f.source):
            with self.assertRaises(ValueError):
                ref.prepare(self.f,dict(self.request,path=path))
        with self.assertRaisesRegex(RuntimeError,"后台场景副本"):
            ref.apply(self.f,self.request,str(self.root/"scene.mb"))
        self.assertEqual(self.f.loads, [])

    def run_job(self):
        with patch.object(core,"cmds",self.f),patch.object(core.mel,"eval",self.f.mel_eval):
            job = core._prepare_background_job(self.config,str(self.root))
            self.assertEqual(self.f.loads,[])
            self.assertEqual(self.f.scene,str(self.root/"animation.ma"))
            self.assertNotIn("reference_replace",job["config"])
            self.assertTrue(job["reference_replace"])
            handler = str(self.root/"job.json")
            core._write_job_json(handler,job)
            return core._background_worker(handler),core._read_job_json(str(self.root/"result.json"))

    def test_static_template_valid_without_current_rig_but_live_validation_strict(self):
        with patch.object(self.f,"ls",return_value=[]):
            self.assertEqual(ref.validate_saved(self.request)["node"],"actorRN")
            with self.assertRaises(ValueError):
                ref.prepare(self.f,self.request)
        self.assertEqual(ref.prepare(self.f,self.request)["node"],"actorRN")
        self.assertEqual(self.f.loads,[])

    def test_worker_swaps_exact_reference_before_new_geo_export(self):
        status,result = self.run_job()
        self.assertEqual(status,0,result)
        self.assertEqual([(Path(p),rn) for p,rn in self.f.loads],[(Path(self.f.render),"actorRN")])
        self.assertEqual(self.f.records["otherRN"][0],self.f.source)
        self.assertLess([e[0] for e in self.f.events].index("replace"),[e[0] for e in self.f.events].index("abc"))
        self.assertEqual(Path(result["result"][1]).name,"animation.abc")
        info=Path(result["result"][2]).read_text(encoding="utf-8")
        self.assertIn(self.f.render,info)
        self.assertIn("actorRN",info)
        self.assertIsNone(core._BACKGROUND_REFERENCE_REPLACE)
        for p in (self.f.source,self.f.render,str(self.root/"animation.ma")):
            self.assertEqual(Path(p).read_bytes(),b"original")

    def test_new_failed_edits_stop_before_any_output(self):
        self.f.add_failure=True
        code,result=self.run_job()
        self.assertEqual(code,1)
        self.assertIn("失败的引用编辑",result["error"])
        self.assertFalse(any(e[0]=="abc" for e in self.f.events))

    def test_lost_applied_edits_stop(self):
        self.f.drop_edit=True
        code,result=self.run_job()
        self.assertEqual(code,1)
        self.assertIn("未保留",result["error"])
        self.assertFalse(any(e[0]=="abc" for e in self.f.events))

    def test_missing_replacement_target_stops(self):
        self.f.no_geometry=True
        code,result=self.run_job()
        self.assertEqual(code,1)
        self.assertIn("ABC 根节点",result["error"])
        self.assertFalse(any(e[0]=="abc" for e in self.f.events))
