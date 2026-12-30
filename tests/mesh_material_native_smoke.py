"""Real Blender base material assignment, per-object overrides and current/saved parity."""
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
from workflow_studio.runtime.mesh_material_report import MAX_POLYGONS, MAX_SLOTS, SCOPE

REF="builtin.blender.inspect.mesh-material@1.0.0"
TARGETS=["MaterialA","MaterialB","NoMaterial"]


def graph(directory, targets=None, source=None, name=None):
    g=budget_graph(directory,targets,source,name).document()
    next(row for row in g["nodes"] if row["id"]=="result")["ref"]=REF
    return GraphWorkflow.parse(g)


def make_fixture():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_cube_add();a=bpy.context.object;a.name="MaterialA"
    mesh=a.data;mesh.materials.append(bpy.data.materials.new("Base"))
    mesh.materials.append(None);mesh.materials.append(bpy.data.materials.new("Unused"))
    for poly,index in zip(mesh.polygons,(0,0,1,1,7,0)):poly.material_index=index
    a.modifiers.new("SubdivNotEvaluated","SUBSURF")
    b=a.copy();b.name="MaterialB";bpy.context.scene.collection.objects.link(b)
    b.material_slots[0].link="OBJECT";b.material_slots[0].material=None
    b.material_slots[1].link="OBJECT";b.material_slots[1].material=bpy.data.materials.new("Override")
    bpy.ops.mesh.primitive_cube_add();c=bpy.context.object;c.name="NoMaterial"
    c.data.polygons[0].material_index=2
    return a,b,c


def row_counts(polygons,assigned,empty,no_slot,invalid,slots,empty_slots,unused,object_links):
    return dict(polygons=polygons,assigned_faces=assigned,empty_slot_faces=empty,no_slot_faces=no_slot,
                out_of_range_faces=invalid,slots=slots,empty_slots=empty_slots,unused_slots=unused,object_link_slots=object_links)


def expected_counts(current):
    return (row_counts(6,3,2,0,1,3,1,1,0),
            row_counts(6,5 if current else 2,0 if current else 3,0,1,3,0 if current else 1,1,2),
            row_counts(6,0,0,5,1,0,0,0,0))


def check(doc,current):
    assert doc["scope"]==SCOPE and doc["advisory_only"] is True
    assert doc["mesh_object_count"]==3 and doc["execution_mode"]==("current_scene" if current else "background")
    a,b,c=doc["objects"]
    assert [row["object"] for row in (a,b,c)]==TARGETS
    assert a["mesh"]==b["mesh"]!=c["mesh"]
    counts=expected_counts(current)
    assert tuple(row["counts"] for row in (a,b,c))==counts,doc
    assert a["slots"]==[dict(link="DATA",material="Base",faces=3),dict(link="DATA",material=None,faces=2),dict(link="DATA",material="Unused",faces=0)]
    assert b["slots"]==[dict(link="OBJECT",material="Override" if current else None,faces=3),dict(link="OBJECT",material="Override",faces=2),dict(link="DATA",material="Unused",faces=0)]
    assert c["slots"]==[]
    assert doc["object_material_totals"]=={k:sum(row[k] for row in counts) for k in counts[0]}


def main():
    import bpy
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve()
        a,b,c=make_fixture()
        empty=bpy.data.objects.new("NotMesh",None);bpy.context.scene.collection.objects.link(empty)
        scene=bpy.context.scene;scene.frame_start=11;scene.frame_end=23;scene.frame_set(16,subframe=.25)
        path=root/"source.blend";bpy.ops.wm.save_as_mainfile(filepath=str(path))
        # Actual unsaved object-linked slot differs from the saved scene.
        b.material_slots[0].material=bpy.data.materials["Override"]
        layer=bpy.context.view_layer
        for obj in layer.objects:obj.select_set(False)
        for obj in (a,b,c):obj.select_set(True)
        layer.objects.active=a
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        before=current_binding("blender")
        live_dir=root/"live";live_dir.mkdir()
        workflow=graph(live_dir,TARGETS,name="material-current")
        result=run_live(workflow,"blender")[0];original=result.read_bytes();check(json.loads(original),True)
        assert current_binding("blender")==before and layer.objects.active==a
        assert a.material_slots[0].material.name=="Base" and b.material_slots[0].material.name=="Override"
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
            try:compile_live(graph(live_dir,TARGETS),"blender")
            except ValueError:pass
            else:raise AssertionError("Edit mode must reject")
        finally:bpy.ops.object.mode_set(mode="OBJECT")
        # Real shared data is counted once per selected object for material assignment.
        mesh=bpy.data.meshes.new("LargeShared");mesh.from_pydata([(0,0,0),(1,0,0),(0,1,0)],[],[(0,1,2)]*10001)
        many=[]
        for i in range(MAX_POLYGONS//10001+1):
            obj=bpy.data.objects.new("LargeShared%d"%i,mesh);scene.collection.objects.link(obj);many.append(obj.name)
        try:compile_live(graph(live_dir,many,name="too-many-faces"),"blender")
        except ValueError:pass
        else:raise AssertionError("Aggregate object polygon cap was not enforced")
        over=bpy.data.meshes.new("Slots");large=bpy.data.objects.new("TooManySlots",over);scene.collection.objects.link(large)
        for i in range(MAX_SLOTS+1):over.materials.append(None)
        try:compile_live(graph(live_dir,[large.name],name="too-many-slots"),"blender")
        except ValueError:pass
        else:raise AssertionError("Slot cap was not enforced")
        assert len(list(live_dir.glob("*.json")))==1 and hashlib.sha256(path.read_bytes()).hexdigest()==sha
        task=compile_workflow(graph(root,TARGETS,source=path,name="material-saved")).tasks[0]
        output=run(Job.parse(task.draft))[0];check(json.loads(output.read_text()),False)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
        print("PASS: native Blender base material assignment current/saved, object overrides, empty/no-slot/invalid, caps and no mutation/overwrite",flush=True)

if __name__=="__main__":main()
