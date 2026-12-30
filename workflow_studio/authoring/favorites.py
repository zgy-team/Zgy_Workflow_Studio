"""Local authoring preferences. Never read or modify a graph to star a node."""
import threading

from workflow_studio.model import HASH, REF, ValidationError
from workflow_studio.module_paths import decode_json, read_bytes, safe_path
from workflow_studio.runtime.task_profile import _bytes, _replace
from workflow_studio.storage import _module_lock

_LIMIT = 1000
_MAX_BYTES = 512 * 1024
# Serialize simultaneous requests from windows served by this process. The
# existing cross-process file lock handles separate sessions on the same root.
_WRITER = threading.Lock()


def _pin(value):
    if not isinstance(value, list) or len(value) != 4 or not all(isinstance(v, str) for v in value):
        raise ValidationError("无效的收藏标识")
    host, source, ref, sha = value
    if host not in ("maya", "blender") or len(ref) > 192 or not REF.fullmatch(ref):
        raise ValidationError("无效的收藏宿主或带版本节点标识")
    if source == "builtin" and sha == "" or source in ("installed", "embedded") and HASH.fullmatch(sha):
        return tuple(value)
    raise ValidationError("无效的收藏来源或模块摘要")


def _read(path):
    try:
        raw = read_bytes(path, _MAX_BYTES, missing=True)
        if raw is None:
            return set()
        doc = decode_json(raw)
        if (not isinstance(doc, dict) or set(doc) != {"schema", "pins"} or
                type(doc["schema"]) is not int or doc["schema"] != 1 or
                not isinstance(doc["pins"], list) or len(doc["pins"]) > _LIMIT):
            raise ValidationError("无效格式")
        pins = {_pin(p) for p in doc["pins"]}
        if len(pins) != len(doc["pins"]):
            raise ValidationError("重复条目")
        return pins
    except (ValueError, ValidationError, OSError) as exc:
        raise ValidationError("本机收藏文件无法读取或格式不正确，不会覆盖原文件。") from exc


def favorites(directory, *, selection=None):
    path = safe_path(directory / "preferences" / "node-favorites.json")
    if selection is None:
        return sorted(_read(path))
    value, selected = selection
    pin = _pin(value)
    if type(selected) is not bool:
        raise ValidationError("收藏状态必须为布尔值")
    try:
        with _WRITER, _module_lock(path.parent):
            pins = _read(path)
            if (pin in pins) == selected:
                return sorted(pins)
            if selected:
                if len(pins) >= _LIMIT:
                    raise ValidationError("已达到收藏上限，请先取消部分收藏。")
                pins.add(pin)
            else:
                pins.remove(pin)
            _replace(path, _bytes(dict(schema=1, pins=sorted(pins))))
            return sorted(pins)
    except (OSError, RuntimeError) as exc:
        raise ValidationError("本机收藏暂时不能写入，请稍后重试。") from exc
