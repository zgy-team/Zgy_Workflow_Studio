"""回执绑定的只读报告预览；始终使用独立临时场景和输出目录。"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import unittest

import test_report_authoring as fixture


class ReportPreviewTests(unittest.TestCase):
    def setUp(self):
        self.f = fixture.ReportAuthoringTests("runTest")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.w = self.f.w

    def request(self, run, index=0, **extra):
        return dict(action="reportPreview", runId=run, nodeIndex=index, **extra)

    def test_unknown_receipt_invalid_selector_and_no_session(self):
        w = self.w
        with w.serving():
            request = self.request("0"*32)
            self.assertEqual(w.post(request, headers={"X-Studio-Session":""})[0], 403)
            for req in [request, self.request("0"*32, True), self.request("0"*32, -1),
                        self.request("0"*32, path=str(w.scene))]:
                self.assertGreaterEqual(w.post(req)[0], 400)
            self.assertFalse(self.f.q.call("history")["items"])
            self.assertFalse(list(w.outputs.iterdir()))

    def test_failed_report_has_no_preview(self):
        w = self.w
        with w.serving(), w.controlled_child("raise SystemExit(7)"):
            params, _ = self.f.confirm()
            run = self.f.q.call("start", **params)["runId"]
            self.assertEqual(w.terminal_state(run)["status"], "failed")
            self.assertGreaterEqual(w.post(self.request(run))[0], 400)

    @unittest.skipUnless(os.environ.get("ZGY_TEST_BLENDER"), "set ZGY_TEST_BLENDER for real reports")
    def test_native_receipt_preview_read_only_restart_and_changed_artifact(self):
        w = self.w
        w.executable = Path(os.environ["ZGY_TEST_BLENDER"]).resolve(strict=True)
        scene = ("import bpy,sys;bpy.ops.wm.read_factory_settings(use_empty=True);"
                 "bpy.ops.mesh.primitive_cube_add();bpy.context.object.name='Mesh<preview>';"
                 "bpy.context.scene.frame_start=101;bpy.context.scene.frame_end=114;"
                 "bpy.context.scene.render.fps=30;bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])")
        subprocess.run([str(w.executable),"--background","--factory-startup","--disable-autoexec",
                        "--threads","1","--python-exit-code","17","--python-expr",scene,"--",str(w.scene)],
                       cwd=w.root, check=True, timeout=90, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        with w.serving():
            params, out = self.f.confirm()
            run = self.f.q.call("start", **params)["runId"]
            state = w.terminal_state(run, 90)
            self.assertEqual(state["status"], "succeeded", state)
            self.assertTrue(state["receipt"]["verified"])
            self.assertEqual(json.loads(out.read_text(encoding="utf8"))["timeline"]["saved"]["minTime"],101)
        journal = w.root/"drafts"/".execution"
        def snapshot():
            return {p:(hashlib.sha256(p.read_bytes()).digest(),p.stat().st_mtime_ns)
                    for p in [out,w.scene,*journal.rglob("*")] if p.is_file()}
        with w.serving():
            before = snapshot()
            ledger = json.loads((journal/run/"ledger.json").read_text(encoding="utf8"))
            index = next(i for i,n in enumerate(ledger["nodes"]) if n["ref"] == "builtin.blender.inspect.scene@1.1.0")
            req = self.request(run,index)
            preview = w.expect_ok(req)
            self.assertEqual((preview["kind"],preview["host"],preview["runId"],preview["nodeIndex"]),
                             ("scene","blender",run,index))
            self.assertEqual({r["label"]:r["value"] for r in preview["rows"]},
                             {"已保存播放范围":"101 至 114","帧率（FPS）":format(json.loads(out.read_text(encoding="utf8"))["fps"],".8g"),"网格数量":"1","相机数量":"0"})
            self.assertNotIn("Mesh<preview>",str(preview))
            self.assertTrue(all(set(r)=={"label","value"} and isinstance(r["value"],str)
                                for r in preview["rows"]))
            self.assertEqual(w.expect_ok(req), preview)
            self.assertGreaterEqual(w.post(self.request(run, 12))[0],400)
            self.assertEqual([x["runId"] for x in self.f.q.call("history")["items"]],[run])
            self.assertEqual(before,snapshot())
            # 旧记录没有预览凭据时，不从同名产物重新推断成功。
            seal = journal/run/"report-preview.json"
            proof = seal.read_bytes()
            seal.unlink()
            self.assertGreaterEqual(w.post(req)[0],400)
            seal.write_bytes(proof)
            # 以另一个授权目录重开同一历史，只可浏览历史，不可读取旧根目录。
            original_outputs = w.outputs
            try:
                w.outputs = w.root/"other-output"
                w.outputs.mkdir()
                with w.serving():
                    self.assertGreaterEqual(w.post(req)[0],400)
            finally:
                w.outputs = original_outputs
            self.assertEqual(w.expect_ok(req),preview)
            original = out.read_bytes()
            for data in (original.replace(b'101',b'102'),b' '*300000,None):
                if data is None:
                    out.unlink()
                else:
                    self.assertNotEqual(data,original)
                    out.write_bytes(data)
                self.assertGreaterEqual(w.post(req)[0],400)
