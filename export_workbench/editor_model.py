"""Portable draft editing and process launch plans. No Qt/DCC imports."""
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import tempfile
import uuid

from .model import FIELDS, Job, ValidationError, read_document
from .runner import capabilities, plan

MAX_DOCUMENT = 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]


def host_specs():
    return {entry["host"]: entry for entry in capabilities()}


def new_draft(host="maya"):
    return dict(schema=1, host=host, source="", output_dir="", name="",
                formats=[], targets=[], frames=None, options={})


def validate_draft(raw):
    """Preserve incomplete drafts, but do not silently discard unknown fields."""
    if not isinstance(raw, dict) or set(raw) - FIELDS or type(raw.get("schema")) is not int or raw["schema"] != 1:
        raise ValidationError("不支持的任务草稿格式")
    caps = host_specs().get(raw.get("host"))
    if caps is None:
        raise ValidationError("未注册的宿主")
    result = new_draft(raw["host"])
    for key in ("source", "output_dir", "name"):
        value = raw.get(key, "")
        if not isinstance(value, str) or "\x00" in value:
            raise ValidationError("无效文本字段: " + key)
        result[key] = value
    formats = raw.get("formats", [])
    if (not isinstance(formats, list) or any(not isinstance(x, str) or x not in caps["formats"] for x in formats)
            or len(formats) != len(set(formats))):
        raise ValidationError("草稿包含无效、重复或当前宿主不支持的格式")
    result["formats"] = list(formats)
    targets = raw.get("targets", [])
    if not isinstance(targets, list) or any(not isinstance(x, str) or not x.strip() or "\x00" in x or "\n" in x or "\r" in x for x in targets):
        raise ValidationError("目标名单应为非空对象名数组")
    result["targets"] = list(targets)
    frames = raw.get("frames")
    if frames is not None:
        if not isinstance(frames, list) or len(frames) != 2 or any(type(x) is not int or abs(x) > 1000000 for x in frames):
            raise ValidationError("帧范围必须为两个整数")
        result["frames"] = list(frames)
    options = raw.get("options", {})
    specs = {item["key"]: item for item in caps["options"]}
    if not isinstance(options, dict) or set(options) - set(specs):
        raise ValidationError("草稿包含未识别的宿主选项")
    for key, value in options.items():
        spec = specs[key]
        kind = spec["kind"]
        valid = (
            (kind == "string" and isinstance(value, str) and "\x00" not in value and "\n" not in value and "\r" not in value)
            or (kind == "strings" and isinstance(value, list) and all(isinstance(x, str) and x.strip() and "\x00" not in x and "\n" not in x and "\r" not in x for x in value))
            or (kind == "boolean" and type(value) is bool)
            or (kind == "integer" and type(value) is int and spec["minimum"] <= value <= spec["maximum"])
            or (kind == "number" and type(value) in (int,float) and math.isfinite(value) and spec["minimum"] <= value <= spec["maximum"])
        )
        if not valid:
            raise ValidationError("无效的宿主选项: " + spec["label"])
        result["options"][key] = list(value) if isinstance(value, list) else value
    return result


def read_draft(path):
    path = Path(path)
    if path.suffix.lower() != ".json" or path.stat().st_size > MAX_DOCUMENT:
        raise ValidationError("请选择小于 1 MiB 的 JSON 任务文件")
    return validate_draft(read_document(path))


def _bytes(value):
    data = (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8")
    if len(data) > MAX_DOCUMENT:
        raise ValidationError("任务文件超过 1 MiB")
    return data


def _replace(path, data):
    fd, temp = tempfile.mkstemp(prefix=".zgy-editor-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        try:
            os.unlink(temp)
        except FileNotFoundError:
            pass


def write_draft(path, draft, allow_replace=False):
    path = Path(path)
    if path.suffix.lower() != ".json":
        raise ValidationError("任务文件必须使用 .json 扩展名")
    data = _bytes(validate_draft(draft))
    if allow_replace:
        _replace(path, data)
    else:
        # Only an explicit Save-dialog replacement permits overwrite.
        with open(path, "xb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
    return path


@dataclass(frozen=True)
class Preview:
    job: Job
    outputs: tuple
    conflicts: tuple


def preflight(draft):
    job = Job.parse(validate_draft(draft))
    _, names = plan(job)
    outputs = tuple(job.output_dir / name for name in names)
    return Preview(job, outputs, tuple(p for p in outputs if os.path.lexists(p)))


class EditorStore:
    """Separate config file, never imports or reads Maya's legacy preferences."""
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory is not None else ROOT / "config" / "workbench_editor"
        self.path = self.directory / "editor.json"
        self._signature = None
        self._invalid = False

    @staticmethod
    def defaults():
        return dict(schema=1, theme="liquid-dark", executables={}, draft=new_draft(), drafts={}, last_profile="")

    @staticmethod
    def _validate(value):
        if (not isinstance(value, dict) or set(value) != {"schema","theme","executables","draft","drafts","last_profile"}
                or type(value["schema"]) is not int or value["schema"] != 1):
            raise ValidationError("编辑器配置格式无效")
        from zgy_ui.theme import THEME_IDS
        if value["theme"] not in THEME_IDS:
            raise ValidationError("编辑器主题无效")
        exe = value["executables"]
        if not isinstance(exe, dict) or set(exe) - set(host_specs()) or any(not isinstance(v,str) or "\x00" in v for v in exe.values()):
            raise ValidationError("编辑器宿主路径配置无效")
        if not isinstance(value["last_profile"], str) or "\x00" in value["last_profile"]:
            raise ValidationError("编辑器任务路径无效")
        drafts = value["drafts"]
        if not isinstance(drafts,dict) or set(drafts) - set(host_specs()):
            raise ValidationError("编辑器宿主草稿配置无效")
        drafts = {key:validate_draft(draft) for key,draft in drafts.items()}
        if any(key!=draft["host"] for key,draft in drafts.items()):
            raise ValidationError("编辑器宿主草稿与标识不符")
        return dict(schema=1, theme=value["theme"], executables=dict(exe),
                    draft=validate_draft(value["draft"]), drafts=drafts, last_profile=value["last_profile"])

    def _raw(self):
        if self.path.is_symlink() or self.directory.is_symlink():
            raise ValidationError("拒绝通过符号链接访问编辑器配置")
        try:
            if self.path.stat().st_size > MAX_DOCUMENT:
                raise ValidationError("编辑器配置超过大小限制")
            return self.path.read_bytes()
        except FileNotFoundError:
            return None

    def load(self):
        try:
            raw = self._raw()
            self._signature = hashlib.sha256(raw).digest() if raw is not None else None
            if raw is None:
                return self.defaults()
            return self._validate(read_document(self.path))
        except (OSError, ValueError, TypeError, KeyError):
            self._invalid = True
            raise

    def save(self, state):
        if self._invalid:
            raise RuntimeError("旧编辑器配置读取失败，已保护原文件，未写入")
        state = self._validate(state)
        raw = self._raw()
        signature = hashlib.sha256(raw).digest() if raw is not None else None
        if signature != self._signature:
            raise RuntimeError("其他编辑器已改变配置，拒绝覆盖")
        data = _bytes(state)
        if data == raw:
            return
        self.directory.mkdir(parents=True, exist_ok=True)
        _replace(self.path, data)
        self._signature = hashlib.sha256(data).digest()


def resolve_program(host, value):
    expected = {"maya": "mayapy", "blender": "blender"}[host]
    value = value.strip() or expected
    discovered = shutil.which(value)
    path = Path(discovered) if discovered else Path(value)
    if not path.is_file() or path.name.lower() not in {expected, expected+".exe"}:
        raise ValidationError("请选择实际宿主可执行文件: " + expected)
    return str(path.resolve())


def arguments(host, profile, token=None, receipt=None):
    runner = str(ROOT / "run_export_job.py")
    tail = ["run", str(profile)]
    if token is not None:
        tail += ["--run-id", token, "--receipt", str(receipt)]
    if host == "maya":
        return [runner] + tail
    if host == "blender":
        return ["--background", "--factory-startup", "--disable-autoexec", "--python-exit-code", "17",
                "--python", runner, "--"] + tail
    raise ValidationError("未注册的宿主")


def command_text(host, profile, executable="", windows=None):
    """Display/copy only; actual execution always uses argv, never this string."""
    exe = executable.strip() or {"maya":"mayapy","blender":"blender"}[host]
    argv = [exe] + arguments(host, profile)
    windows = os.name == "nt" if windows is None else windows
    if windows:
        return "& " + " ".join("'" + arg.replace("'","''") + "'" for arg in argv)
    return " ".join(shlex.quote(arg) for arg in argv)


@dataclass
class RunRequest:
    program: str
    args: list
    directory: Path
    env: dict
    outputs: tuple
    receipt: Path
    token: str
    temporary: object

    def close(self):
        if self.temporary is not None:
            self.temporary.cleanup()
            self.temporary = None


def prepare_run(draft, executable):
    preview = preflight(draft)
    if preview.conflicts:
        raise FileExistsError("预检发现已有输出；必须更改名称或目录")
    program = resolve_program(preview.job.host, executable)
    temp = tempfile.TemporaryDirectory(prefix="zgy-workbench-run-")
    try:
        directory = Path(temp.name)
        profile = directory/"job.json"
        receipt = directory/"receipt.json"
        token = uuid.uuid4().hex
        write_draft(profile, draft)
        env = dict(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1", PYTHONPATH=str(ROOT))
        if preview.job.host == "maya":
            env["MAYA_APP_DIR"] = str(directory/"maya_app")
        else:
            env.update(BLENDER_USER_CONFIG=str(directory/"blender_config"),
                       BLENDER_USER_SCRIPTS=str(directory/"blender_scripts"),
                       BLENDER_USER_DATAFILES=str(directory/"blender_data"))
        return RunRequest(program, arguments(preview.job.host, profile, token, receipt), directory,
                          env, preview.outputs, receipt, token, temp)
    except BaseException:
        temp.cleanup()
        raise
