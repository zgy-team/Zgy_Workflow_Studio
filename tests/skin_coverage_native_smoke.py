"""Real Blender base deform weight coverage and non-applicable bindings."""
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
from workflow_studio.runtime.skin_coverage_report import (SCOPE, REASONS, MAX_VERTICES,
                                                         MAX_GROUPS, MAX_WEIGHTS, COUNTS)

REF="builtin.blender.inspect.skin-coverage@1.0.0"
TARGETS=["SkinA","SkinB","Unskinned","Multi","Disabled","Missing","Envelope","MaskBinding","NoDeform"]


def graph(directory, targets=None, source=None, name=None):
    g=budget_graph(directory,targets,source,name).document()
    next(row for row in g["nodes"] if row["id"]=="result")["ref"]=REF
    return GraphWorkflow.parse(g)


def make_fixture():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene;layer=bpy.context.view_layer
    def rig(name, names):
        data=bpy.data.armatures.new(name);obj=bpy.data.objects.new(name,data);scene.collection.objects.link(obj)
        layer.objects.active=obj;obj.select_set(True);bpy.ops.object.mode_set(mode="EDIT")
        for i,(bone_name,deform) in enumerate(names):
            b=data.edit_bones.new(bone_name);b.head=(i,0,0);b.tail=(i,0,1);b.use_deform=deform
        bpy.ops.object.mode_set(mode="OBJECT");obj.select_set(False)
        return obj
    rig_a=rig("RigA",[(f"B{i}",True) for i in range(5)]+[("Mask",False)])
    rig_b=rig("RigB",[("B4",True),("B0",False)])
    rig_none=rig("RigNoDeform",[("B0",False)])
    mesh=bpy.data.meshes.new("SharedWeights");mesh.from_pydata([(i,0,0) for i in range(6)],[],[])
    a=bpy.data.objects.new("SkinA",mesh);scene.collection.objects.link(a)
    for group_name in [f"B{i}" for i in range(5)]+["Mask"]:
        a.vertex_groups.new(name=group_name)
    for vertex,group_name,weight in [(0,"B0",1),(1,"B0",.5),(3,"Mask",.9),(4,"B0",0),(5,"B0",.7),(5,"B1",.3)]+[(2,f"B{i}",.2) for i in range(5)]:
        a.vertex_groups[group_name].add([vertex],weight,"REPLACE")
    def bind(obj,target):
        mod=obj.modifiers.new("Rig","ARMATURE");mod.object=target;mod.use_vertex_groups=True;mod.use_bone_envelopes=False;return mod
    bind(a,rig_a)
    # Same actual Mesh weights and group names, but different object modifier
    # targets and deform bone set. Coverage must be computed separately.
    def clone(name,target=None):
        obj=a.copy();obj.name=name;scene.collection.objects.link(obj);obj.modifiers.clear()
        if target is not None:bind(obj,target)
        return obj
    b=clone("SkinB",rig_b)
    clone("Unskinned")
    multi=clone("Multi",rig_a);bind(multi,rig_b)
    disabled=clone("Disabled",rig_a);disabled.modifiers[0].show_render=False
    missing=clone("Missing");bind(missing,None)
    env=clone("Envelope",rig_a);env.modifiers[0].use_bone_envelopes=True
    mask=clone("MaskBinding",rig_a);mask.modifiers[0].vertex_group="Mask"
    clone("NoDeform",rig_none)
    return a,b


def expected_counts(current):
    return (dict(vertices=6,armature_bones=6,deform_bones=5,vertex_groups=6,matched_deform_groups=5,
                 weight_entries=11,positive_deform_entries=10 if current else 9,
                 zero_positive_vertices=1 if current else 2,sum_outside_tolerance_vertices=2 if current else 1,over_four_vertices=1),
            dict(vertices=6,armature_bones=2,deform_bones=1,vertex_groups=6,matched_deform_groups=1,
                 weight_entries=11,positive_deform_entries=1,zero_positive_vertices=5,
                 sum_outside_tolerance_vertices=1,over_four_vertices=0))


def check(doc,current):
    assert doc["scope"]==SCOPE and doc["advisory_only"] is True
    assert doc["mesh_object_count"]==9 and doc["applicable_objects"]==2
    assert doc["execution_mode"]==("current_scene" if current else "background")
    assert [row["object"] for row in doc["objects"]]==TARGETS
    a,b,*other=doc["objects"]
    assert a["mesh"]==b["mesh"] and a["armature"]!=b["armature"]
    counts=expected_counts(current)
    assert (a["counts"],b["counts"])==counts,doc
    assert [row["status"] for row in other]==[REASONS[1],REASONS[2],REASONS[3],REASONS[4],REASONS[5],REASONS[5],REASONS[6]]
    assert all(row["counts"] is None and row["armature"] is None for row in other)
    assert doc["status_counts"]==dict(zip(REASONS,(2,1,1,1,1,2,1)))
    assert doc["applicable_totals"]=={k:sum(row[k] for row in counts) for k in COUNTS}


def main():
    import bpy
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve()
        a,b=make_fixture()
        empty=bpy.data.objects.new("NotMesh",None);bpy.context.scene.collection.objects.link(empty)
        scene=bpy.context.scene;scene.frame_start=11;scene.frame_end=23;scene.frame_set(16,subframe=.25)
        path=root/"source.blend";bpy.ops.wm.save_as_mainfile(filepath=str(path))
        # Actual unsaved base vertex weights differ from the saved scene.
        a.vertex_groups["B0"].add([4],.25,"REPLACE")
        layer=bpy.context.view_layer
        for obj in layer.objects:obj.select_set(False)
        a.select_set(True);b.select_set(True);layer.objects.active=a
        sha=hashlib.sha256(path.read_bytes()).hexdigest();before=current_binding("blender")
        live=root/"live";live.mkdir()
        workflow=graph(live,TARGETS,name="skin-current")
        result=run_live(workflow,"blender")[0];original=result.read_bytes();check(json.loads(original),True)
        assert current_binding("blender")==before and layer.objects.active==a
        assert abs(a.vertex_groups["B0"].weight(4)-.25)<1e-8
        assert a.modifiers[0].object.name=="RigA" and b.modifiers[0].object.name=="RigB"
        assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
        try:run_live(workflow,"blender")
        except FileExistsError:pass
        else:raise AssertionError("Existing output must reject")
        assert result.read_bytes()==original
        for target in ["NotMesh","Absent"]:
            try:compile_live(graph(live,[target]),"blender")
            except ValueError:pass
            else:raise AssertionError("Missing/non-mesh must reject")
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            try:compile_live(graph(live,TARGETS),"blender")
            except ValueError:pass
            else:raise AssertionError("Edit mode must reject")
        finally:bpy.ops.object.mode_set(mode="OBJECT")
        # Actual shared data must be bounded per object even without applicable modifiers.
        large=bpy.data.meshes.new("Large");large.vertices.add(10001);many=[]
        for i in range(MAX_VERTICES//10001+1):
            obj=bpy.data.objects.new("LargeShared%d"%i,large);scene.collection.objects.link(obj);many.append(obj.name)
        try:compile_live(graph(live,many,name="too-many-vertices"),"blender")
        except ValueError:pass
        else:raise AssertionError("Object vertex cap was not enforced")
        group_mesh=bpy.data.meshes.new("Groups");over=bpy.data.objects.new("TooManyGroups",group_mesh);scene.collection.objects.link(over)
        for i in range(MAX_GROUPS+1):over.vertex_groups.new(name="G%d"%i)
        try:compile_live(graph(live,[over.name],name="too-many-groups"),"blender")
        except ValueError:pass
        else:raise AssertionError("Group cap was not enforced")
        # Drive the real weight-reading guard at a small test-only limit: the
        # two applicable shared objects each have 11 entries (22 in total).
        # No fake mesh data or bypass of the normal live publication path.
        from unittest.mock import patch
        with patch("workflow_studio.runtime.adapters.blender.skin_coverage_report.MAX_WEIGHTS",21):
            try:run_live(graph(live,TARGETS,name="too-many-weights"),"blender")
            except ValueError:pass
            else:raise AssertionError("Aggregate weight cap was not enforced")
        assert len(list(live.glob("*.json")))==1 and hashlib.sha256(path.read_bytes()).hexdigest()==sha
        task=compile_workflow(graph(root,TARGETS,source=path,name="skin-saved")).tasks[0]
        output=run(Job.parse(task.draft))[0];check(json.loads(output.read_text()),False)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==sha
        print("PASS: native Blender base skin coverage current/saved, shared mesh distinct deform targets, modes and caps, no mutation/overwrite",flush=True)

if __name__=="__main__":main()
