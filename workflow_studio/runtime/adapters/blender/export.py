# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender background export adapter (ABC and animated selected FBX)."""
import zipfile
from ...runner import Adapter, Capabilities, OptionSpec
from ...model import ValidationError


class BlenderAdapter(Adapter):
    capabilities = Capabilities(
        "blender", (".blend",), ("abc", "fbx", "zip"),
        "仅导出当前视图层明确选中的几何与必要依赖。Hair Ctrl 烘焙、CSV 与原 Maya 参考替换工作流不支持。",
        target_formats=("abc","fbx"),
        options=(
            OptionSpec("global_scale", "number", "全局缩放", "ABC 与 FBX 的导出单位缩放。", ("abc","fbx"), (), 1.0, .0001, 10000),
            OptionSpec("export_hair", "boolean", "导出毛发", "Blender Alembic 毛发选项；不等于 Maya Hair Ctrl。尚未验证生产毛发。", ("abc",), (), False),
            OptionSpec("export_particles", "boolean", "导出粒子", "Blender Alembic 粒子选项；尚未验证生产粒子。", ("abc",), (), False),
        ),
    )

    def validate(self, job):
        super().validate(job)
        if not job.targets:
            raise ValidationError("Blender requires explicit object names")
        if set(job.options) - {"export_hair", "export_particles", "global_scale"}:
            raise ValidationError("Unknown Blender export options")
        for key in ("export_hair", "export_particles"):
            if key in job.options and type(job.options[key]) is not bool:
                raise ValidationError("Invalid Blender option: " + key)
        if "abc" not in job.formats and {"export_hair", "export_particles"} & set(job.options):
            raise ValidationError("Hair and particle options require Alembic")
        scale = job.options.get("global_scale", 1.0)
        if type(scale) not in (int, float) or not 0.0001 <= scale <= 10000:
            raise ValidationError("Invalid global_scale")

    def files(self, job):
        return [job.name + "." + fmt for fmt in job.formats]

    def export(self, job, stage):
        import bpy
        if not bpy.app.background:
            raise RuntimeError("Run the portable job using Blender --background")
        bpy.ops.wm.open_mainfile(filepath=str(job.source), load_ui=False, use_scripts=False)
        scene = bpy.context.scene
        layer = bpy.context.view_layer
        targets = []
        for name in job.targets:
            obj = layer.objects.get(name)
            if obj is None or not obj.visible_get(view_layer=layer) or obj.hide_select:
                raise ValidationError("Object missing or not selectable in current view layer: " + name)
            targets.append(obj)
        for obj in layer.objects:
            obj.select_set(False)
        for obj in targets:
            obj.select_set(True)
        layer.objects.active = targets[0]
        if {obj.name for obj in bpy.context.selected_objects} != set(job.targets):
            raise RuntimeError("Could not establish exact selection")
        start, end = job.frames or (scene.frame_start, scene.frame_end)
        scene.frame_end = max(scene.frame_end, end, start)
        scene.frame_start = start
        scene.frame_end = end
        if (scene.frame_start, scene.frame_end) != (start, end):
            raise ValidationError("Host rejected requested frame range")
        scale = float(job.options.get("global_scale", 1.0))
        for fmt in job.formats:
            path = str(stage / (job.name + "." + fmt))
            if fmt == "abc":
                result = bpy.ops.wm.alembic_export(filepath=path, selected=True, start=start, end=end,
                                                   global_scale=scale, as_background_job=False,
                                                   init_scene_frame_range=False,
                                                   export_hair=job.options.get("export_hair", False),
                                                   export_particles=job.options.get("export_particles", False))
            elif fmt == "fbx":
                result = bpy.ops.export_scene.fbx(filepath=path, use_selection=True, global_scale=scale,
                                                  bake_anim=True, bake_anim_use_all_actions=False,
                                                  bake_anim_use_nla_strips=False)
            else:
                continue
            if result != {"FINISHED"}:
                raise RuntimeError(fmt + " exporter did not finish")
        if "zip" in job.formats:
            with zipfile.ZipFile(stage / (job.name + ".zip"), "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
                for fmt in job.formats:
                    if fmt != "zip":
                        name = job.name + "." + fmt
                        archive.write(stage / name, name)
