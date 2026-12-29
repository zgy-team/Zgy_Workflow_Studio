"""Blender action-local curve ranges, explicitly separate from NLA scene time."""
def inspect(job,describe):
    import bpy
    if not bpy.app.background:raise RuntimeError("Timing report requires background Blender")
    bpy.ops.wm.open_mainfile(filepath=str(job.source),load_ui=False,use_scripts=False)
    return inspect_current(job,describe,False)

def inspect_current(job,describe,live=True):
    import bpy
    scene=bpy.context.scene
    def ranges():
        for action in sorted(bpy.data.actions,key=lambda a:a.name):
            if not action.is_empty:
                lo,hi=action.curve_frame_range
                yield action.name,lo,hi
    result=describe(ranges(),"all_nonempty_action_data_blocks_action_local_not_nla_scene_time",
                    [scene.frame_start,scene.frame_end],job.frames,scene.render.fps/scene.render.fps_base)
    # Action-local extents cannot be directly compared with scene time under NLA retiming.
    result["extent_outside_comparison"]=None
    result["playback_status"]="live" if live else "verified"
    return result
