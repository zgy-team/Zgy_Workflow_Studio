# -*- coding: utf-8 -*-
"""Versioned UI preferences. Never write to the Maya scene."""
import hashlib
import json
import os
import tempfile

SCENE_KEYS = frozenset((
    "groupPath", "hairTarget", "csvNode", "controllers", "customName",
    "timelineMode", "startFrame", "endFrame", "hairResetCurves",
    "referenceOn", "referenceNode", "referenceSource", "referenceNamespace",
))
_FILENAME = "abc_hair_exporter_preferences.json"
_SCHEMA = 1
# Reusable rig paths are local project defaults as well as per-scene overrides.
# Filenames, frame ranges and destructive curve options never inherit across scenes.
REUSABLE_KEYS = frozenset(("groupPath", "hairTarget", "csvNode", "controllers"))
# 精确清单是可复用的项目模板，不随场景切换（旧场景记录保留为历史）。
EXACT_KEYS = frozenset(("abcExact", "abcModels"))
REFERENCE_KEYS = frozenset(("referenceOn","referenceNode","referenceSource","referenceNamespace"))
_MISSING = object()
_READ_WARNINGS = set()


def _project_root():
    # New portable versions always keep config next to the actual launch.py.
    return os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def _path(cmds=None):
    return os.path.join(_project_root(), "config", _FILENAME)


def _legacy_path(cmds):
    directory = cmds.internalVar(userPrefDir=True)
    if not isinstance(directory, str) or not os.path.isabs(directory):
        raise ValueError("Maya 用户设置目录不可用")
    return os.path.join(directory, _FILENAME)


def _scene(cmds):
    try:
        filename = cmds.file(query=True, sceneName=True)
        if not isinstance(filename, str):
            return None
        if not filename:
            return "__untitled__"
        if not os.path.isabs(filename):
            return None
        identity = os.path.normcase(os.path.realpath(filename))
        return hashlib.sha256(identity.encode("utf-8")).hexdigest()
    except Exception:
        return None


def _read(path):
    empty = {"schema": _SCHEMA, "general": {}, "scenes": {}}
    try:
        with open(path, "r", encoding="utf-8") as stream:
            data = json.load(stream)
    except FileNotFoundError:
        return empty
    except (ValueError, UnicodeError) as exc:
        raise ValueError("项目配置损坏，保留原文件："+str(exc)) from exc
    if not isinstance(data, dict) or data.get("schema") != _SCHEMA:
        raise ValueError("无法识别的配置版本，保留原文件")
    for key in ("general", "scenes"):
        if not isinstance(data.get(key), dict):
            raise ValueError("项目配置结构异常，保留原文件："+key)
    return data


def _project_data(cmds, path, migrate=False):
    if os.path.lexists(path):
        return _read(path)
    try:
        legacy = _legacy_path(cmds)
    except (AttributeError, RuntimeError, ValueError):
        legacy = None
    if not legacy or not os.path.isfile(legacy):
        return _read(path)
    data = _read(legacy)
    if migrate:
        try:
            if os.path.lexists(path):
                return _read(path)
            _write(path, data)
        except OSError as exc:
            _failed(cmds, "旧设置可读取，但未能迁移到项目 config", exc)
    return data


def import_portable(cmds, source):
    """Read the previous shared config only when the portable destination is absent."""
    path = _path()
    if os.path.lexists(path) or not os.path.isfile(source):
        return True
    try:
        with open(source, "r", encoding="utf-8") as stream:
            data = json.load(stream)
        if (not isinstance(data, dict) or data.get("schema") != _SCHEMA
                or not isinstance(data.get("general"), dict) or not isinstance(data.get("scenes"), dict)):
            raise ValueError("不支持的旧配置格式")
    except (OSError, ValueError) as exc:
        _failed(cmds, "跳过有问题的旧配置，尝试读取 Maya 更早的设置", exc)
        return True
    try:
        if not os.path.lexists(path):
            _write(path, data, replace=False)
        return True
    except FileExistsError:
        return True  # Another run already created a local config; never overwrite it.
    except OSError as exc:
        return _failed(cmds, "未能导入项目配置", exc)


def _typed(value, default, legacy=False):
    if type(default) is bool:
        if type(value) is bool:
            return value
        if legacy and (type(value) is int and value in (0, 1) or
                       isinstance(value, str) and value in ("0", "1")):
            return value in (1, "1")
    elif type(default) is int:
        if type(value) is int and -(2 ** 31) <= value < 2 ** 31:
            return value
    elif isinstance(default, str) and isinstance(value, str):
        return value
    elif isinstance(default, tuple):
        if isinstance(value, (tuple, list)) and len(value) == len(default) and all(
                type(item) is type(expected) for item, expected in zip(value, default)):
            return tuple(value)
    elif isinstance(default, list):
        if legacy and isinstance(value, str):
            try:
                value = json.loads(value)
            except (TypeError, ValueError):
                return _MISSING
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            return list(value)
    return _MISSING


def _has_reference(bucket):
    return (isinstance(bucket, dict)
            and isinstance(bucket.get("referenceNode"), str) and bool(bucket["referenceNode"].strip())
            and isinstance(bucket.get("referenceSource"), str) and bool(bucket["referenceSource"].strip())
            and isinstance(bucket.get("referenceNamespace"), str))


def _reference_values(data, scene):
    """Restore a coherent source identity, not a mixture of different rigs.

    Old versions wrote blank records on close in empty/new scenes. Those records
    must not mask the last valid saved identity. The checkbox is included.
    """
    local = data["scenes"].get(scene, {})
    if scene != "__untitled__" and _has_reference(local):
        return local
    if _has_reference(data["general"]):
        return data["general"]
    # Migrate older versions' saved-scene-only values on read. Blank buckets
    # from previously opened empty scenes are deliberately skipped.
    for old in reversed(list(data["scenes"].values())):
        if _has_reference(old):
            return old
    fallback = {key:data["general"][key] for key in REFERENCE_KEYS if key in data["general"]}
    if isinstance(local,dict) and scene != "__untitled__":
        fallback.update({key:local[key] for key in REFERENCE_KEYS if key in local})
    return fallback


def load(cmds, key, default):
    current_scene = _scene(cmds) if key in SCENE_KEYS else None
    suppressed = False
    try:
        data = _project_data(cmds, _path(), migrate=True)
        suppressed = data.get("suppress_legacy") is True
        if key in REFERENCE_KEYS:
            bucket = _reference_values(data,current_scene)
        else:
            bucket = data["scenes"].get(current_scene, {}) if key in SCENE_KEYS else data["general"]
        value = _typed(bucket.get(key), default) if isinstance(bucket, dict) else _MISSING
        if value is not _MISSING:
            return value
        if key in EXACT_KEYS:
            # Promote scene-only configurations once. Otherwise later ordinary
            # scene saves reorder legacy buckets and change the inferred template.
            # An explicit general empty list/False above always wins.
            defaults = {"abcExact": False, "abcModels": []}
            recovered = {}
            for old_scene in reversed(list(data["scenes"].values())):
                if not isinstance(old_scene, dict):
                    continue
                for name, fallback in defaults.items():
                    if (_typed(data["general"].get(name), fallback) is _MISSING
                            and name not in recovered):
                        old_value = _typed(old_scene.get(name), fallback)
                        if old_value is not _MISSING:
                            recovered[name] = old_value
                if key in recovered:
                    break
            if recovered:
                data["general"].update(recovered)
                try:
                    _write(_path(), data)
                except OSError as exc:
                    _failed(cmds, "旧精确清单可读取，但未能迁移到项目配置", exc)
                value = _typed(data["general"].get(key), default)
                if value is not _MISSING:
                    return value
            return default
        if key in REUSABLE_KEYS:
            value = _typed(data["general"].get(key), default)
            if value is not _MISSING:
                return value
            # V1.9.2 only stored these inside scene buckets. Recover the
            # most recently recorded value without touching the old file yet.
            for old_scene in reversed(list(data["scenes"].values())):
                if isinstance(old_scene, dict) and key in old_scene:
                    value = _typed(old_scene[key], default)
                    if value is not _MISSING:
                        return value
    except (OSError, ValueError) as exc:
        warning_key = (_path(), str(exc))
        if warning_key not in _READ_WARNINGS:
            _READ_WARNINGS.add(warning_key)
            _failed(cmds,"本地配置读取失败；未覆盖原件",exc)
        return default
    if key not in SCENE_KEYS and not suppressed:
        try:
            option = "abcExp_" + key
            if cmds.optionVar(exists=option):
                value = _typed(cmds.optionVar(q=option), default, legacy=True)
                if value is not _MISSING:
                    # On-demand migration of known keys only. Preserve the old store for rollback.
                    save(cmds, {key: value})
                    return value
        except Exception:
            pass
    return default


def historical_abc_models(cmds, exclude):
    """Return the latest distinct nonempty legacy list for explicit recovery only."""
    try:
        data = _project_data(cmds, _path())
        for bucket in reversed(list(data["scenes"].values())):
            if isinstance(bucket, dict):
                value = _typed(bucket.get("abcModels"), [])
                if value is not _MISSING and value and value != exclude:
                    return value
    except (OSError, ValueError) as exc:
        _failed(cmds, "历史清单读取失败", exc)
    return []


def save(cmds, values):
    """Commit validated values atomically; reusable rig fields also work in unsaved scenes."""
    supported = {key: value for key, value in values.items()
                 if type(value) in (bool, int, str) or
                 isinstance(value, list) and all(isinstance(item, str) for item in value) or
                 key == "windowSize" and isinstance(value, (list, tuple)) and
                 len(value) == 2 and all(type(item) is int for item in value)}
    if not supported:
        return True
    try:
        scene = _scene(cmds) if any(key in SCENE_KEYS for key in supported) else None
        general = {key: value for key, value in supported.items() if key not in SCENE_KEYS or key in REUSABLE_KEYS}
        current = {key: value for key, value in supported.items() if key in SCENE_KEYS} if scene else {}
        reference = {key: value for key, value in supported.items() if key in REFERENCE_KEYS}
        if not general and not current and not reference:
            return True
        path = _path()
        data = _project_data(cmds, path)
        if reference:
            previous_ref = _reference_values(data,scene)
            merged = {key: previous_ref[key] for key in REFERENCE_KEYS if key in previous_ref}
            merged.update(reference)
            # Do not overwrite a usable saved template with empty placeholders.
            if _has_reference(merged):
                general.update(merged)
                if scene:
                    current.update(merged)
            elif not _has_reference(data["general"]) and "referenceOn" in reference:
                general["referenceOn"] = reference["referenceOn"]
        data["general"].update(general)
        if current:
            previous = data["scenes"].pop(scene, {})
            data["scenes"][scene] = dict(previous if isinstance(previous, dict) else {}, **current)
        _write(path, data)
        return True
    except Exception as exc:
        return _failed(cmds, "设置未能写入磁盘", exc)


def _write(path, data, replace=True):
    # 临时文件与目标在同一目录，Windows 下也能原子替换。
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".abc_hair_", suffix=".tmp", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(temporary, path)
        elif os.name == "nt":
            os.rename(temporary, path)  # Atomic no-replace on Windows.
        else:
            os.link(temporary, path)  # Atomic no-replace on POSIX.
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _failed(cmds, message, error):
    try:
        cmds.warning("ABC Hair Exporter：{}：{}".format(message, error))
    except Exception:
        pass
    return False


def reset(cmds):
    """只恢复本工具偏好，并阻止从旧版 optionVar 再次迁移。"""
    try:
        path = _path(cmds)
        # 不能用本版覆盖来自未知新版格式的文件。
        _read(path)
        _write(path, {"schema": _SCHEMA, "general": {}, "scenes": {}, "suppress_legacy": True})
        return True
    except Exception as exc:
        return _failed(cmds, "无法重置本工具的设置", exc)
