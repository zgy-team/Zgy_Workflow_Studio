"""Native Blender sidebar companion; no PySide in Blender."""
bl_info={"name":"Zgy Workflow Studio","author":"zgy-team","version":(1,0,0),
         "blender":(4,0,0),"location":"View3D > Sidebar > Zgy Workflow",
         "description":"Preflight and run trusted local workflows in isolated host processes","category":"Pipeline"}

import os
import sys
from pathlib import Path
import importlib
import bpy
from bpy.props import StringProperty
_RUN=None
_ROOT=None
_PREVIEW=""
_STATUS="Ready"
_PACKAGE=__name__


def _core(root):
    global _ROOT
    p=Path(bpy.path.abspath(root)).resolve()
    if not (p/"workflow_studio"/"native_run.py").is_file() or not (p/"run_export_job.py").is_file():
        raise ValueError("Choose the extracted trusted Workflow Studio root")
    if _ROOT is not None and p!=_ROOT:raise ValueError("Restart Blender to change the Studio core location")
    for name in ("workflow_studio","export_workbench"):
        loaded=sys.modules.get(name)
        if loaded and Path(loaded.__file__).resolve().parent!=p/name:
            raise ValueError("Another Studio core is loaded; restart Blender")
    if str(p) not in sys.path:sys.path.insert(0,str(p))
    native=importlib.import_module("workflow_studio.native_run")
    if Path(native.__file__).resolve().parent!=p/"workflow_studio":raise ValueError("Core location mismatch")
    _ROOT=p
    return native


def _settings(context):
    found=context.preferences.addons.get(_PACKAGE)
    return found.preferences if found else context.window_manager

def _wf(context):
    wm=context.window_manager
    preferences=context.preferences.addons.get(_PACKAGE)
    root=preferences.preferences.core_root if preferences else wm.zgws_root
    native=_core(root)
    from workflow_studio.model import load_workflow
    path=Path(bpy.path.abspath(_settings(context).zgws_workflow))
    from workflow_studio.host_context import require_host
    return native,require_host(load_workflow(path),"blender")


def _redraw():
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type=="VIEW_3D":area.tag_redraw()


def _tick():
    global _STATUS
    if _RUN and _RUN.busy:
        _RUN.poll()
        _STATUS=_RUN.state+": "+_RUN.message
        _redraw()
        if _RUN.busy:return .2
    return None


class ZGWS_Preferences(bpy.types.AddonPreferences):
    bl_idname=_PACKAGE
    core_root:StringProperty(name="Trusted extracted Studio folder",subtype="DIR_PATH",default="")
    zgws_workflow:StringProperty(name="Workflow JSON",subtype="FILE_PATH")
    def draw(self,context):
        self.layout.prop(self,"core_root")
        self.layout.prop(self,"zgws_workflow")


class ZGWS_OT_preflight(bpy.types.Operator):
    bl_idname="zgws.preflight";bl_label="Preflight"
    def execute(self,context):
        global _PREVIEW,_STATUS
        if _RUN and _RUN.busy:return {"CANCELLED"}
        try:
            native,wf=_wf(context)
            from workflow_studio.compiler import compile_workflow
            plan=compile_workflow(wf)
            _PREVIEW="{} tasks / {} outputs".format(len(plan.tasks),len(plan.outputs))
            _STATUS="Output conflict" if plan.conflicts else "Preflight passed (scene checked on run)"
            self.report({"WARNING" if plan.conflicts else "INFO"},_STATUS)
            return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError,TypeError) as exc:
            _STATUS=str(exc);self.report({"ERROR"},_STATUS);return {"CANCELLED"}


class ZGWS_OT_run(bpy.types.Operator):
    bl_idname="zgws.run";bl_label="Run saved workflow"
    def execute(self,context):
        global _RUN,_STATUS
        if _RUN and _RUN.busy:return {"CANCELLED"}
        try:
            native,wf=_wf(context)
            run=native.NativeWorkflowRun()
            run.start(wf,{"blender":bpy.app.binary_path})
            _RUN=run;_STATUS=run.message
            if not bpy.app.timers.is_registered(_tick):bpy.app.timers.register(_tick,first_interval=.0,persistent=True)
            return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError,TypeError) as exc:
            _STATUS=str(exc);self.report({"ERROR"},_STATUS);return {"CANCELLED"}


class ZGWS_OT_cancel(bpy.types.Operator):
    bl_idname="zgws.cancel";bl_label="Cancel workflow"
    def execute(self,context):
        if _RUN and _RUN.busy:_RUN.cancel();return {"FINISHED"}
        return {"CANCELLED"}


class ZGWS_PT_panel(bpy.types.Panel):
    bl_idname="ZGWS_PT_panel";bl_label="Zgy Workflow Studio";bl_space_type="VIEW_3D";bl_region_type="UI";bl_category="Zgy Workflow"
    def draw(self,context):
        layout=self.layout;wm=context.window_manager
        layout.label(text="Saved workflow / isolated background hosts")
        if context.preferences.addons.get(_PACKAGE) is None:layout.prop(wm,"zgws_root")
        else:layout.prop(_settings(context),"core_root")
        controls=layout.column();controls.enabled=not (_RUN and _RUN.busy)
        controls.prop(_settings(context),"zgws_workflow")
        controls.operator("zgws.preflight");controls.operator("zgws.run")
        layout.operator("zgws.cancel")
        if _PREVIEW:layout.label(text=_PREVIEW)
        layout.label(text=_STATUS[:100])
        if _RUN and _RUN.ledger:
            done=sum(row["state"] in ("validated","succeeded") for row in _RUN.ledger["nodes"])
            layout.label(text=f"{done}/{len(_RUN.ledger['nodes'])} steps")
            layout.label(text="Ledger: "+str(_RUN.run_path)[:100])
            op=layout.operator("wm.path_open",text="Open run folder");op.filepath=str(_RUN.run_path.parent)
        layout.label(text="Compose/edit workflows in standalone Studio")


_CLASSES=(ZGWS_Preferences,ZGWS_OT_preflight,ZGWS_OT_run,ZGWS_OT_cancel,ZGWS_PT_panel)
def register():
    for typ in _CLASSES:bpy.utils.register_class(typ)
    bpy.types.WindowManager.zgws_root=StringProperty(name="Studio root",subtype="DIR_PATH",default=str(Path(__file__).resolve().parent.parent),options={"SKIP_SAVE"})
    bpy.types.WindowManager.zgws_workflow=StringProperty(name="Workflow JSON",subtype="FILE_PATH",options={"SKIP_SAVE"})


def unregister():
    global _RUN
    if _RUN and _RUN.busy:_RUN.shutdown()
    if bpy.app.timers.is_registered(_tick):bpy.app.timers.unregister(_tick)
    _RUN=None
    for key in ("zgws_root","zgws_workflow"):delattr(bpy.types.WindowManager,key)
    for typ in reversed(_CLASSES):bpy.utils.unregister_class(typ)
