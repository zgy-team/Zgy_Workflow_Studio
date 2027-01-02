# SPDX-License-Identifier: GPL-3.0-or-later
"""Native Blender sidebar companion; no PySide in Blender."""
bl_info={"name":"Zgy Workflow Studio","author":"zgy-team","version":(0,1,129),
         "blender":(4,0,0),"location":"View3D > Sidebar > Zgy Workflow",
         "description":"Preflight and run trusted local workflows in isolated host processes","category":"Pipeline"}

import os
import sys
from pathlib import Path
import importlib
import threading
import queue
import bpy
from bpy.props import StringProperty,CollectionProperty,IntProperty
_RUN=None
_BATCH=None
_BATCH_STATUS="Batch queue ready"
_BATCH_ROWS=[]
_BATCH_ETA="ETA: learning"
_ROOT=None
_PREVIEW=""
_STATUS="Ready"
_PACKAGE=__name__
_CATALOG=None
_CATALOG_BUSY=False
_CATALOG_ROWS=[]
_CATALOG_STATUS="Module catalog not checked"
_CATALOG_RESULTS=queue.Queue()


def _core(root):
    global _ROOT
    p=Path(bpy.path.abspath(root)).resolve()
    if not all(file.is_file() for file in (p/"workflow_studio"/"native_run.py",p/"workflow_studio"/"runtime"/"cli.py",p/"run_workflow_task.py")):
        raise ValueError("Choose the extracted trusted Workflow Studio root")
    if _ROOT is not None and p!=_ROOT:raise ValueError("Restart Blender to change the Studio core location")
    for name,location in (("workflow_studio",p/"workflow_studio"),("workflow_studio.runtime",p/"workflow_studio"/"runtime")):
        loaded=sys.modules.get(name)
        if loaded and Path(loaded.__file__).resolve().parent!=location:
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
    from workflow_studio.graph import load_document
    path=Path(bpy.path.abspath(_settings(context).zgws_workflow))
    from workflow_studio.host_context import require_host
    return native,require_host(load_document(path),"blender")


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
        if (_RUN and _RUN.busy) or (_BATCH and _BATCH.busy):return {"CANCELLED"}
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
        if (_RUN and _RUN.busy) or (_BATCH and _BATCH.busy):return {"CANCELLED"}
        try:
            native,wf=_wf(context)
            run=native.NativeWorkflowRun()
            run.start(wf,{"blender":bpy.app.binary_path})
            _RUN=run;_STATUS=run.message
            if not bpy.app.timers.is_registered(_tick):bpy.app.timers.register(_tick,first_interval=.0,persistent=True)
            return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError,TypeError) as exc:
            _STATUS=str(exc);self.report({"ERROR"},_STATUS);return {"CANCELLED"}


class ZGWS_OT_live_preflight(bpy.types.Operator):
    bl_idname="zgws.live_preflight";bl_label="Preflight current scene"
    def execute(self,context):
        global _PREVIEW,_STATUS
        if (_RUN and _RUN.busy) or (_BATCH and _BATCH.busy):return {"CANCELLED"}
        try:
            _,wf=_wf(context)
            from workflow_studio.live import compile_live
            plan=compile_live(wf,"blender")
            _PREVIEW="Current scene: "+plan.binding.scene_label+" / "+str(len(plan.outputs))+" outputs"
            _STATUS="Output conflict" if plan.conflicts else ("Current scene ABC: long exports recommended in background" if any(t.format=="abc" for t in plan.tasks) else "Current scene preflight passed")
            self.report({"WARNING" if plan.conflicts else "INFO"},_STATUS)
            return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError,TypeError) as exc:
            _STATUS=str(exc);self.report({"ERROR"},_STATUS);return {"CANCELLED"}

class ZGWS_OT_live_run(bpy.types.Operator):
    bl_idname="zgws.live_run";bl_label="Run current scene"
    bl_description="Use current unsaved scene. Native export blocks the UI; for long ABC jobs use Background (no live size estimate or cancellation)"
    def invoke(self,context,event):
        if (_RUN and _RUN.busy) or (_BATCH and _BATCH.busy):return {"CANCELLED"}
        try:
            _,wf=_wf(context)
            from workflow_studio.live import compile_live
            self._expected=compile_live(wf,"blender")
            if self._expected.conflicts:raise FileExistsError("Output exists")
            return context.window_manager.invoke_confirm(self,event)
        except (ValueError,OSError,RuntimeError,ImportError,TypeError) as exc:
            self.report({"ERROR"},str(exc));return {"CANCELLED"}
    def execute(self,context):
        global _PREVIEW,_STATUS
        if (_RUN and _RUN.busy) or (_BATCH and _BATCH.busy):return {"CANCELLED"}
        try:
            _,wf=_wf(context)
            from workflow_studio.live import run_live
            outputs=run_live(wf,"blender",expected=getattr(self,"_expected",None))
            _PREVIEW="Current scene output: "+", ".join(p.name for p in outputs)
            _STATUS="Current scene completed; no scene saved or opened"
            self.report({"INFO"},_STATUS);return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError,TypeError) as exc:
            _STATUS=str(exc);self.report({"ERROR"},_STATUS);return {"CANCELLED"}

class ZGWS_OT_cancel(bpy.types.Operator):
    bl_idname="zgws.cancel";bl_label="Cancel workflow"
    def execute(self,context):
        if _RUN and _RUN.busy:_RUN.cancel();return {"FINISHED"}
        return {"CANCELLED"}


def _batch(context):
    global _BATCH
    settings=_settings(context)
    native=_core(settings.core_root if hasattr(settings,"core_root") else context.window_manager.zgws_root)
    if _BATCH is None:
        from workflow_studio.batch.store import QueueStore
        from workflow_studio.batch.runner import BatchRunner
        _BATCH=BatchRunner(QueueStore(native.ROOT/"config"/"workflow_studio",host="blender"))
    return _BATCH

def _batch_refresh():
    global _BATCH_ROWS,_BATCH_STATUS,_BATCH_ETA
    if _BATCH:
        try:
            _BATCH_ROWS=_BATCH.store.rows()
            _BATCH_STATUS=_BATCH.state+": "+_BATCH.message
            from workflow_studio.batch.runner import estimate
            timing=estimate(_BATCH_ROWS,_BATCH.current["id"] if _BATCH.current else None,_BATCH.elapsed,history_rows=_BATCH.store.timing_history())
            _BATCH_ETA="ETA: learning" if timing["seconds"] is None else f"ETA: {int(timing['seconds'])} s"
        except (OSError,ValueError,RuntimeError) as exc:_BATCH_STATUS="Storage error: "+str(exc)
    _redraw()

def _batch_tick():
    if _BATCH and _BATCH.busy:
        _BATCH.poll()
        _batch_refresh()
        if _BATCH.busy:return .3
    return None

def _add_batch(context,paths=None):
    runner=_batch(context);native,wf=_wf(context)
    if paths is None:ids=runner.store.add_workflow(wf)
    else:ids,_=runner.store.add_scenes(wf,paths)
    _batch_refresh()
    return ids

class ZGWS_OT_batch_add(bpy.types.Operator):
    bl_idname="zgws.batch_add";bl_label="Add saved workflow to batch"
    def execute(self,context):
        try:_add_batch(context);return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError) as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

class ZGWS_OT_batch_files(bpy.types.Operator):
    bl_idname="zgws.batch_files";bl_label="Add Blend scenes from workflow template"
    directory:StringProperty(subtype="DIR_PATH")
    files:CollectionProperty(type=bpy.types.OperatorFileListElement)
    filter_glob:StringProperty(default="*.blend",options={"HIDDEN"})
    def invoke(self,context,event):
        context.window_manager.fileselect_add(self);return {"RUNNING_MODAL"}
    def execute(self,context):
        try:
            paths=[Path(self.directory)/row.name for row in self.files]
            _add_batch(context,paths);return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError) as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

class ZGWS_OT_batch_refresh(bpy.types.Operator):
    bl_idname="zgws.batch_refresh";bl_label="Refresh batch queue"
    def execute(self,context):
        try:_batch(context);_batch_refresh();return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError) as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

class ZGWS_OT_batch_run(bpy.types.Operator):
    bl_idname="zgws.batch_run";bl_label="Start / Resume batch"
    def execute(self,context):
        if _RUN and _RUN.busy:return {"CANCELLED"}
        try:
            runner=_batch(context);runner.start({"blender":bpy.app.binary_path});_batch_refresh()
            if not bpy.app.timers.is_registered(_batch_tick):bpy.app.timers.register(_batch_tick,first_interval=.0,persistent=True)
            return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError) as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

class ZGWS_OT_batch_pause(bpy.types.Operator):
    bl_idname="zgws.batch_pause";bl_label="Pause after current"
    def execute(self,context):
        if _BATCH and _BATCH.busy:_BATCH.pause();return {"FINISHED"}
        return {"CANCELLED"}

class ZGWS_OT_batch_cancel(bpy.types.Operator):
    bl_idname="zgws.batch_cancel";bl_label="Cancel current batch task"
    def execute(self,context):
        if _BATCH and _BATCH.busy:_BATCH.cancel();return {"FINISHED"}
        return {"CANCELLED"}

class ZGWS_OT_batch_remove(bpy.types.Operator):
    bl_idname="zgws.batch_remove";bl_label="Remove inactive job ID"
    def execute(self,context):
        try:_batch(context).store.remove(context.window_manager.zgws_batch_task);_batch_refresh();return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError) as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

class ZGWS_OT_batch_archive(bpy.types.Operator):
    bl_idname="zgws.batch_archive";bl_label="Archive uncertain task (keep files)"
    def invoke(self,context,event):return context.window_manager.invoke_confirm(self,event)
    def execute(self,context):
        if _BATCH and _BATCH.busy:return {"CANCELLED"}
        try:_batch(context).store.archive_unknown(context.window_manager.zgws_batch_task);_batch_refresh();return {"FINISHED"}
        except (ValueError,OSError,RuntimeError,ImportError) as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

def _catalog_tick():
    global _CATALOG_BUSY,_CATALOG_STATUS,_CATALOG_ROWS
    try:
        rows,message=_CATALOG_RESULTS.get_nowait()
    except queue.Empty:return .2 if _CATALOG_BUSY else None
    _CATALOG_BUSY=False;_CATALOG_STATUS=message
    if rows is not None:_CATALOG_ROWS=rows
    _redraw()
    return None

def _catalog_start(context,install=False):
    global _CATALOG,_CATALOG_BUSY,_CATALOG_STATUS
    if _CATALOG_BUSY or (_RUN and _RUN.busy):return False
    settings=_settings(context)
    native=_core(settings.core_root if hasattr(settings,"core_root") else context.window_manager.zgws_root)
    from workflow_studio.registry import CatalogClient
    from workflow_studio.storage import ModuleLibrary
    if _CATALOG is None:_CATALOG=CatalogClient()
    client=_CATALOG;ref=context.window_manager.zgws_module_ref
    if install and (not client.entries or ref not in client.entries or client.entries[ref].dcc not in ("blender","common")):
        raise ValueError("Check catalog and enter an exact Blender/Common module version")
    results=_CATALOG_RESULTS
    def work():
        try:
            library=ModuleLibrary()
            if install:client.install(ref,library)
            else:client.refresh()
            installed={m["module_id"]+"@"+m["version"] for m in library.load()}
            entries=[e for e in client.entries.values() if e.dcc in ("blender","common")]
            rows=[("[%s] "%e.dcc.capitalize())+e.ref+(" (installed)" if e.ref in installed else "") for e in entries]
            results.put((rows,"Installed "+ref if install else "Catalog checked; select exact version"))
        except Exception as exc:results.put((None,str(exc)))
    _CATALOG_BUSY=True;_CATALOG_STATUS="Working..."
    threading.Thread(target=work,daemon=True).start()
    if not bpy.app.timers.is_registered(_catalog_tick):bpy.app.timers.register(_catalog_tick,first_interval=.0)
    return True

class ZGWS_OT_catalog(bpy.types.Operator):
    bl_idname="zgws.catalog";bl_label="Check Blender module updates"
    def execute(self,context):
        try:return {"FINISHED"} if _catalog_start(context) else {"CANCELLED"}
        except (ValueError,OSError,RuntimeError,ImportError) as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

class ZGWS_OT_install_module(bpy.types.Operator):
    bl_idname="zgws.install_module";bl_label="Install exact module version"
    def execute(self,context):
        try:return {"FINISHED"} if _catalog_start(context,True) else {"CANCELLED"}
        except (ValueError,OSError,RuntimeError,ImportError) as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

class ZGWS_PT_panel(bpy.types.Panel):
    bl_idname="ZGWS_PT_panel";bl_label="Zgy Workflow Studio";bl_space_type="VIEW_3D";bl_region_type="UI";bl_category="Zgy Workflow"
    def draw(self,context):
        layout=self.layout;wm=context.window_manager
        layout.label(text="Workflow / choose execution mode")
        if context.preferences.addons.get(_PACKAGE) is None:layout.prop(wm,"zgws_root")
        else:layout.prop(_settings(context),"core_root")
        controls=layout.column();controls.enabled=not ((_RUN and _RUN.busy) or (_BATCH and _BATCH.busy))
        controls.prop(_settings(context),"zgws_workflow")
        offline=controls.box();offline.label(text="Background / saved file");offline.operator("zgws.preflight");offline.operator("zgws.run")
        live=controls.box();live.label(text="Current scene / unsaved accepted");live.label(text="Ignores saved source path");live.operator("zgws.live_preflight");live.operator("zgws.live_run")
        layout.operator("zgws.cancel")
        if _PREVIEW:layout.label(text=_PREVIEW)
        layout.label(text=_STATUS[:100])
        if _RUN and _RUN.ledger:
            done=sum(row["state"] in ("validated","succeeded") for row in _RUN.ledger["nodes"])
            layout.label(text=f"{done}/{len(_RUN.ledger['nodes'])} steps")
            layout.label(text="Ledger: "+str(_RUN.run_path)[:100])
            op=layout.operator("wm.path_open",text="Open run folder");op.filepath=str(_RUN.run_path.parent)
        batch=layout.box();batch.label(text="Persistent batch queue")
        batch.operator("zgws.batch_refresh")
        add=batch.row();add.operator("zgws.batch_add");add.operator("zgws.batch_files")
        runs=batch.column();runs.enabled=not (_RUN and _RUN.busy)
        runs.operator("zgws.batch_run")
        batch.operator("zgws.batch_pause");batch.operator("zgws.batch_cancel")
        if _BATCH:
            done=sum(r["state"]=="succeeded" for r in _BATCH_ROWS)
            batch.label(text=f"Verified {done}/{len(_BATCH_ROWS)}")
            for r in _BATCH_ROWS[-8:]:batch.label(text=f"#{r['id']} {Path(r['draft']['source']).name[:20]} · {r['state']}")
            e=_BATCH.progress
            if e.get("total"):batch.label(text=f"{e.get('stage','')}: {e.get('done',0)}/{e['total']}")
            batch.label(text=_BATCH_ETA)
        batch.label(text=_BATCH_STATUS[:100]);batch.prop(wm,"zgws_batch_task")
        batch.operator("zgws.batch_remove");batch.operator("zgws.batch_archive")
        box=layout.box();box.label(text="Module Center - Blender / Common")
        controls=box.column();controls.enabled=not _CATALOG_BUSY and not (_RUN and _RUN.busy)
        controls.operator("zgws.catalog")
        for row in _CATALOG_ROWS:box.label(text=row)
        controls.prop(wm,"zgws_module_ref");controls.operator("zgws.install_module")
        box.label(text=_CATALOG_STATUS[:140])
        layout.label(text="Compose/edit workflows in standalone Studio")


_CLASSES=(ZGWS_Preferences,ZGWS_OT_preflight,ZGWS_OT_run,ZGWS_OT_live_preflight,ZGWS_OT_live_run,ZGWS_OT_cancel,
          ZGWS_OT_batch_add,ZGWS_OT_batch_files,ZGWS_OT_batch_refresh,ZGWS_OT_batch_run,ZGWS_OT_batch_pause,
          ZGWS_OT_batch_cancel,ZGWS_OT_batch_remove,ZGWS_OT_batch_archive,ZGWS_OT_catalog,ZGWS_OT_install_module,ZGWS_PT_panel)
def register():
    for typ in _CLASSES:bpy.utils.register_class(typ)
    bpy.types.WindowManager.zgws_root=StringProperty(name="Studio root",subtype="DIR_PATH",default=str(Path(__file__).resolve().parent.parent),options={"SKIP_SAVE"})
    bpy.types.WindowManager.zgws_module_ref=StringProperty(name="Exact module ref",options={"SKIP_SAVE"})
    bpy.types.WindowManager.zgws_workflow=StringProperty(name="Workflow JSON",subtype="FILE_PATH",options={"SKIP_SAVE"})
    bpy.types.WindowManager.zgws_batch_task=IntProperty(name="Batch job ID",min=0,options={"SKIP_SAVE"})
    from . import bridge_panel
    bridge_panel.register()


def unregister():
    from . import bridge_panel
    bridge_panel.unregister()
    global _RUN,_BATCH,_BATCH_ROWS,_BATCH_STATUS,_BATCH_ETA,_CATALOG,_CATALOG_BUSY,_CATALOG_RESULTS,_CATALOG_ROWS,_CATALOG_STATUS
    if _RUN and _RUN.busy:_RUN.shutdown()
    if _BATCH and _BATCH.busy:_BATCH.shutdown()
    if bpy.app.timers.is_registered(_batch_tick):bpy.app.timers.unregister(_batch_tick)
    _BATCH=None;_BATCH_ROWS=[];_BATCH_STATUS="Batch queue ready";_BATCH_ETA="ETA: learning"
    if bpy.app.timers.is_registered(_tick):bpy.app.timers.unregister(_tick)
    if bpy.app.timers.is_registered(_catalog_tick):bpy.app.timers.unregister(_catalog_tick)
    _CATALOG=None;_CATALOG_BUSY=False;_CATALOG_ROWS=[];_CATALOG_STATUS="Module catalog not checked";_CATALOG_RESULTS=queue.Queue()
    _RUN=None
    for key in ("zgws_root","zgws_workflow","zgws_module_ref","zgws_batch_task"):delattr(bpy.types.WindowManager,key)
    for typ in reversed(_CLASSES):bpy.utils.unregister_class(typ)
