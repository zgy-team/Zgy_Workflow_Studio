# -*- coding: utf-8 -*-
"""DAG-aware test doubles exercise the real command boundary and workflow."""
import json
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from test_exporter import Fake, exp
from test_reference_swap import RefFake
from test_ui_workflow import UICommands
from abc_hair_exporter import abc_selection as select, disk_space, ui, resume
from abc_hair_exporter.batch_queue import Entry, Queue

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


class ModelUITests(unittest.TestCase):
    def test_pick_persist_reopen_new_scene_and_clear(self):
        with tempfile.TemporaryDirectory() as root:
            cmds=UICommands(root)
            dag=DagFake()
            cmds.scene=""
            cmds.ls=dag.ls
            cmds.nodeType=dag.nodeType
            cmds.getAttr=dag.getAttr
            cmds.listRelatives=dag.listRelatives
            cmds.attributeQuery=dag.attributeQuery
            with patch.object(ui.core,"cmds",cmds),patch.object(ui.core.preferences,"_project_root",return_value=root):
                w=ui.ABCExporterWindow();w._build()
                cmds.change(w.controls["abcExact"],"value",True)
                dag.sel=[A,B];w._pick_abc_models()
                self.assertEqual(w.abc_models,[A,B])
                self.assertEqual(w._capture_export_config()["abc_models"],[A,B])
                self.assertTrue(w._capture_export_config()["abc_exact"])
                self.assertTrue(cmds.values[w.controls["abcExactPanel"]]["manage"])
                dag.sel=[ASH,OTHER_SH];w._add_abc_models()
                self.assertEqual(w.abc_models,[A,B,ASH,OTHER_SH])
                dag.sel=["|asset"];w._pick_abc_models()
                self.assertEqual(w.abc_models,[A,B,ASH,OTHER_SH])
                w.save()
                reopened=ui.ABCExporterWindow();reopened._build()
                self.assertTrue(reopened._exact_abc())
                self.assertEqual(reopened.abc_models,w.abc_models)
                cmds.scene=str(pathlib.Path(root)/"new.ma")
                dag.nodes.pop(ASH)
                cmds.callbacks["SceneOpened"]()
                self.assertEqual(reopened.abc_models,w.abc_models)
                self.assertIn("未匹配",cmds.values[reopened.controls["abcModelCount"]]["label"])
                reopened._clear_abc_models()
                fresh=ui.ABCExporterWindow()
                self.assertEqual(fresh.abc_models,[])
                self.assertEqual(fresh.controllers,[])

    def test_project_exact_list_ignores_stale_scene_settings(self):
        with tempfile.TemporaryDirectory() as root:
            cmds=UICommands(root)
            dag=DagFake()
            cmds.ls=dag.ls
            cmds.nodeType=dag.nodeType
            cmds.getAttr=dag.getAttr
            cmds.listRelatives=dag.listRelatives
            cmds.attributeQuery=dag.attributeQuery
            with patch.object(ui.core,"cmds",cmds),patch.object(ui.core.preferences,"_project_root",return_value=root):
                pref=ui.core.preferences
                scene_a=cmds.scene
                # Older version saved an empty per-scene override before picking in B.
                pref.save(cmds,{"abcExact":False,"abcModels":[]})
                cmds.scene=str(pathlib.Path(root)/"shotB.ma")
                w=ui.ABCExporterWindow();w._build()
                cmds.change(w.controls["abcExact"],"value",True)
                dag.sel=[A,B];w._pick_abc_models()
                cmds.scene=scene_a
                cmds.callbacks["SceneOpened"]()
                self.assertEqual(w.abc_models,[A,B])
                self.assertTrue(w._exact_abc())
                cmds.scene=""
                cmds.callbacks["NewSceneOpened"]()
                w.save()
                reopened=ui.ABCExporterWindow();reopened._build()
                self.assertEqual(reopened.abc_models,[A,B])
                self.assertTrue(reopened._exact_abc())
                reopened._clear_abc_models()
                cmds.scene=scene_a
                cmds.callbacks["SceneOpened"]()
                self.assertEqual(reopened.abc_models,[])
                self.assertEqual(pref.load(cmds,"abcModels",[]),[])

    def test_legacy_empty_override_recovery_is_explicit(self):
        with tempfile.TemporaryDirectory() as root:
            cmds=UICommands(root)
            pref=ui.core.preferences
            with patch.object(ui.core,"cmds",cmds),patch.object(pref,"_project_root",return_value=root):
                path=pathlib.Path(pref._path())
                path.parent.mkdir()
                old={"schema":1,"general":{"abcExact":True,"abcModels":[]},
                     "scenes":{pref._scene(cmds):{"abcExact":True,"abcModels":[A,B]}}}
                path.write_text(json.dumps(old),encoding="utf-8")
                w=ui.ABCExporterWindow();w._build()
                # Old general may have been explicitly cleared; don't resurrect without approval.
                self.assertEqual(w.abc_models,[])
                cmds.confirmDialog=lambda **flags:"取消"
                w._restore_abc_models()
                self.assertEqual(w.abc_models,[])
                cmds.confirmDialog=lambda **flags:"恢复"
                w._restore_abc_models()
                self.assertEqual(w.abc_models,[A,B])
                self.assertEqual(json.loads(path.read_text())["general"]["abcModels"],[A,B])
                self.assertEqual(ui.ABCExporterWindow().abc_models,[A,B])
                w._clear_abc_models()
                w.save()
                self.assertEqual(ui.ABCExporterWindow().abc_models,[])

    def test_failed_write_keeps_explicit_edits_and_retries_after_scene_switch(self):
        with tempfile.TemporaryDirectory() as root:
            cmds=UICommands(root)
            pref=ui.core.preferences
            with patch.object(ui.core,"cmds",cmds),patch.object(pref,"_project_root",return_value=root):
                w=ui.ABCExporterWindow();w._build()
                with patch.object(pref.os,"replace",side_effect=PermissionError("fixture")):
                    cmds.change(w.controls["abcExact"],"value",True)
                    w._save_abc_models([A,B])
                    self.assertEqual(w._exact_dirty,{"abcExact","abcModels"})
                    self.assertIn("尚未保存",cmds.values[w.controls["abcModelPersistence"]]["label"])
                    cmds.scene=""
                    cmds.callbacks["NewSceneOpened"]()
                    self.assertEqual(w.abc_models,[A,B])
                    self.assertTrue(w._exact_abc())
                    self.assertEqual(pref.load(cmds,"abcModels",[]),[])
                w.save()
                self.assertEqual(w._exact_dirty,set())
                reopened=ui.ABCExporterWindow();reopened._build()
                self.assertEqual(reopened.abc_models,[A,B])
                self.assertTrue(reopened._exact_abc())

    def test_unrelated_stale_window_save_cannot_overwrite_project_list(self):
        with tempfile.TemporaryDirectory() as root:
            cmds=UICommands(root)
            pref=ui.core.preferences
            with patch.object(ui.core,"cmds",cmds),patch.object(pref,"_project_root",return_value=root):
                stale=ui.ABCExporterWindow();stale._build()
                pref.save(cmds,{"abcExact":True,"abcModels":[A,B]})
                stale.save()
                self.assertEqual(pref.load(cmds,"abcModels",[]),[A,B])
                self.assertTrue(pref.load(cmds,"abcExact",False))
                stale._reload_scene_settings()
                self.assertEqual(stale.abc_models,[A,B])

    def test_old_config_remains_root_mode(self):
        with tempfile.TemporaryDirectory() as root:
            cmds=UICommands(root)
            with patch.object(ui.core,"cmds",cmds),patch.object(ui.core.preferences,"_project_root",return_value=root):
                ui.core.preferences.save(cmds,{"groupPath":"|some|Geometry"})
                w=ui.ABCExporterWindow();w._build()
                self.assertFalse(w._exact_abc())
                self.assertEqual(w._capture_export_config()["group_name"],"|some|Geometry")


if __name__=="__main__":
    unittest.main()
