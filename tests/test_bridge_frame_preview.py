"""The paired frame projection is data only; no source, destination or DCC reads."""
import unittest
from workflow_studio.bridge_frame_preview import frame_requests, preview_lines
from workflow_studio.templates import build
from workflow_studio.runtime.bridge.protocol import make_snapshot, new_id


def scene(playback=(101,105), fps=30):
    return make_snapshot(new_id(),"未保存场景","",True,"OBJECT",102,list(playback),fps,[])


class FramePreviewTests(unittest.TestCase):
    def test_actual_template_and_no_io_or_graph_mutation(self):
        g=build("blender-fbx",{"source":"Z:/missing.blend","directory":"Z:/missing-output"})
        old=g.document()
        self.assertEqual(frame_requests(g),(("result",None),))
        self.assertIn("宿主播放范围：101 – 105（含首尾，共 5 帧）",preview_lines(frame_requests(g),scene()))
        self.assertEqual(old,g.document())

    def test_nested_composite_uses_real_internal_wire_and_reports_path(self):
        from workflow_studio.graph_composite import compose_graph
        _,g=compose_graph(build("blender-fbx",{"frames":[105,107]}),{"result","frames"},"FBX preview group")
        rows=frame_requests(g)
        self.assertEqual(len(rows),1);self.assertIn("/",rows[0][0]);self.assertEqual(rows[0][1],(105,107))

    def test_disconnected_time_uses_scene_not_unwired_custom_node(self):
        g=build("blender-fbx",{"frames":[5,10]}).document()
        g["edges"]=[e for e in g["edges"] if e["input"]!="timeline"]
        self.assertEqual(frame_requests(g),(("result",None),))

    def test_single_frame_and_explicit_override_not_clamped(self):
        lines=preview_lines(frame_requests(build("blender-fbx",{"frames":[0,0]})),scene(fps=24000/1001))
        self.assertIn("自定义：0 – 0（含首尾，共 1 帧）",lines)
        self.assertTrue(any("超出" in s for s in lines));self.assertTrue(any("0.042 秒" in s for s in lines))

    def test_reject_wrong_host_broken_frame_source_or_reverse_range(self):
        with self.assertRaisesRegex(ValueError,"负起始帧"):
            preview_lines(frame_requests(build("blender-fbx",{"frames":[-1,7]})),scene())
        with self.assertRaises(ValueError):frame_requests(build("maya-fbx"))
        g=build("blender-fbx").document()
        g["edges"]=[e for e in g["edges"] if e["target"]!="frames"]
        with self.assertRaisesRegex(ValueError,"同一 Blender"):frame_requests(g)
        with self.assertRaises(ValueError):frame_requests(build("blender-fbx",{"frames":[7,6]}))
        with self.assertRaisesRegex(ValueError,"不.*取整"):preview_lines((("r",None),),scene((1.25,5)))

    def test_multiple_fbx_obey_their_own_wires(self):
        import copy
        g=build("blender-fbx",{"frames":[2,8]}).document()
        result=next(n for n in g["nodes"] if n["id"]=="result")
        g["nodes"].append(dict(copy.deepcopy(result),id="withoutTimeline"))
        g["edges"].extend(dict(e,target="withoutTimeline") for e in list(g["edges"]) if e["target"]=="result" and e["input"]!="timeline")
        self.assertEqual(dict(frame_requests(g)),{"result":(2,8),"withoutTimeline":None})
