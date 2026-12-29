"""Bridge to the tested Maya 1.9.x export engine, without duplicating it."""
from ..runner import Adapter, Capabilities
from ..model import ValidationError


class MayaAdapter(Adapter):
    capabilities = Capabilities("maya", (".ma", ".mb"), ("abc", "hair-fbx", "csv", "zip"),
                                "Hair FBX uses the controller bake workflow; full scene FBX is not yet implemented.")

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
        from abc_hair_exporter import core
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
            if not core.export_group_to_abc(**config):
                raise RuntimeError("Maya export failed; inspect host log")
        finally:
            core._SOURCE_SCENE_NAME = old_source
