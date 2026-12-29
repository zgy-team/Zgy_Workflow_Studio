# -*- coding: utf-8 -*-
"""Select a validated cached UI kit once per Maya process, or bundled fallback."""
import importlib
import importlib.util
from pathlib import Path
import sys
from . import kit_update

EXPECTED_VERSION=kit_update.BUILTIN
ALIAS=__package__+"._zgy_ui"
PROJECT=Path(__file__).resolve().parent.parent
LOAD_WARNING=""
# Stored on sys, not the exporter package, because launch.py may unload the
# exporter modules when switching directories. A chosen kit cannot hot-swap.
_PINS=getattr(sys,"_abc_kit_process_pins",{})
sys._abc_kit_process_pins=_PINS
_PIN_KEY=str(PROJECT)


def binding():
    if "PySide6.QtWidgets" in sys.modules and "PySide2.QtWidgets" not in sys.modules:return "PySide6"
    if "PySide2.QtWidgets" in sys.modules:return "PySide2"
    try:
        from PySide2 import QtWidgets
        return "PySide2"
    except ImportError:
        try:
            from PySide6 import QtWidgets
            return "PySide6"
        except ImportError:
            # Standalone token tests intentionally do not import Qt.
            return "PySide2"


def _clear():
    for name in tuple(sys.modules):
        if name==ALIAS or name.startswith(ALIAS+"."):del sys.modules[name]


def _load(pkg,version,validate_runtime=False):
    path=pkg/"__init__.py"
    spec=importlib.util.spec_from_file_location(ALIAS,str(path),submodule_search_locations=[str(pkg)])
    if spec is None or spec.loader is None:raise RuntimeError("缺少 UI Kit")
    instance=importlib.util.module_from_spec(spec)
    sys.modules[ALIAS]=instance
    old=sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode=True
        spec.loader.exec_module(instance)
        if instance.__version__!=version:raise RuntimeError("UI Kit 版本不一致")
        if validate_runtime:
            for file,names in kit_update.REQUIRED.items():
                if not file.endswith(".py") or file=="__init__.py":continue
                module=importlib.import_module(ALIAS+"."+file[:-3])
                if not all(hasattr(module,name) for name in names):raise RuntimeError("UI Kit 接口不匹配："+file)
            theme=importlib.import_module(ALIAS+".theme")
            if tuple(theme.THEME_IDS[:5])!=("daiqing-dark","daiqing-light","heritage","liquid-dark","liquid-light"):
                raise RuntimeError("UI Kit 主题 ID 不兼容")
        return instance
    except Exception:
        _clear();raise
    finally:
        sys.dont_write_bytecode=old


def load_kit():
    global LOAD_WARNING
    loaded=sys.modules.get(ALIAS)
    if loaded is not None:return loaded
    builtin=PROJECT/"zgy_ui"
    pin=_PINS.get(_PIN_KEY)
    store=kit_update.Store(PROJECT,binding())
    try:
        if pin is None:
            selected=store.pointer()["active"]
        else:
            selected=pin["identity"]
        if selected is not None:
            pkg=store.validate(selected)
            result=_load(pkg,selected["version"],True)
            _PINS[_PIN_KEY]={"identity":selected}
            return result
    except Exception as exc:
        LOAD_WARNING="缓存 UI Kit 未能加载，已回退内置："+str(exc)
    _PINS[_PIN_KEY]={"identity":None}
    return _load(builtin,EXPECTED_VERSION)


kit=load_kit()
