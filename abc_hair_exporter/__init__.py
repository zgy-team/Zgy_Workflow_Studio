# -*- coding: utf-8 -*-
"""ABC / Hair Ctrl Exporter."""
__version__ = "1.11.0"


def show():
    from .ui import show_export_ui
    return show_export_ui()


def show_export_ui():
    return show()


def export_group_to_abc(*args, **kwargs):
    from .core import export_group_to_abc as export
    return export(*args, **kwargs)
