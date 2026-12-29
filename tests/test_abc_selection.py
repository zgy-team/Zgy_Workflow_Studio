# -*- coding: utf-8 -*-
"""DAG-aware test doubles exercise the real command boundary and workflow."""
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from test_exporter import Fake, exp
from test_reference_swap import RefFake
from workflow_studio.runtime.adapters.maya.engine import abc_selection as select, disk_space, resume

A = "|asset|anim:body"
ASH = A + "|anim:bodyShape"
AORIG = A + "|anim:bodyShapeOrig"
ANEST = A + "|anim:button"
ANEST_SH = ANEST + "|anim:buttonShape"
B = "|asset|anim:head"
BSH = B + "|anim:headShape"
HEAVY = "|asset|anim:unused"
HEAVY_SH = HEAVY + "|anim:unusedShape"
OTHER = "|other|other:head"
OTHER_SH = OTHER + "|other:headShape"


class DagFake(Fake):
    def add_scene(self):
        self.estimate_calls = []
        self.selection_calls = []
        self.intermediate = {AORIG}
        self.curve_groups = set()
        self.drift_selection = False
        self.shape_counts = {HEAVY_SH: 1000000}
        for n, k in [
            ("|asset","transform"), (A,"transform"), (ASH,"mesh"), (AORIG,"mesh"),
            (ANEST,"transform"), (ANEST_SH,"mesh"), (B,"transform"),(BSH,"mesh"),
            (HEAVY,"transform"),(HEAVY_SH,"mesh"),("|other","transform"),(OTHER,"transform"),
            (OTHER_SH,"mesh"), ("|asset|anim:camera","transform"),("|asset|anim:camera|cameraShape","camera")]:
            self.add(n,k)
        self.sel = [HEAVY]

    def __init__(self):
        super().__init__()
        self.add_scene()

    def ls(self,*args,**kw):
        if kw.get("shapes"):
            return [n for n,k in self.nodes.items() if k[0] in select.MODEL_TYPES and
                    n.startswith(args[0]+"|") and n not in self.intermediate]
        if args and args[0].startswith("|") and not kw.get("uuid"):
            return [args[0]] if args[0] in self.nodes else []
        return super().ls(*args,**kw)

    def listRelatives(self,n,**kw):
        if kw.get("shapes"):
            return [p for p,kind in self.nodes.items() if p.rsplit("|",1)[0]==n and
                    kind[0] in (select.MODEL_TYPES|{"camera"}) and p not in self.intermediate]
        return super().listRelatives(n,**kw)

    def attributeQuery(self,attr,**kw):
        if attr=="riCurves" and kw.get("exists"):
            return kw.get("node") in self.curve_groups
        return super().attributeQuery(attr,**kw)

    def getAttr(self,plug,**kw):
        if plug.endswith(".intermediateObject"):return plug.rsplit(".",1)[0] in self.intermediate
        if plug.endswith(".riCurves"):return True
        return super().getAttr(plug,**kw)

    def select(self,n=None,**kw):
        self.sel=[] if kw.get("clear") else list(n) if isinstance(n,list) else [n]
        if self.drift_selection and ASH in self.sel:
            self.sel.append(HEAVY_SH)

    def AbcExport(self,**kw):
        self.selection_calls.append((list(self.sel),kw.copy()))
        return super().AbcExport(**kw)

    def polyEvaluate(self,n,**kw):
        self.estimate_calls.append(n)
        return self.shape_counts.get(n,100)
    def polyUVSet(self,*a,**kw):return ["map1"]
    def polyColorSet(self,*a,**kw):return []


class ExactTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.f=DagFake()
        self.d=pathlib.Path(self.t.name)
        self.config=dict(enable_abc=True,abc_exact=True,abc_models=[A,B,ASH],group_name="|asset",
                         output_dir=self.t.name,manual_start=1,manual_end=2,use_auto_timeline=False,
                         add_timestamp=False,enable_zip=False)

    def export(self,**kwargs):
        config=dict(self.config,**kwargs)
        with patch.object(exp,"cmds",self.f),patch.object(exp.mel,"eval",self.f.mel_eval):
            return exp.export_group_to_abc(**config)

    def test_exact_subset_and_native_selection_guard(self):
        old=list(self.f.sel)
        result=self.export()
        self.assertTrue(result[1])
        shapes,kwargs=self.f.selection_calls[0]
        self.assertEqual(shapes,[ASH,BSH]) # no duplicate, nested shape or unused mesh
        self.assertIn('-selection -root "|asset"',kwargs["j"])
        self.assertNotIn(HEAVY,kwargs["j"])
        self.assertNotIn(ANEST,kwargs["j"])
        self.assertEqual(self.f.sel,old)
        self.assertEqual(set(self.f.estimate_calls),{ASH,BSH})
        info=pathlib.Path(result[2]).read_text(encoding="utf-8")
        self.assertIn(ASH,info)
        self.assertIn(BSH,info)
        self.assertNotIn(HEAVY_SH,info)

    def test_parent_with_own_shape_and_selected_child_share_root(self):
        plan=select.resolve(self.f,[A,ANEST,B,ASH])
        self.assertEqual(plan["shapes"],[ASH,ANEST_SH,BSH])
        self.assertEqual(plan["roots"],["|asset"])

    def test_explicit_shape_and_multi_assembly_namespaces(self):
        result=self.export(abc_models=[ASH,OTHER_SH])
        self.assertTrue(result[1])
        shapes,kwargs=self.f.selection_calls[0]
        self.assertEqual(shapes,[ASH,OTHER_SH])
        self.assertIn('-root "|asset" -root "|other"',kwargs["j"])

    def test_empty_missing_group_component_and_non_model_fail_closed(self):
        for picks in ([],[A,"|asset|removed"],["|asset"],[AORIG],[A+".vtx[0]"],["anim:head"],["|asset|*"],["|asset|anim:camera"]):
            with self.subTest(picks=picks):
                self.assertIsNone(self.export(abc_models=picks))
        self.assertEqual(self.f.selection_calls,[])
        self.assertFalse(list(self.d.glob("*.abc")))

    def test_ri_curves_ancestral_group_cannot_flatten_unselected_geometry(self):
        self.f.curve_groups.add("|asset")
        self.assertIsNone(self.export())
        self.assertFalse(self.f.selection_calls)

    def test_native_failure_restores_selection_and_existing_file(self):
        old=list(self.f.sel)
        out=self.d/"shot.abc";out.write_bytes(b"previous")
        self.f.fail_abc=True
        self.assertIsNone(self.export())
        self.assertEqual(self.f.sel,old)
        self.assertEqual(out.read_bytes(),b"previous")

    def test_drift_in_active_selection_rejected_before_native_call(self):
        self.f.drift_selection=True
        self.assertIsNone(self.export())
        self.assertEqual(self.f.sel,[HEAVY])
        self.assertFalse(self.f.selection_calls)

    def test_root_mode_ignores_exact_list_and_keeps_native_flags(self):
        result=self.export(abc_exact=False,abc_models=["|missing"])
        self.assertTrue(result[1])
        shapes,kw=self.f.selection_calls[0]
        self.assertNotIn("-selection",kw["j"])
        self.assertEqual(shapes,[HEAVY])
        self.assertIn(HEAVY_SH,self.f.estimate_calls)

    def test_exact_estimate_excludes_heavy_and_descendants(self):
        with patch.object(exp,"cmds",self.f):
            exact=exp.estimate_export_space(self.config,False)
            root=exp.estimate_export_space(dict(self.config,abc_exact=False),False)
        self.assertEqual(exact["shapes"],2)
        self.assertGreater(root["parts"]["ABC"][1],exact["parts"]["ABC"][1]*10)
        self.assertEqual(self.f.sel,[HEAVY]);self.assertEqual(self.f.t,7)

    def test_shape_changed_after_preflight_aborts_before_abc(self):
        original=self.f.refresh
        def refresh(**flags):
            original(**flags)
            self.f.add(A+"|newShape","mesh")
        self.f.refresh=refresh
        self.assertIsNone(self.export())
        self.assertEqual(self.f.selection_calls,[])

    def test_saved_scene_queue_copies_list_and_validates_paths_without_opening(self):
        self.f.workspace=lambda **kw:self.t.name
        src=self.d/"a.ma";src.write_bytes(b"fixture")
        with patch.object(exp,"cmds",self.f):
            job=exp._prepare_file_job(dict(self.config,enable_abc=True,enable_hair_ctrl=False), str(src), self.t.name)
        self.config["abc_models"].append(HEAVY)
        self.assertEqual(job["config"]["abc_models"],[A,B,ASH])
        self.assertEqual(src.read_bytes(),b"fixture")

    def test_resume_config_and_resolved_shapes_are_part_of_signature(self):
        snapshot=self.d/"scene.mb";snapshot.write_bytes(b"scene")
        job=resume.assign(dict(config=dict(self.config,enable_abc=True),snapshot=str(snapshot),abc_shape_paths=[ASH,BSH]))
        checkpoint=resume.Checkpoint(str(self.d),job,[],lambda *a,**kw:None)
        self.assertEqual(checkpoint.data["signature"]["abc_shape_paths"],[ASH,BSH])
        wrong=dict(job,abc_shape_paths=[ASH,HEAVY_SH])
        with self.assertRaisesRegex(RuntimeError,"不能混用旧断点"):
            resume.Checkpoint(str(self.d),wrong,[],lambda *a,**kw:None)
        wrong=dict(job,config=dict(job["config"],abc_models=[A,HEAVY]))
        with self.assertRaisesRegex(RuntimeError,"不能混用旧断点"):
            resume.Checkpoint(str(self.d),wrong,[],lambda *a,**kw:None)


class ReplacementFake(DagFake,RefFake):
    def __init__(self,root):
        RefFake.__init__(self,root)
        self.add_scene()
        self.sel=["actor:ctrl"]

    def file(self,*args,**kw):
        result=RefFake.file(self,*args,**kw)
        if kw.get("loadReference") and self.no_geometry:
            self.nodes.pop(BSH,None)
        return result


class ReplacementTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=pathlib.Path(self.t.name)
        self.f=ReplacementFake(self.root)
        self.cfg=dict(abc_exact=True,abc_models=[A,B],group_name="|asset",
            use_auto_timeline=True,manual_start=None,manual_end=None,enable_abc=True,
            enable_pre_roll=False,enable_hair_ctrl=False,controllers=[],enable_zip=False,
            add_timestamp=False,output_dir=self.t.name,
            reference_replace=dict(exp.reference_swap.pick(self.f),path=self.f.render))
        self.addCleanup(setattr,exp,"_SOURCE_SCENE_NAME",None)
        self.addCleanup(setattr,exp,"_SOURCE_FPS",None)

    def run_job(self):
        with patch.object(exp,"cmds",self.f),patch.object(exp.mel,"eval",self.f.mel_eval):
            job=exp._prepare_background_job(self.cfg,self.t.name)
            self.assertFalse(self.f.loads)
            path=str(self.root/"job.json")
            exp._write_job_json(path,job)
            return exp._background_worker(path),exp._read_job_json(str(self.root/"result.json"))

    def test_reference_swap_then_exact_selection(self):
        status,res=self.run_job()
        self.assertEqual(status,0,res)
        self.assertEqual(self.f.selection_calls[0][0],[ASH,BSH])
        self.assertEqual([(pathlib.Path(p),rn) for p,rn in self.f.loads],[(pathlib.Path(self.f.render),"actorRN")])
        self.assertEqual((self.root/"animation.ma").read_bytes(),b"original")

    def test_reference_replacement_missing_shape_fails_before_native_export(self):
        self.f.no_geometry=True
        status,res=self.run_job()
        self.assertEqual(status,1,res)
        self.assertIn("没有直接模型形状",res["error"])
        self.assertFalse(self.f.selection_calls)




if __name__=="__main__":
    unittest.main()
