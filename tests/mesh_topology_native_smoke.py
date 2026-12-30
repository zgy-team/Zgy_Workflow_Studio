"""Real Blender base topology, known edge incidence and bounded preflight."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mesh_budget_native_smoke import graph as budget_graph
from workflow_studio.graph import GraphWorkflow
from workflow_studio.compiler import compile_workflow
from workflow_studio.live import compile_live,current_binding,run_live
from workflow_studio.runtime.model import Job
from workflow_studio.runtime.runner import run
from workflow_studio.runtime.mesh_topology_report import MAX_ELEMENTS

REF="builtin.blender.inspect.mesh-topology@1.0.0"


def graph(directory, targets=None, source=None, name=None):
    g=budget_graph(directory,targets,source,name).document()
    next(row for row in g["nodes"] if row["id"]=="result")["ref"]=REF
    return GraphWorkflow.parse(g)


def make_fixture():
    """Eight vertices, 8 explicit edges, 3 faces sharing one edge."""
    import bpy
    scene=bpy.context.scene
    mesh=bpy.data.meshes.new("CornerIncidence")
    mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0),(0,-1,0),(0,0,1),(2,0,0),(3,0,0),(4,0,0)],
                     [(0,1),(1,2),(2,0),(0,3),(3,1),(1,4),(4,0),(5,6)],
                     [(0,1,2),(1,0,3),(0,1,4)])
    mesh.update()
    a=bpy.data.objects.new("IncidenceA",mesh);scene.collection.objects.link(a)
    a.modifiers.new("SubdivNotEvaluated","SUBSURF")
    b=a.copy();b.name="IncidenceB";scene.collection.objects.link(b)
    return a,b


def expected_counts(current):
    return dict(vertices=9 if current else 8,edges=8,face_corners=9,
                isolated_vertices=2 if current else 1,unused_edges=1,one_corner_edges=6,
                two_corner_edges=0,excess_corner_edges=1)


def check(doc,current):
    assert doc["scope"]=="base_mesh_edge_corner_incidence_not_manifold_or_evaluated"
    assert doc["advisory_only"] is True
    assert (doc["mesh_object_count"],doc["unique_mesh_count"])==(3,2)
    a,b,c=doc["objects"]
    assert [x["object"] for x in (a,b,c)]==["IncidenceA","IncidenceB","ClosedCube"]
    assert a["mesh_index"]==b["mesh_index"]!=c["mesh_index"]
    assert a["counts"]==b["counts"]==expected_counts(current),doc
    cube=dict(vertices=8,edges=12,face_corners=24,isolated_vertices=0,unused_edges=0,
              one_corner_edges=0,two_corner_edges=12,excess_corner_edges=0)
    assert c["counts"]==cube
    assert doc["unique_topology_totals"]=={k:v+cube[k] for k,v in a["counts"].items()}
    assert doc["execution_mode"]==("current_scene" if current else "background")


def main():
    import bpy
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve()
        bpy.ops.wm.read_factory_settings(use_empty=True)
        a,b=make_fixture()
        bpy.ops.mesh.primitive_cube_add();cube=bpy.context.object;cube.name="ClosedCube"
        empty=bpy.data.objects.new("NotMesh",None);bpy.context.scene.collection.objects.link(empty)
        scene=bpy.context.scene; scene.frame_start=11;scene.frame_end=23;scene.frame_set(16,subframe=.25)
        path=root/"source.blend";bpy.ops.wm.save_as_mainfile(filepath=str(path))
        # Actual unsaved base topology differs, independent of modifier evaluation.
        a.data.vertices.add(1);a.data.update()
        layer=bpy.context.view_layer
        for obj in layer.objects:obj.select_set(False)
        for obj in (a,b,cube):obj.select_set(True)
        layer.objects.active=a
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        before=current_binding("blender");targets=["IncidenceA","IncidenceB","ClosedCube"]
        live_dir=root/"live";live_dir.mkdir()
        workflow=graph(live_dir,targets,name="topo-current")
        result=run_live(workflow,"blender")[0];original=result.read_bytes()
        check(json.loads(original),True)
        assert current_binding("blender")==before and layer.objects.active==a and len(a.data.vertices)==9
        assert len(a.modifiers)==1 and hashlib.sha256(path.read_bytes()).hexdigest()==sha
        try:run_live(workflow,"blender")
        except FileExistsError:pass
        else:raise AssertionError("Existing output must reject")
        assert result.read_bytes()==original
        for target in ["NotMesh","Absent"]:
            try:compile_live(graph(live_dir,[target]),"blender")
            except ValueError:pass
            else:raise AssertionError("Missing/non-mesh must reject")
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            try:compile_live(graph(live_dir,targets),"blender")
            except ValueError:pass
            else:raise AssertionError("Edit mode must reject")
        finally:bpy.ops.object.mode_set(mode="OBJECT")
        # Real oversized Mesh rejected in preflight before topology array traversal.
        large=bpy.data.meshes.new("OverLimit");large.vertices.add(MAX_ELEMENTS+1)
        big=bpy.data.objects.new("TooLarge",large);scene.collection.objects.link(big)
        try:compile_live(graph(live_dir,["TooLarge"],name="oversize"),"blender")
        except ValueError:pass
        else:raise AssertionError("Element cap was not enforced")
        assert not (live_dir/"oversize.json").exists()
        assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
        task=compile_workflow(graph(root,targets,source=path,name="topo-saved")).tasks[0]
        output=run(Job.parse(task.draft))[0]
        check(json.loads(output.read_text()),False)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
        print("PASS: native Blender base topology current/saved, real face-corner incidence, unique mesh sharing, unsaved data, cap rejection, no source mutation/overwrite",flush=True)

if __name__=="__main__":main()
