"""Real Blender current-scene and saved background base mesh report."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workflow_studio.templates import build
from workflow_studio.graph import GraphWorkflow
from workflow_studio.compiler import compile_workflow
from workflow_studio.live import compile_live, current_binding, run_live
from workflow_studio.runtime.model import Job
from workflow_studio.runtime.runner import run


def graph(directory, targets=None, source=None, name=None):
    g = build("blender-transforms", dict(directory=str(directory), targets=targets or [], source=str(source or ""))).document()
    g["nodes"] = [row for row in g["nodes"] if row["id"] != "frames"]
    g["edges"] = [row for row in g["edges"] if row["source"] != "frames" and row["target"] != "frames"]
    result = next(row for row in g["nodes"] if row["id"] == "result")
    result["ref"] = "builtin.blender.inspect.mesh-budget@1.0.0"
    if name is not None:
        result["params"]["name"] = name
    return GraphWorkflow.parse(g)


def check(doc, current):
    assert doc["scope"] == "base_mesh_data_not_evaluated_or_exported"
    assert (doc["mesh_object_count"], doc["unique_mesh_count"]) == (3, 2)
    assert [row["object"] for row in doc["objects"]] == ["CubeA", "CubeB", "Triangle"]
    a,b,c = doc["objects"]
    assert a["mesh_index"] == b["mesh_index"] != c["mesh_index"]
    assert a["counts"] == b["counts"] == dict(vertices=8, edges=12, polygons=6, face_corners=24)
    assert c["counts"] == dict(vertices=3, edges=3, polygons=1, face_corners=3)
    assert a["modifiers"] == (2 if current else 1) # unsaved modifier and subdiv are NOT evaluated
    assert a["material_slots"] == 1
    assert doc["object_geometry_totals"] == dict(vertices=19, edges=27, polygons=13, face_corners=51)
    assert doc["unique_geometry_totals"] == dict(vertices=11, edges=15, polygons=7, face_corners=27)
    assert doc["execution_mode"] == ("current_scene" if current else "background")


def main():
    import bpy
    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        bpy.ops.mesh.primitive_cube_add()
        cube = bpy.context.object
        cube.name = "CubeA"
        cube.data.materials.append(bpy.data.materials.new("Material"))
        cube.modifiers.new("Subdivide", "SUBSURF").levels = 2
        b = cube.copy(); b.name = "CubeB"; scene.collection.objects.link(b)
        m = bpy.data.meshes.new("TriangleData")
        m.from_pydata([(0,0,0), (1,0,0), (0,1,0)], [], [(0,1,2)])
        c = bpy.data.objects.new("Triangle",m); scene.collection.objects.link(c)
        empty = bpy.data.objects.new("NotMesh",None); scene.collection.objects.link(empty)
        scene.frame_set(16,subframe=.25); scene.frame_start=11; scene.frame_end=23
        path = root/"source.blend"; bpy.ops.wm.save_as_mainfile(filepath=str(path))
        cube.modifiers.new("Unsaved", "BEVEL")
        layer=bpy.context.view_layer
        for obj in layer.objects:obj.select_set(False)
        for obj in (cube,b,c):obj.select_set(True)
        layer.objects.active=cube
        targets=["CubeA","CubeB","Triangle"]
        sha=hashlib.sha256(path.read_bytes()).hexdigest(); before=current_binding("blender")
        live_dir=root/"live";live_dir.mkdir()
        workflow = graph(live_dir,targets,name="live-counts")
        result=run_live(workflow,"blender")[0]
        check(json.loads(result.read_text()), True)
        assert current_binding("blender")==before and layer.objects.active==cube
        assert len(cube.modifiers)==2 and len(cube.data.vertices)==8
        try:run_live(workflow,"blender")
        except FileExistsError:pass
        else:raise AssertionError("Must not overwrite existing report")
        for target in ["NotMesh","CubeMissing"]:
            try:compile_live(graph(live_dir,[target]),"blender")
            except ValueError:pass
            else:raise AssertionError("Mismatch must reject")
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            try:compile_live(graph(live_dir,targets),"blender")
            except ValueError:pass
            else:raise AssertionError("Edit mode base counts must reject")
        finally:bpy.ops.object.mode_set(mode="OBJECT")
        assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
        saved=graph(root,targets,source=path,name="saved-counts")
        task=compile_workflow(saved).tasks[0]
        output=run(Job.parse(task.draft))[0]
        check(json.loads(output.read_text()), False)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
        try:run(Job.parse(task.draft))
        except FileExistsError:pass
        else:raise AssertionError("Must not overwrite existing report")
        print("PASS: Blender base mesh budget current/saved; shared-data dedup; modifiers excluded; active scene/selection/time/file unchanged; reject mode/non-mesh/missing/existing",flush=True)

if __name__ == "__main__":
    main()
