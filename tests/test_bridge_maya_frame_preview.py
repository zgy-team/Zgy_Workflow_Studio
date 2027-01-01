"""Maya exact full-scene FBX read-only frame projection contract.

No DCC SDK, export, scene/output path IO or execution is requested.
"""
import copy
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow_studio.bridge_frame_preview import frame_requests, preview_lines, frame_preview_plan
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.templates import build
from workflow_studio.runtime.bridge.protocol import make_snapshot, new_id


def maya_snapshot(playback=(-5, 5), fps=24):
    return make_snapshot(new_id(), "Untitled Maya scene", "", True, "maya",
                         -1.5, list(playback), fps, ["|Character|Body"])


def blender_snapshot(playback=(0, 5), fps=30):
    return make_snapshot(new_id(), "Blender fixture", "", True, "OBJECT",
                         1, list(playback), fps, [])


class MayaFrameProjectionTests(unittest.TestCase):
    def test_exact_template_and_negative_time_is_projection_only(self):
        graph = build("maya-fbx", {"source": "Z:/missing-private.ma",
                                    "directory": "Z:/missing-private-output"})
        before = copy.deepcopy(graph.document())
        # No source/output existence checking or adapter access after loading data.
        original_exists = Path.exists
        def exists(path):
            if "missing-private" in str(path):
                raise AssertionError("unexpected source/output path probe")
            return original_exists(path)
        with patch.object(Path, "exists", exists), \
                patch("workflow_studio.live.run_live", side_effect=AssertionError("unexpected execution")), \
                patch("workflow_studio.runtime.runner.run", side_effect=AssertionError("unexpected background execution")):
            rows = frame_requests(graph, "maya")
            lines = preview_lines(rows, maya_snapshot(), "maya")
        self.assertEqual(rows, (("result", None),))
        self.assertIn("宿主播放范围：-5 – 5（含首尾，共 11 帧）", lines)
        self.assertTrue(any("0.458 秒" in line for line in lines))
        self.assertTrue(any("不执行" in line for line in lines))
        self.assertEqual(graph.document(), before)
        # Old default remains Blender and refuses this Maya graph.
        with self.assertRaises(ValueError):
            frame_requests(graph)

    def test_custom_negative_single_and_entirely_outside_not_clamped(self):
        graph = build("maya-fbx", {"frames": [-8, -8]})
        lines = preview_lines(frame_requests(graph, "maya"), maya_snapshot(), "maya")
        self.assertIn("自定义：-8 – -8（含首尾，共 1 帧）", lines)
        self.assertTrue(any("超出" in line for line in lines))
        self.assertTrue(any("0.042 秒" in line for line in lines))
        with self.assertRaisesRegex(ValueError, "负起始帧"):
            preview_lines(frame_requests(build("blender-fbx", {"frames": [-8, -8]})),
                          blender_snapshot())

    def test_connected_timeline_disconnected_or_null_and_multiple_fbx(self):
        raw = build("maya-fbx", {"frames": [-2, 4]}).document()
        original = next(n for n in raw["nodes"] if n["id"] == "result")
        raw["nodes"].append(dict(copy.deepcopy(original), id="sceneTime"))
        raw["edges"].extend(dict(e, target="sceneTime") for e in list(raw["edges"])
                            if e["target"] == "result" and e["input"] != "timeline")
        self.assertEqual(dict(frame_requests(raw, "maya")),
                         {"result": (-2, 4), "sceneTime": None})
        cut = copy.deepcopy(raw)
        cut["edges"] = [e for e in cut["edges"] if e["input"] != "timeline"]
        self.assertEqual(dict(frame_requests(cut, "maya")),
                         {"result": None, "sceneTime": None})
        self.assertEqual(frame_requests(build("maya-fbx"), "maya"), (("result", None),))

    def test_nested_composite_uses_actual_parameter_binding_and_path(self):
        graph = build("maya-fbx", {"frames": [-12, 6]})
        inner, collapsed = compose_graph(graph, {"frames", "result"}, "Frame core")
        inner_ref = inner["module_id"] + "@" + inner["version"]
        ident = next(n.id for n in collapsed.nodes if n.instance.ref == inner_ref)
        outer, nested = compose_graph(collapsed, {ident, "output"}, "FBX delivery")
        before = copy.deepcopy(nested.document())
        rows = frame_requests(nested, "maya")
        self.assertEqual(len(rows), 1)
        self.assertGreaterEqual(rows[0][0].count("/"), 2)
        self.assertEqual(rows[0][1], (-12, 6))
        self.assertEqual(nested.document(), before)
        changed = copy.deepcopy(before)
        wrapper = next(n for n in changed["nodes"] if n["id"] != "source")
        key = next(p["key"] for p in outer["parameters"] if p["kind"] == "frames")
        wrapper["params"][key] = [-9, 3]
        self.assertEqual(frame_requests(changed, "maya")[0][1], (-9, 3))
        self.assertEqual(nested.document(), before)

    def test_reject_mixed_host_wrong_root_foreign_timeline_missing_binding(self):
        base = build("maya-fbx").document()
        cases = []
        wrong_root = copy.deepcopy(base)
        next(n for n in wrong_root["nodes"] if n["id"] == "source")["params"]["host"] = "blender"
        cases.append(wrong_root)
        foreign_fbx = copy.deepcopy(base)
        foreign_result = next(n for n in build("blender-fbx").document()["nodes"] if n["id"] == "result")
        foreign_fbx["nodes"].append(dict(foreign_result, id="foreignResult"))
        cases.append(foreign_fbx)
        foreign_frames = copy.deepcopy(base)
        next(n for n in foreign_frames["nodes"] if n["id"] == "frames")["ref"] = "builtin.blender.context.frames@1.0.0"
        cases.append(foreign_frames)
        multiple = copy.deepcopy(base)
        multiple["nodes"].append(dict(copy.deepcopy(next(n for n in base["nodes"] if n["id"] == "source")), id="secondSource"))
        cases.append(multiple)
        broken_frames = copy.deepcopy(base)
        broken_frames["edges"] = [e for e in broken_frames["edges"] if e["target"] != "frames"]
        cases.append(broken_frames)
        broken_fbx = copy.deepcopy(base)
        broken_fbx["edges"] = [e for e in broken_fbx["edges"] if not (e["target"] == "result" and e["input"] == "scene")]
        cases.append(broken_fbx)
        for i, raw in enumerate(cases):
            with self.subTest(case=i), self.assertRaises(ValueError):
                frame_requests(raw, "maya")
        with self.assertRaises(ValueError):
            frame_requests(build("blender-fbx"), "maya")
        with self.assertRaises(ValueError):
            frame_requests(build("maya-selection-fbx"), "maya")
        with self.assertRaises(ValueError):
            frame_requests(base, "unknown")

    def test_integer_boundaries_and_wrong_snapshot_host(self):
        for frames in ([3, 2], [False, 7], [1.5, 7], [-1000001, 7]):
            raw = build("maya-fbx").document()
            next(n for n in raw["nodes"] if n["id"] == "frames")["params"]["frames"] = frames
            with self.subTest(frames=frames), self.assertRaises(ValueError):
                frame_requests(raw, "maya")
        rows = frame_requests(build("maya-fbx"), "maya")
        for playback in ((-1.5, 5), (-1000001, 5)):
            with self.subTest(playback=playback), self.assertRaises(ValueError):
                preview_lines(rows, maya_snapshot(playback), "maya")
        with self.assertRaises(ValueError):
            preview_lines(rows, blender_snapshot(), "maya")
        with self.assertRaises(ValueError):
            preview_lines(frame_requests(build("blender-fbx")), maya_snapshot(), "blender")
        lines = preview_lines((("bound", (-1000000, -1000000)),), maya_snapshot(), "maya")
        self.assertIn("自定义：-1000000 – -1000000（含首尾，共 1 帧）", lines)

    def test_semantic_basis_ignores_layout_and_order_but_rejects_same_range_stale_graph(self):
        graph = build("maya-fbx", {"frames": [1, 3]})
        original = frame_preview_plan(graph, "maya")
        raw = graph.document()
        raw["name"] = "Renamed graph"
        raw["nodes"].reverse()
        raw["edges"].reverse()
        raw["nodes"][0]["x"] += 7
        self.assertEqual(frame_preview_plan(raw, "maya"), original)
        changed = copy.deepcopy(raw)
        next(n for n in changed["nodes"] if n["id"] == "output")["params"]["directory"] = "Z:/different"
        current = frame_preview_plan(changed, "maya")
        self.assertEqual(current[0], original[0], "same time projection")
        self.assertNotEqual(current[1], original[1], "changed parameters must not authorize stale graph")
