# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender Workbench explicit camera render; no background OpenGL viewport."""
def render_frames(job,stage,camera,width,height):
    import bpy
    if not bpy.app.background:raise RuntimeError("Camera preview requires isolated background Blender")
    bpy.ops.wm.open_mainfile(filepath=str(job.source),load_ui=False,use_scripts=False)
    scene=bpy.context.scene
    cam=scene.objects.get(camera)
    if cam is None or cam.type!="CAMERA":raise ValueError("Exact camera name must exist in the current scene")
    scene.camera=cam
    scene.render.engine="BLENDER_WORKBENCH"
    render=scene.render
    render.resolution_x=width;render.resolution_y=height;render.resolution_percentage=100
    render.use_border=False;render.use_crop_to_border=False
    render.use_file_extension=True
    render.image_settings.file_format="PNG";render.image_settings.color_mode="RGBA";render.image_settings.color_depth="8"
    if hasattr(render,"use_compositing"):render.use_compositing=False
    if hasattr(render,"use_sequencer"):render.use_sequencer=False
    def frame_render(frame,path):
        scene.frame_set(frame)
        if scene.frame_current!=frame:raise ValueError("Blender rejected requested frame")
        render.filepath=str(path)
        if bpy.ops.render.render(write_still=True)!={"FINISHED"}:raise RuntimeError("Workbench render failed")
    # Blender stores fps_base as float32; recover the rational base before
    # computing playback rate (e.g. 30 / 1.001 == 30000/1001).
    from fractions import Fraction
    base=float(scene.render.fps_base)
    nominal_base=Fraction(base).limit_denominator(1000)
    frame_render.source_fps=scene.render.fps/base
    if abs(float(nominal_base)-base)<=max(1.,abs(base))*1e-7:
        frame_render.source_rate=str(Fraction(scene.render.fps)/nominal_base)
    frame_render.camera_identity=cam.name
    return frame_render
