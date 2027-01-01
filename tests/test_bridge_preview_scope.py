"""Pure exact readback identity and graph semantics, without Qt / host SDK."""
import copy
import unittest

from workflow_studio.bridge_preview_scope import connection_identity
from workflow_studio.bridge_target_preview import target_preview_plan, target_requests
from workflow_studio.bridge_frame_preview import frame_preview_plan
from workflow_studio.graph_composite import compose_graph
from workflow_studio.runtime.bridge.protocol import make_snapshot,new_id
from workflow_studio.templates import build
from workflow_studio.model import digest


def snapshot():
    return make_snapshot(new_id(),"Fixture","",True,"OBJECT",1,[1,10],30,["Body"])


class PreviewScopeTests(unittest.TestCase):
    def test_connection_identity_repair_and_metadata_changes(self):
        r=dict(id=new_id(),host="blender",endpoint_id=new_id(),dcc_version="4.3.2",
               capabilities=["scene.snapshot","scene.target-check"],state="paired")
        scope=connection_identity(r)
        self.assertIsNotNone(scope)
        self.assertEqual(connection_identity(dict(r,state="busy")),scope)
        for key,value in (("id",new_id()),("host","maya"),("endpoint_id",new_id()),("dcc_version","5.0"),
                          ("capabilities",["scene.snapshot"])):
            self.assertNotEqual(connection_identity(dict(r,**{key:value})),scope)
        self.assertIsNone(connection_identity(dict(r,capabilities=["scene.target-check"])))

    def test_shared_semantics_same_targets_but_output_params_and_other_wires_change(self):
        s=snapshot()
        raw=build("blender-fbx",{"targets":["Body"],"frames":[2,8]}).document()
        start=target_preview_plan(raw,s)
        self.assertEqual(target_requests(raw,s),start[:2])
        layout=copy.deepcopy(raw);layout["name"]="Rename";layout["nodes"][0]["x"]+=123;layout["edges"].reverse()
        self.assertEqual(target_preview_plan(layout,s),start)
        self.assertEqual(frame_preview_plan(raw)[1],start[2])
        for mutation in ("output","frames","export-name","timeline-edge"):
            changed=copy.deepcopy(raw)
            if mutation=="output":
                next(n for n in changed["nodes"] if n["ref"]=="builtin.context.output@1.0.0")["params"]["directory"]="Z:/different"
            elif mutation=="frames":
                next(n for n in changed["nodes"] if n["id"]=="frames")["params"]["frames"]=[3,8]
            elif mutation=="export-name":
                next(n for n in changed["nodes"] if n["id"]=="result")["params"]["name"]="different"
            else:
                changed["edges"]=[e for e in changed["edges"] if (e["target"],e["input"])!=("result","timeline")]
            with self.subTest(mutation=mutation):
                after=target_preview_plan(changed,s)
                self.assertEqual(after[:2],start[:2]);self.assertNotEqual(after[2],start[2])

    def test_foreign_leaf_and_composite_checkpoint(self):
        raw=build("blender-fbx",{"targets":["Body"],"frames":[1,8]}).document()
        foreign=copy.deepcopy(raw)
        node=next(n for n in build("maya-fbx").document()["nodes"] if n["id"]=="frames")
        foreign["nodes"].append(dict(node,id="foreignTime"))
        with self.assertRaisesRegex(ValueError,"混合 DCC"):target_preview_plan(foreign,snapshot())
        g=build("blender-fbx",{"targets":["Body"],"frames":[1,8]})
        _,nested=compose_graph(g,{"result","frames"},"Target composite")
        rows,checks,basis=target_preview_plan(nested,snapshot())
        self.assertEqual(checks,[{"format":"fbx","name":"Body"}]);self.assertIn("/",rows[0][0])
        # The complete composite definitions are included in the graph basis.
        raw_nested=nested.document()
        raw_nested["name"]="Label only"
        self.assertEqual(target_preview_plan(raw_nested,snapshot())[2],basis)
        composite=raw_nested["composites"][0]
        composite["description"]="Same targets, new pinned definition"
        composite["sha256"]=digest({k:v for k,v in composite.items() if k!="sha256"})
        changed=target_preview_plan(raw_nested,snapshot())
        self.assertEqual(changed[:2],(rows,checks));self.assertNotEqual(changed[2],basis)


if __name__=="__main__":unittest.main()
