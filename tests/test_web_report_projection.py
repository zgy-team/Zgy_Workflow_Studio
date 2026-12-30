"""Malformed report data must not acquire a plausible summary."""
import copy
import unittest

from workflow_studio.runtime.model import ValidationError
from workflow_studio.runtime.timeline_report import describe
from workflow_studio.web_report_preview import _rows


class ProjectionTests(unittest.TestCase):
    def test_transform_shape_and_rotation(self):
        obj = dict(world_matrix=[0]*16, channels=dict(translate=[0]*3, scale=[1]*3,
                   rotate=[1,0,0,0], rotation_mode="QUATERNION"))
        doc = dict(schema=1, host="blender", execution_mode="background", targets=["Cube"],
                   first_frame=1,last_frame=1,samples=[[obj]])
        self.assertTrue(_rows(doc, "blender", "transform"))
        bads = [dict(samples=[[None]]), dict(targets=["  "]), dict(targets=["a","a"],samples=[[obj,obj]]),
                dict(samples=[[dict(obj,world_matrix=[0]*15)]]), dict(samples=[[dict(obj,world_matrix=[True]*16)]])]
        for key, val in (("rotation_mode","OTHER"), ("rotate",[0,0,0]), ("translate",[0,0,float("inf")])):
            bads.append(dict(samples=[[dict(obj, channels=dict(obj["channels"], **{key:val}))]]))
        for change in bads:
            with self.subTest(change=change), self.assertRaises(ValidationError):
                _rows(dict(doc, **change),"blender","transform")
        maya = copy.deepcopy(doc)
        maya.update(host="maya",targets=["|obj"])
        maya["samples"][0][0]["channels"].update(rotate=[0]*3,rotate_order=0)
        self.assertTrue(_rows(maya,"maya","transform"))
        maya["samples"][0][0]["channels"]["rotate_order"]=True
        with self.assertRaises(ValidationError):
            _rows(maya,"maya","transform")

    def test_scene_verified_needs_bounds(self):
        empty = dict(count=0,names=[],truncated=False)
        scene = dict(schema=1,host="maya",fps=24,meshes=empty,cameras=empty,
                     timeline=dict(status="verified",saved=None))
        with self.assertRaises(ValidationError):
            _rows(scene,"maya","scene")
        scene["timeline"]["status"]="ambiguous"
        self.assertTrue(_rows(scene,"maya","scene"))

    def test_timing_advisory_and_scope(self):
        doc = describe([("a",0,5)],"all_nonempty_action_data_blocks_action_local_not_nla_scene_time",
                       [1,4],None,24)
        doc.update(schema=1,host="blender",extent_outside_comparison=None,playback_status="verified")
        self.assertTrue(_rows(doc,"blender","timing"))
        for change in (dict(extent_outside_comparison=True), dict(playback_range=None),
                       dict(comparison_range=[0,5]), dict(sample=[]),dict(advisory_only=1)):
            with self.subTest(change=change), self.assertRaises(ValidationError):
                _rows(dict(doc, **change),"blender","timing")
