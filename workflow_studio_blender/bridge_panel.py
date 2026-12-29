# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in lightweight read bridge controls, separate from workflow UI."""
import bpy
_ADAPTER=None

def _adapter(context):
    global _ADAPTER
    from . import _core,_settings,_PACKAGE
    wm=context.window_manager
    preferences=context.preferences.addons.get(_PACKAGE)
    root=preferences.preferences.core_root if preferences else wm.zgws_root
    _core(root)
    from workflow_studio.runtime.adapters.blender import bridge
    _ADAPTER=bridge;return bridge

class ZGWS_OT_bridge_start(bpy.types.Operator):
    bl_idname="zgws.bridge_start";bl_label="启用本机只读连接"
    def execute(self,context):
        try:_adapter(context).start();self.report({"INFO"},"Local read-only bridge enabled");return {"FINISHED"}
        except (ValueError,RuntimeError,OSError,ImportError) as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

class ZGWS_OT_bridge_copy(bpy.types.Operator):
    bl_idname="zgws.bridge_copy";bl_label="复制配对码"
    def execute(self,context):
        try:
            server=_ADAPTER.connection() if _ADAPTER else None
            if server is None or not server.running:raise RuntimeError("Enable the local bridge first")
            context.window_manager.clipboard=server.pairing.code()
            self.report({"INFO"},"Pairing code copied; paste into standalone Studio");return {"FINISHED"}
        except (ValueError,RuntimeError,OSError) as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

class ZGWS_OT_bridge_stop(bpy.types.Operator):
    bl_idname="zgws.bridge_stop";bl_label="断开本机连接"
    def execute(self,context):
        try:
            if _ADAPTER:_ADAPTER.stop()
            self.report({"INFO"},"Local bridge stopped");return {"FINISHED"}
        except RuntimeError as exc:self.report({"ERROR"},str(exc));return {"CANCELLED"}

class ZGWS_PT_bridge(bpy.types.Panel):
    bl_idname="ZGWS_PT_bridge";bl_label="Studio 本机连接";bl_space_type="VIEW_3D";bl_region_type="UI";bl_category="Zgy Workflow"
    def draw(self,context):
        layout=self.layout
        server=_ADAPTER.connection() if _ADAPTER else None
        active=bool(server and server.running)
        layout.label(text="只读 · 同一台电脑")
        layout.label(text="已配对" if active and server.paired else "等待配对" if active else "正在关闭" if server is not None else "未开启")
        row=layout.row();row.enabled=not active;row.operator("zgws.bridge_start")
        row=layout.row();copy=row.row();copy.enabled=active;copy.operator("zgws.bridge_copy");stop=row.row();stop.enabled=server is not None;stop.operator("zgws.bridge_stop")

_CLASSES=(ZGWS_OT_bridge_start,ZGWS_OT_bridge_copy,ZGWS_OT_bridge_stop,ZGWS_PT_bridge)
def register():
    for cls in _CLASSES:bpy.utils.register_class(cls)
def unregister():
    global _ADAPTER
    if _ADAPTER:_ADAPTER.stop();_ADAPTER=None
    for cls in reversed(_CLASSES):bpy.utils.unregister_class(cls)
