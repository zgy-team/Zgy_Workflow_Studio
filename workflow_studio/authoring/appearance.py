"""Project-local visual preferences; no graph or queue access."""
import threading
from pathlib import Path

from workflow_studio.model import ValidationError
from workflow_studio.module_paths import decode_json, read_bytes, safe_path
from workflow_studio.runtime.task_profile import _bytes, _replace
from workflow_studio.storage import _module_lock

_DEFAULT = {"theme": "liquid-dark", "quality": "full"}
_ALLOWED = {"theme": ("liquid-dark", "daiqing-dark", "heritage"),
            "quality": ("full", "minimal")}
_MAX_BYTES = 1024
_WRITER = threading.Lock()


def _value(field, value):
    if field not in _ALLOWED or not isinstance(value, str) or value not in _ALLOWED[field]:
        raise ValidationError("不支持的外观设置")
    return value


def _read(path, *, missing=True):
    try:
        raw = read_bytes(path, _MAX_BYTES, missing=missing)
        if raw is None:
            return dict(_DEFAULT)
        doc = decode_json(raw)
        if (not isinstance(doc, dict) or set(doc) != {"schema", "theme", "quality"} or
                type(doc["schema"]) is not int or doc["schema"] != 1):
            raise ValidationError("无效的外观配置格式")
        return {field: _value(field, doc[field]) for field in _ALLOWED}
    except (ValueError, ValidationError, OSError) as exc:
        raise ValidationError("本机外观配置无法读取或格式不正确，不会覆盖原文件。") from exc


def appearance(directory, *, change=None):
    path = safe_path(Path(directory) / "preferences" / "appearance.json")
    if change is None:
        return _read(path)
    field, value = change
    _value(field, value)
    try:
        # The identical lock as existing favorites protects read-modify-write
        # across ports/processes. Lock contention rejects rather than guessing.
        with _WRITER, _module_lock(path.parent):
            current = _read(path)
            if current[field] == value:
                return current
            current[field] = value
            _replace(path, _bytes(dict(schema=1, **current)))
            saved = _read(path, missing=False)
            if saved != current:
                raise ValidationError("本机外观写入结果未确认，请重新读取设置。")
            return saved
    except (OSError, RuntimeError) as exc:
        raise ValidationError("本机外观暂时不能写入，请稍后重试。") from exc
