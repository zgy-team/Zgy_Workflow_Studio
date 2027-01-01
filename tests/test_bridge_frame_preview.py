"""The paired frame projection is data only; no source, destination or DCC reads."""
import unittest
from workflow_studio.bridge_frame_preview import frame_requests, frame_preview_plan, preview_lines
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


class MayaFramePreviewTests(unittest.TestCase):
    @staticmethod
    def maya_scene(playback=(-3,5),fps=30):
        return make_snapshot(new_id(),"未保存场景","",True,"maya",0,list(playback),fps,["|Body"])

    def test_exact_maya_source_time_negative_and_single_frame(self):
        g=build("maya-fbx",{"source":"Z:/missing.ma","directory":"Z:/missing-output"})
        original=g.document();rows=frame_requests(g,"maya")
        self.assertEqual(rows,(("result",None),))
        lines=preview_lines(rows,self.maya_scene(),"maya")
        self.assertIn("宿主播放范围：-3 – 5（含首尾，共 9 帧）",lines)
        self.assertTrue(any("未检查 Maya FBX 插件实际导出" in row for row in lines))
        self.assertIn("按 30 FPS 播放约 0.300 秒",lines)
        self.assertEqual(g.document(),original)
        rows=frame_requests(build("maya-fbx",{"frames":[-5,-5]}),"maya")
        lines=preview_lines(rows,self.maya_scene(),"maya")
        self.assertIn("自定义：-5 – -5（含首尾，共 1 帧）",lines)
        self.assertTrue(any("超出" in row for row in lines))

    def test_missing_timeline_and_nested_wires(self):
        from workflow_studio.graph_composite import compose_graph
        g=build("maya-fbx",{"frames":[-10,2]})
        _,nested=compose_graph(g,{"result","frames"},"Maya FBX preview group")
        rows=frame_requests(nested,"maya")
        self.assertEqual(len(rows),1);self.assertIn("/",rows[0][0]);self.assertEqual(rows[0][1],(-10,2))
        raw=g.document();raw["edges"]=[e for e in raw["edges"] if e["input"]!="timeline"]
        self.assertEqual(frame_requests(raw,"maya"),(("result",None),))

    def test_wrong_host_selection_hair_mixed_foreign_frames_and_sources(self):
        import copy
        with self.assertRaises(ValueError):frame_requests(build("blender-fbx"),"maya")
        with self.assertRaises(ValueError):frame_requests(build("maya-fbx"),"houdini")
        with self.assertRaises(ValueError):frame_requests(build("maya-selection-fbx"),"maya")
        with self.assertRaises(ValueError):preview_lines((("result",None),),scene(),"maya")
        with self.assertRaises(ValueError):preview_lines((("result",None),),self.maya_scene())
        g=build("maya-fbx").document();frames=next(n for n in g["nodes"] if n["id"]=="frames")
        frames["ref"]="builtin.blender.context.frames@1.0.0"
        with self.assertRaisesRegex(ValueError,"混合 DCC"):frame_requests(g,"maya")
        g=build("maya-fbx").document();source=next(n for n in g["nodes"] if n["ref"]=="builtin.maya.scene.source@1.0.0")
        g["nodes"].append(dict(copy.deepcopy(source),id="anotherSource"))
        with self.assertRaisesRegex(ValueError,"唯一"):frame_requests(g,"maya")
        g=build("maya-fbx").document();g["edges"]=[e for e in g["edges"] if e["target"]!="frames"]
        with self.assertRaisesRegex(ValueError,"同一 Maya"):frame_requests(g,"maya")

    def test_invalid_frames_no_automatic_rounding(self):
        for values in ([5,-3],[0.5,4],[-1000001,2]):
            with self.subTest(values=values),self.assertRaises(ValueError):
                frame_requests(build("maya-fbx",{"frames":values}),"maya")
        with self.assertRaisesRegex(ValueError,"不会自动取整"):
            preview_lines((("result",None),),self.maya_scene((.5,4)),"maya")

    def test_semantic_checkpoint_ignores_layout_but_not_real_wire_or_parameter(self):
        g=build("maya-fbx",{"frames":[-4,6]}).document()
        a=frame_preview_plan(g,"maya")
        g["name"]="rename only";g["nodes"][0]["x"]+=12;g["edges"].reverse()
        self.assertEqual(a,frame_preview_plan(g,"maya"))
        source=next(n for n in g["nodes"] if n["ref"]=="builtin.maya.scene.source@1.0.0")
        source["params"]["source"]="D:/new-source.ma"
        b=frame_preview_plan(g,"maya")
        self.assertEqual(a[0],b[0]);self.assertNotEqual(a[1],b[1])
        g["edges"]=[e for e in g["edges"] if e["input"]!="timeline"]
        self.assertNotEqual(b,frame_preview_plan(g,"maya"))
