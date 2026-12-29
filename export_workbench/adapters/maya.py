"""Bridge to the tested Maya 1.9.x export engine, without duplicating it."""
from ..runner import Adapter, Capabilities, OptionSpec
from ..model import ValidationError


class MayaAdapter(Adapter):
    capabilities = Capabilities(
        "maya", (".ma", ".mb"), ("abc", "hair-fbx", "csv", "zip"),
        "Hair FBX 是控制器烘焙流程；不支持通用场景 FBX。参考替换、续传、预估与队列请使用原 Maya 工作台。",
        target_formats=("abc",),
        options=(
            OptionSpec("hair_target", "string", "Hair 约束目标", "Hair FBX 的实际场景目标节点。", ("hair-fbx",), ("hair-fbx",)),
            OptionSpec("hair_ctrl_name", "string", "Hair 控制器名称", "烘焙控制器的名称。", ("hair-fbx",), (), "hair_contrl"),
            OptionSpec("controllers", "strings", "控制器名单", "每行一个实际控制器；Hair FBX 或 ABC 预热必填。", ("abc", "hair-fbx"), ("hair-fbx",)),
            OptionSpec("csv_node", "string", "CSV 属性节点", "需要逐帧采样自定义属性的节点。", ("csv",), ("csv",)),
            OptionSpec("csv_step", "integer", "CSV 采样步长", "正整数，单位帧。", ("csv",), (), 1, 1),
            OptionSpec("enable_pre_roll", "boolean", "启用预热", "ABC 预热会扩展导出帧范围，需要控制器名单。", ("abc",), (), False),
            OptionSpec("pre_roll_frames", "integer", "预热帧数", "ABC 预热帧数。", ("abc",), (), 20, 0),
            OptionSpec("reset_to_default", "boolean", "预热重置默认值", "按原 Maya 预热工作流。", ("abc",), (), True),
            OptionSpec("restore_timeline_after", "boolean", "恢复时间轴", "按原 Maya 预热工作流。", ("abc",), (), False),
            OptionSpec("keep_pre_roll_layer", "boolean", "保留预热层", "仅作用于进程内场景，通用任务不会保存源场景。", ("abc",), (), False),
            OptionSpec("hair_reset_curves", "boolean", "Hair 重置曲线", "显式启用原 Hair 工作流曲线重置，仅在后台内存中执行。", ("hair-fbx",), (), False),
            OptionSpec("hair_cleanup", "boolean", "Hair 清理临时对象", "原 Hair 工作流的清理选项。", ("hair-fbx",), (), False),
            OptionSpec("hair_zero_preframe", "boolean", "Hair 前帧归零", "原 Hair 工作流的前帧选项。", ("hair-fbx",), (), False),
            OptionSpec("space_allow_risk", "boolean", "磁盘风险标记（兼容）", "单次通用任务不会启用风险绕过，保留兼容字段。", ("abc","hair-fbx","csv"), (), False),
        ),
    )

    _strings = {"hair_target", "hair_ctrl_name", "csv_node"}
    _bools = {"enable_pre_roll", "reset_to_default", "restore_timeline_after",
              "keep_pre_roll_layer", "hair_reset_curves", "hair_cleanup", "hair_zero_preframe", "space_allow_risk"}
    _ints = {"pre_roll_frames", "csv_step"}
    _allowed = _strings | _bools | _ints | {"controllers"}

    def validate(self, job):
        super().validate(job)
        opts = job.options
        if set(opts) - self._allowed:
            raise ValidationError("Unsupported Maya options: " + ", ".join(sorted(set(opts) - self._allowed)))
        for k, v in opts.items():
            if ((k in self._strings and (not isinstance(v, str) or not v.strip())) or
                (k in self._bools and type(v) is not bool) or
                (k in self._ints and (type(v) is not int or not (0 if k=="pre_roll_frames" else 1) <= v <= 1000000)) or
                (k == "controllers" and (not isinstance(v, list) or any(not isinstance(x, str) or not x.strip() for x in v)))):
                raise ValidationError("Invalid Maya option: " + k)
        if "abc" in job.formats and not job.targets:
            raise ValidationError("Maya ABC requires explicit model targets")
        if "hair-fbx" in job.formats and (not opts.get("hair_target") or not opts.get("controllers")):
            raise ValidationError("hair-fbx requires options.hair_target and options.controllers")
        if "abc" in job.formats and opts.get("enable_pre_roll") and not opts.get("controllers"):
            raise ValidationError("Pre-roll requires options.controllers")
        if "csv" in job.formats and not opts.get("csv_node"):
            raise ValidationError("csv requires options.csv_node")

    def files(self, job):
        names = [job.name + "_info.txt"]
        suffixes = {"abc": ".abc", "hair-fbx": "_hair_contrl.fbx", "csv": ".csv", "zip": ".zip"}
        names.extend(job.name + suffixes[f] for f in job.formats)
        return names

    def export(self, job, stage):
        import maya.cmds as cmds
        if not cmds.about(batch=True):
            raise RuntimeError("Run the portable job using mayapy, not an interactive Maya scene")
        from .maya_engine import core, progress
        cmds.file(str(job.source).replace("\\", "/"), open=True, force=True, prompt=False, executeScriptNodes=False)
        config = dict(job.options)
        config.update(output_dir=str(stage), custom_name=job.name, add_timestamp=False,
                      use_auto_timeline=job.frames is None,
                      manual_start=job.frames[0] if job.frames else None,
                      manual_end=job.frames[1] if job.frames else None,
                      enable_abc="abc" in job.formats, abc_exact="abc" in job.formats,
                      abc_models=list(job.targets), enable_hair_ctrl="hair-fbx" in job.formats,
                      enable_csv="csv" in job.formats, enable_zip="zip" in job.formats)
        old_source = core._SOURCE_SCENE_NAME
        core._SOURCE_SCENE_NAME = str(job.source)
        try:
            with progress.listen(progress.log_event):
                result=core.export_group_to_abc(**config)
            if not result:
                raise RuntimeError("Maya export failed; inspect host log")
        finally:
            core._SOURCE_SCENE_NAME = old_source
