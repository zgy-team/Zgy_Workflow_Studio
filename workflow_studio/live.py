"""Explicit, main-thread current-scene execution. Never opens or saves a scene.

A deliberately small whitelist of reviewed, non-destructive executors. File
source nodes in this mode are bound to the current scene, not to their paths.
No fallback to offline execution.
"""
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
import json,math,os,tempfile,threading
from .graph import GraphWorkflow,migrate_workflow
from .model import Registry,Composite,Workflow
from .graph_composite import flatten_graph
from .runtime.model import ValidationError,RESERVED
from .runtime.geometry_snapshot import verify_obj
from .runtime.timeline_report import describe

LIVE_FORMATS=frozenset(("scene-report","timing-report","obj-snapshot","fbx","selection-fbx","abc","transform-report","mesh-budget-report","mesh-topology-report","mesh-material-report","skin-coverage-report","armature-action-report"))

@dataclass(frozen=True)
class LiveBinding:
    host:str
    source_name:str
    scene_label:str
    dirty:object
    selection:tuple
    frame:float
    identity:tuple
    playback:tuple

@dataclass(frozen=True)
class LiveTask:
    host:str
    node_id:str
    format:str
    name:str
    path:Path
    targets:tuple=()
    frames:object=None

@dataclass(frozen=True)
class LivePlan:
    binding:LiveBinding
    tasks:tuple
    conflicts:tuple
    @property
    def outputs(self):return tuple(task.path for task in self.tasks)

def maya_available(host):
    if host!="maya":return False
    try:
        import maya.cmds as cmds
        return not cmds.about(batch=True)
    except (ImportError,RuntimeError,AttributeError):return False

def _main_thread():
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("Current scene execution requires the DCC main thread")

def current_binding(host):
    _main_thread()
    if host=="maya":
        import maya.cmds as cmds
        raw=cmds.file(q=True,sceneName=True) or ""
        name=Path(raw).name if raw else "untitled"
        return LiveBinding(host,name,raw or "Untitled Maya scene",bool(cmds.file(q=True,modified=True)),
                           tuple(cmds.ls(selection=True,long=True) or []),float(cmds.currentTime(q=True)),(raw,),
                           (cmds.playbackOptions(q=True,minTime=True),cmds.playbackOptions(q=True,maxTime=True)))
    if host=="blender":
        import bpy
        scene=bpy.context.scene;layer=bpy.context.view_layer
        if scene is None or layer is None or bpy.context.mode!="OBJECT":
            raise ValidationError("Switch Blender to Object Mode before current scene execution")
        raw=bpy.data.filepath or "";name=Path(raw).name if raw else "untitled"
        return LiveBinding(host,name,(raw or "Untitled Blender file")+" / "+scene.name,(True if bpy.data.is_dirty else None if bpy.app.background else False),
                           tuple(o.name for o in bpy.context.selected_objects),float(scene.frame_current)+float(scene.frame_subframe),
                           (raw,scene.as_pointer(),layer.as_pointer()),(scene.frame_start,scene.frame_end))
    raise ValidationError("Current scene execution is available only inside Maya or Blender")

def _portable_name(name):
    if (not isinstance(name,str) or not name or len(name)>100 or name!=name.strip() or name.endswith(".")
        or name in (".","..") or any(c in name for c in '<>:"/\\|?*') or any(ord(c)<32 for c in name)
        or name.split(".")[0].upper() in RESERVED):
        raise ValidationError("Invalid portable output name")
    return name

def _resolve(task):
    if task.format=="obj-snapshot":
        if task.host=="maya":
            from .runtime.adapters.maya.geometry_snapshot import resolve_targets
        else:
            from .runtime.adapters.blender.geometry_snapshot import resolve_targets
        resolve_targets(task)
    elif task.format=="transform-report":
        from .runtime.transform_report import adapter
        adapter(task.host).resolve_targets(task.targets)
    elif task.format=="mesh-budget-report":
        from .runtime.adapters.blender.mesh_budget_report import resolve_targets
        resolve_targets(task)
    elif task.format=="armature-action-report":
        from .runtime.adapters.blender.armature_action_report import resolve_targets
        resolve_targets(task)
    elif task.format=="skin-coverage-report":
        from .runtime.adapters.blender.skin_coverage_report import resolve_targets
        resolve_targets(task)
    elif task.format=="mesh-material-report":
        from .runtime.adapters.blender.mesh_material_report import resolve_targets
        resolve_targets(task)
    elif task.format=="mesh-topology-report":
        from .runtime.adapters.blender.mesh_topology_report import resolve_targets
        resolve_targets(task)

    elif task.format=="abc":
        if task.host=="maya":
            from .runtime.adapters.maya.alembic_live import resolve_targets
            resolve_targets(task.targets)
        else:_blender_fbx_targets(task)
    elif task.format=="selection-fbx":
        from .runtime.adapters.maya.fbx import resolve_targets
        resolve_targets(task.targets)
    elif task.format=="fbx" and task.host=="blender":
        _blender_fbx_targets(task)

def _blender_fbx_targets(task):
    import bpy
    layer=bpy.context.view_layer;objects=[]
    for name in task.targets:
        obj=layer.objects.get(name)
        if obj is None or not obj.visible_get(view_layer=layer) or obj.hide_select:
            raise ValidationError("Object is missing or not selectable in current view layer: "+name)
        objects.append(obj)
    return objects

def compile_live(workflow,host,*,binding=None,validate_targets=True):
    binding=binding if binding is not None else current_binding(host)
    if binding.host!=host:raise ValidationError("Current DCC mismatch")
    g=migrate_workflow(workflow) if isinstance(workflow,Workflow) else GraphWorkflow.parse(workflow.document() if isinstance(workflow,GraphWorkflow) else workflow)
    reg=Registry(g.composites)
    if any(isinstance(reg.get(n.instance.ref),Composite) and reg.get(n.instance.ref).graph for n in g.nodes):
        g,_=flatten_graph(g);reg=Registry(g.composites)
    nodes={n.id:n for n in g.nodes};incoming={(e.target,e.input):e for e in g.edges}
    roots=[n for n in g.nodes if getattr(reg.get(n.instance.ref),"executor","")=="context.scene"]
    if len(roots)!=1:raise ValidationError("Current scene mode requires exactly one scene source")
    values={};tasks=[];seen=set()
    for ident in g.order():
        inst=nodes[ident].instance;spec=reg.get(inst.ref);p=inst.params
        if isinstance(spec,Composite) or not reg.enabled(inst.ref) or host not in spec.hosts:
            raise ValidationError("Unsupported current-scene node: "+spec.label)
        connected={}
        for port in spec.inputs:
            edge=incoming.get((ident,port.name))
            if edge is None:
                if port.required:raise ValidationError("Missing input: "+spec.label+" / "+port.name)
                continue
            if (edge.source,edge.output) not in values:raise ValidationError("Unsupported current-scene connection")
            connected[port.artifact]=values[(edge.source,edge.output)]
        if spec.executor=="context.scene":
            if p["host"]!=host:raise ValidationError("Scene source must match current DCC")
            values[(ident,spec.outputs[0].name)]=binding
            continue
        if connected.get("Scene")!=binding:raise ValidationError("Connect the current scene source")
        if spec.executor=="context.output":
            directory=Path(p["directory"])
            if not directory.is_absolute() or not directory.is_dir():raise ValidationError("Choose an existing absolute output directory")
            value=(directory.resolve(),p["name"] or Path(binding.source_name).stem)
        elif spec.executor=="context.selection":
            value=tuple(p["targets"] or binding.selection)
            if len(value)!=len(set(value)):raise ValidationError("Duplicate selection")
        elif spec.executor=="context.frames":
            value=tuple(p["frames"]) if p["frames"] is not None else None
            if value is not None and value[0]>value[1]:raise ValidationError("Invalid frame range")
        elif spec.executor=="export.cli" and spec.format_id in LIVE_FORMATS:
            if p.get("options") or p.get("zip"):raise ValidationError("Advanced options and ZIP not supported in current scene mode")
            directory,base=connected["OutputLocation"];name=_portable_name(p.get("name") or base+spec.suffix)
            fmt=spec.format_id;targets=connected.get("Selection",());frames=connected.get("FrameRange")
            if fmt=="obj-snapshot":
                if not targets:raise ValidationError("Select one or more exact meshes in the current scene")
                if frames is None:
                    frame=binding.frame
                    if not math.isfinite(frame) or int(frame)!=frame or abs(frame)>1000000:
                        raise ValidationError("Specify one integer OBJ frame")
                    frames=(int(frame),int(frame))
                if frames[0]!=frames[1]:raise ValidationError("OBJ snapshot needs one explicit frame")
                if host=="maya" and any(not x.startswith("|") for x in targets):raise ValidationError("Maya OBJ requires full DAG transforms")
            elif fmt=="armature-action-report":
                from .runtime.armature_action_report import validate_request
                if host!="blender":raise ValidationError("Armature Action coverage supports Blender only")
                validate_request(targets,frames)
            elif fmt=="skin-coverage-report":
                from .runtime.skin_coverage_report import validate_request
                if host!="blender":raise ValidationError("Base skin coverage supports Blender only")
                validate_request(targets,frames)
            elif fmt=="mesh-material-report":
                from .runtime.mesh_material_report import validate_request
                if host!="blender":raise ValidationError("Base material assignment supports Blender only")
                validate_request(targets,frames)
            elif fmt=="mesh-topology-report":
                from .runtime.mesh_topology_report import validate_request
                if host!="blender":raise ValidationError("Base topology supports Blender only")
                validate_request(targets,frames)
            elif fmt=="mesh-budget-report":
                from .runtime.mesh_budget_report import validate_request
                if host!="blender":raise ValidationError("Mesh budget supports Blender only")
                validate_request(targets,frames)
            elif fmt=="transform-report":
                from .runtime.transform_report import validate_request
                if frames is None:
                    frame=binding.frame
                    if not math.isfinite(frame) or int(frame)!=frame or abs(frame)>1000000:raise ValidationError("Specify integer transform sample frames")
                    frames=(int(frame),int(frame))
                validate_request(targets,frames)
                if host=="maya" and any(not x.startswith("|") for x in targets):raise ValidationError("Maya transform sampling needs full DAG paths")
            elif fmt in ("fbx","selection-fbx","abc"):
                if fmt in ("selection-fbx","abc") or host=="blender":
                    if not targets:raise ValidationError("Select exact geometry or FBX targets in the current scene")
                elif targets:raise ValidationError("Use selected-object FBX for explicit targets")
                if frames is None:
                    lo,hi=binding.playback
                    if any(not math.isfinite(f) or int(f)!=f or abs(f)>1000000 for f in (lo,hi)) or lo>hi:
                        raise ValidationError("Specify an integer export frame range")
                    frames=(int(lo),int(hi))
            elif targets or (fmt=="scene-report" and frames is not None):
                raise ValidationError("Current scene report does not accept those inputs")
            path=directory/(name+(".obj" if fmt=="obj-snapshot" else ".fbx" if fmt in ("fbx","selection-fbx") else ".abc" if fmt=="abc" else ".json"))
            key=os.path.normcase(str(path)).casefold()
            if key in seen:raise ValidationError("Two nodes target the same output")
            seen.add(key);task=LiveTask(host,ident,fmt,name,path,targets,frames)
            if validate_targets:_resolve(task)
            tasks.append(task);continue
        else:
            raise ValidationError("Not supported in current scene mode: "+spec.label+"; choose background mode")
        values[(ident,spec.outputs[0].name)]=value
    if not tasks:raise ValidationError("Add an executable current-scene command")
    return LivePlan(binding,tuple(tasks),tuple(t.path for t in tasks if os.path.lexists(t.path)))

def _maya_geometry(task,path):
    import maya.cmds as cmds
    import maya.api.OpenMaya as om
    from .runtime.adapters.maya.geometry_snapshot import export_current
    selection=om.MGlobal.getActiveSelectionList();frame=cmds.currentTime(q=True)
    try:
        if task.format=="obj-snapshot":export_current(task,path)
        elif task.format=="abc":
            from .runtime.adapters.maya.alembic_live import export_current as abc
            abc(task,path)
        else:
            from .runtime.adapters.maya.fbx import export_current as fbx
            fbx(task.targets,task.frames,task.format=="selection-fbx",path,live=True)
    finally:
        try:
            if cmds.currentTime(q=True)!=frame:cmds.currentTime(frame,edit=True)
        finally:om.MGlobal.setActiveSelectionList(selection,om.MGlobal.kReplaceList)

def _blender_geometry(task,path):
    import bpy
    from .runtime.adapters.blender.geometry_snapshot import export_current
    scene=bpy.context.scene;layer=bpy.context.view_layer
    frame=scene.frame_current;subframe=scene.frame_subframe;active=layer.objects.active
    selected=tuple(o for o in layer.objects if o.select_get(view_layer=layer))
    old_range=(scene.frame_start,scene.frame_end)
    try:
        if task.format=="obj-snapshot":export_current(task,path)
        else:
            targets=_blender_fbx_targets(task)
            for obj in layer.objects:obj.select_set(False,view_layer=layer)
            for obj in targets:obj.select_set(True,view_layer=layer)
            layer.objects.active=targets[0]
            if {obj.name for obj in bpy.context.selected_objects}!=set(task.targets):raise ValidationError("FBX selection does not match")
            start,end=task.frames;scene.frame_end=max(scene.frame_end,end,start);scene.frame_start=start;scene.frame_end=end
            if (scene.frame_start,scene.frame_end)!=(start,end):raise ValidationError("Host rejected FBX range")
            if task.format=="abc":
                result=bpy.ops.wm.alembic_export(filepath=str(path),selected=True,start=start,end=end,
                    global_scale=1.0,as_background_job=False,init_scene_frame_range=False,
                    export_hair=False,export_particles=False)
            else:
                result=bpy.ops.export_scene.fbx(filepath=str(path),use_selection=True,global_scale=1.0,bake_anim=True,bake_anim_use_all_actions=False,bake_anim_use_nla_strips=False)
            if result!={"FINISHED"}:raise RuntimeError(task.format+" export failed")
    finally:
        try:
            if (scene.frame_start,scene.frame_end)!=old_range:
                scene.frame_end=max(scene.frame_end,*old_range);scene.frame_start=old_range[0];scene.frame_end=old_range[1]
            if (scene.frame_current,scene.frame_subframe)!=(frame,subframe):scene.frame_set(frame,subframe=subframe)
        finally:
            for obj in layer.objects:obj.select_set(False,view_layer=layer)
            for obj in selected:obj.select_set(True,view_layer=layer)
            layer.objects.active=active

def _execute(task,path,binding):
    if task.format in ("obj-snapshot","fbx","selection-fbx","abc"):
        (_maya_geometry if task.host=="maya" else _blender_geometry)(task,path)
        if task.format=="obj-snapshot":verify_obj(path)
        return
    if task.format=="scene-report":
        from .runtime.scene_report import inspect_maya_current,inspect_blender_current
        report=(inspect_maya_current if task.host=="maya" else inspect_blender_current)()
    elif task.format=="transform-report":
        from .runtime.transform_report import adapter
        report=adapter(task.host).inspect_current(task)
    elif task.format=="mesh-budget-report":
        from .runtime.adapters.blender.mesh_budget_report import inspect_current
        report=inspect_current(task)
    elif task.format=="armature-action-report":
        from .runtime.adapters.blender.armature_action_report import inspect_current
        report=inspect_current(task)
    elif task.format=="skin-coverage-report":
        from .runtime.adapters.blender.skin_coverage_report import inspect_current
        report=inspect_current(task)
    elif task.format=="mesh-material-report":
        from .runtime.adapters.blender.mesh_material_report import inspect_current
        report=inspect_current(task)
    elif task.format=="mesh-topology-report":
        from .runtime.adapters.blender.mesh_topology_report import inspect_current
        report=inspect_current(task)
    elif task.format=="timing-report":
        if task.host=="maya":
            from .runtime.adapters.maya.timeline_report import inspect_current
        else:
            from .runtime.adapters.blender.timeline_report import inspect_current
        report=inspect_current(task,describe)
    else:raise ValidationError("Invalid current scene task")
    report.update(schema=1,host=task.host,source_name=binding.source_name,execution_mode="current_scene",unsaved_changes=binding.dirty)
    if task.format in ("mesh-budget-report","mesh-topology-report","mesh-material-report","skin-coverage-report","armature-action-report"):
        from .runtime.mesh_budget_report import write_report
        write_report(path,report)
    else:
        with path.open("x",encoding="utf8") as f:json.dump(report,f,indent=2,ensure_ascii=False,allow_nan=False)

def run_live(workflow,host,expected=None):
    _main_thread()
    plan=compile_live(workflow,host)
    if expected is not None and plan!=expected:
        raise ValidationError("Current scene or output plan changed; preflight again")
    if plan.conflicts:raise FileExistsError("Planned output exists; choose a different name")
    published=[]
    # Stage all tasks before publication; never overwrite an existing output.
    with ExitStack() as stack:
        staged=[]
        for task in plan.tasks:
            # A host callback changing the active scene must not silently continue.
            now=current_binding(host)
            if now.identity!=plan.binding.identity or now.selection!=plan.binding.selection or now.frame!=plan.binding.frame or now.playback!=plan.binding.playback:
                raise RuntimeError("Scene, selection or time changed during current-scene run")
            stage=Path(stack.enter_context(tempfile.TemporaryDirectory(prefix=".zgy-live-",dir=str(task.path.parent))))
            path=stage/task.path.name
            _execute(task,path,plan.binding)
            now=current_binding(host)
            if now.identity!=plan.binding.identity or now.selection!=plan.binding.selection or now.frame!=plan.binding.frame or now.playback!=plan.binding.playback:
                raise RuntimeError("Current scene state was not restored; outputs not published")
            if not path.is_file() or path.is_symlink() or path.stat().st_size<=0:
                raise RuntimeError("Incomplete current-scene output")
            staged.append((path,task.path))
        try:
            for src,dst in staged:
                os.link(src,dst);published.append((src,dst))
        except BaseException:
            for src,dst in reversed(published):
                try:
                    if os.path.samefile(src,dst):dst.unlink()
                except OSError:pass
            raise
    return plan.outputs
