"""Real Blender 4.3 legacy active Action transform coverage and inapplicable cases."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(Path(__file__).resolve().parent))
from mesh_budget_native_smoke import graph as budget_graph
from workflow_studio.graph import GraphWorkflow
from workflow_studio.compiler import compile_workflow
from workflow_studio.live import compile_live,current_binding,run_live
from workflow_studio.runtime.model import Job
from workflow_studio.runtime.runner import run
from workflow_studio.runtime.armature_action_report import SCOPE, REASONS, CHANNELS, CHANNEL_COUNTS, COUNTS

REF="builtin.blender.inspect.armature-action@1.0.0"
TARGETS=["RigA","RigB","NoAnimation","NoAction","EmptyAction"]
ODD='Odd"Bone\\Path'


def graph(directory,targets=None,source=None,name=None):
    g=budget_graph(directory,targets,source,name).document()
    next(row for row in g["nodes"] if row["id"]=="result")["ref"]=REF
    return GraphWorkflow.parse(g)


def make_fixture():
    import bpy
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene;layer=bpy.context.view_layer
    def rig(name,bones):
        data=bpy.data.armatures.new(name);obj=bpy.data.objects.new(name,data);scene.collection.objects.link(obj)
        layer.objects.active=obj;obj.select_set(True);bpy.ops.object.mode_set(mode="EDIT")
        for i,(bone_name,deform) in enumerate(bones):
            bone=data.edit_bones.new(bone_name);bone.head=(i,0,0);bone.tail=(i,0,1);bone.use_deform=deform
        bpy.ops.object.mode_set(mode="OBJECT");obj.select_set(False)
        return obj
    a=rig("RigA",[("Root",True),(ODD,False),("Quiet",True)])
    b=rig("RigB",[("Root",True),("Extra",True)])
    rig("NoAnimation",[("Root",True)])
    no_action=rig("NoAction",[("Root",True)]);no_action.animation_data_create()
    empty=rig("EmptyAction",[("Root",True)]);empty.animation_data_create().action=bpy.data.actions.new("Empty")
    action=bpy.data.actions.new("SharedActive");a.animation_data_create().action=action;b.animation_data_create().action=action
    def curve(path,index,keys=()):
        f=action.fcurves.new(path,index=index)
        for n in keys:f.keyframe_points.insert(frame=n,value=n/10)
        return f
    root=a.pose.bones["Root"];odd=a.pose.bones[ODD]
    curve(root.path_from_id("location"),0,(1,3))
    curve(root.path_from_id("location"),1,(2,)).mute=True
    curve(root.path_from_id("rotation_quaternion"),0,(1,2))
    curve(odd.path_from_id("rotation_euler"),2,(1,2,4))
    sample=curve(odd.path_from_id("scale"),0,(1,4));sample.convert_to_samples(start=1,end=4)
    curve(root.path_from_id("scale"),1)
    curve(root.path_from_id("location"),99,(1,))
    curve("location",0,(1,))
    odd["custom"]=0.0;curve(odd.path_from_id()+'["custom"]',0,(1,))
    # Non-active Action, drivers and constraints deliberately present.
    nla=bpy.data.actions.new("NotActive");f=nla.fcurves.new(root.path_from_id("location"),index=2)
    f.keyframe_points.insert(1,0);f.keyframe_points.insert(4,1)
    a.animation_data.nla_tracks.new().strips.new("Different action",1,nla)
    a.animation_data.action=action
    a.driver_add("scale",2)
    root.constraints.new("COPY_LOCATION")
    return a,b


def channel(curves=0,keyed=0,sampled=0,empty=0,muted=0,keys=0,samples=0,bones=0,deform=0):
    return dict(curves=curves,keyed_curves=keyed,sampled_curves=sampled,empty_curves=empty,
                muted_curves=muted,keyframes=keys,samples=samples,keyed_bones=bones,keyed_deform_bones=deform)


def expected(current):
    # convert_to_samples(1,4) stores 3 samples (end exclusive in Blender 4.3).
    a={ch:channel() for ch in CHANNELS}
    a.update(location=channel(3 if current else 2,3 if current else 2,muted=1,
                              keys=4 if current else 3,bones=2 if current else 1,deform=2 if current else 1),
             rotation_euler=channel(1,1,keys=3,bones=1),
             rotation_quaternion=channel(1,1,keys=2,bones=1,deform=1),
             scale=channel(2,sampled=1,empty=1,samples=3))
    b={ch:channel() for ch in CHANNELS}
    b.update(location=channel(2,2,muted=1,keys=3,bones=1,deform=1),
             rotation_quaternion=channel(1,1,keys=2,bones=1,deform=1),scale=channel(1,empty=1))
    zero={ch:channel() for ch in CHANNELS}
    def summarize(channels,other,invalid,keyed,deform,points):
        return dict(action_curves=sum(c["curves"] for c in channels.values())+other+invalid,
                    action_points=points,other_curves=other,invalid_index_curves=invalid,
                    keyed_bones=keyed,keyed_deform_bones=deform,
                    transform_keyframes=sum(c["keyframes"] for c in channels.values()),
                    transform_samples=sum(c["samples"] for c in channels.values()))
    return ((summarize(a,2,1,3 if current else 2,2 if current else 1,15 if current else 14),a),
            (summarize(b,5 if current else 4,1,1,1,15 if current else 14),b),
            (summarize(zero,0,0,0,0,0),zero))


def check(doc,current):
    assert doc["scope"]==SCOPE and doc["advisory_only"] is True
    assert doc["armature_object_count"]==5 and doc["applicable_objects"]==3
    assert doc["execution_mode"]==("current_scene" if current else "background")
    assert [row["object"] for row in doc["objects"]]==TARGETS
    a,b,noanim,noaction,empty=doc["objects"]
    assert a["action"]==b["action"]=="SharedActive" and a["nla_tracks"]==1 and a["drivers"]==1 and a["pose_constraints"]==1
    assert (noanim["status"],noaction["status"])==("no_animation_data","no_active_action")
    assert noanim["counts"] is None and noaction["channels"] is None
    records=expected(current)
    assert tuple((row["counts"],row["channels"]) for row in (a,b,empty))==records,doc
    assert doc["status_counts"]==dict(zip(REASONS,(3,1,1,0)))
    assert doc["applicable_totals"]=={k:sum(c[0][k] for c in records) for k in COUNTS}
    assert doc["channel_totals"]=={ch:{k:sum(c[1][ch][k] for c in records) for k in CHANNEL_COUNTS} for ch in CHANNELS}
    assert doc["stored_points_counted"]==(30 if current else 28)


def main():
    import bpy
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve();a,b=make_fixture()
        scene=bpy.context.scene;scene.frame_start=11;scene.frame_end=23;scene.frame_set(16,subframe=.25)
        source=root/"source.blend";bpy.ops.wm.save_as_mainfile(filepath=str(source))
        # Actual unsaved key on a third bone affects RigA but is an unrelated
        # path for RigB, even though they share the same active Action.
        f=a.animation_data.action.fcurves.new(a.pose.bones["Quiet"].path_from_id("location"),index=0)
        f.keyframe_points.insert(5,.1)
        layer=bpy.context.view_layer
        for obj in layer.objects:obj.select_set(False)
        a.select_set(True);b.select_set(True);layer.objects.active=a
        sha=hashlib.sha256(source.read_bytes()).hexdigest();before=current_binding("blender")
        live=root/"live";live.mkdir();workflow=graph(live,TARGETS,name="action-current")
        result=run_live(workflow,"blender")[0];original=result.read_bytes();check(json.loads(original),True)
        assert current_binding("blender")==before and layer.objects.active==a
        assert a.animation_data.action==b.animation_data.action and len(a.animation_data.action.fcurves)==10
        assert hashlib.sha256(source.read_bytes()).hexdigest()==sha
        try:run_live(workflow,"blender")
        except FileExistsError:pass
        else:raise AssertionError("Existing output must reject")
        assert result.read_bytes()==original
        empty=bpy.data.objects.new("NotArmature",None);scene.collection.objects.link(empty)
        for target in ("NotArmature","Absent"):
            try:compile_live(graph(live,[target]),"blender")
            except ValueError:pass
            else:raise AssertionError("Missing/non-armature must reject")
        bpy.ops.object.mode_set(mode="POSE")
        try:
            try:compile_live(graph(live,TARGETS),"blender")
            except ValueError:pass
            else:raise AssertionError("Pose mode must reject")
        finally:bpy.ops.object.mode_set(mode="OBJECT")
        from unittest.mock import patch
        # Real same Action across two objects; the budget must count both.
        for key,limit in (("MAX_CURVES",19),("MAX_POINTS",29),("MAX_BONES",4)):
            with patch("workflow_studio.runtime.adapters.blender.armature_action_report."+key,limit):
                try:run_live(graph(live,TARGETS,name="over-"+key),"blender")
                except ValueError:pass
                else:raise AssertionError("Aggregate bound was not enforced: "+key)
        assert len(list(live.glob("*.json")))==1 and hashlib.sha256(source.read_bytes()).hexdigest()==sha
        task=compile_workflow(graph(root,TARGETS,source=source,name="action-saved")).tasks[0]
        output=run(Job.parse(task.draft))[0];check(json.loads(output.read_text()),False)
        assert hashlib.sha256(source.read_bytes()).hexdigest()==sha
        print("PASS: native Blender 4.3 legacy active Action coverage current/saved, bounds, no mutation/overwrite",flush=True)

if __name__=="__main__":main()
