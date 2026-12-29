"""Lightweight Qt binding probe; mirrored in standalone update.py.

Keep the detection semantics identical without importing urllib/SSL/ZIP
in a normal GUI startup. Neither probe imports a Qt binding.
"""
import importlib.util
import sys

BINDINGS=("PySide2", "PySide6")


def detect_qt():
    """Find the existing PySide binding without importing Qt or starting UI.

    A loaded binding wins. Mixed Qt processes and unsupported PyQt hosts
    return None instead of attempting another binding.
    """
    loaded=[name for name in (*BINDINGS, "PyQt5", "PyQt6")
            if name in sys.modules or any(k.startswith(name+".") for k in tuple(sys.modules))]
    if loaded:
        return loaded[0] if len(loaded)==1 and loaded[0] in BINDINGS else None
    for name in BINDINGS:
        try:
            if importlib.util.find_spec(name) is not None:
                return name
        except (ImportError, ValueError):
            continue
    return None
