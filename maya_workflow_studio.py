"""Explicit interactive Maya entry point; leaves legacy tool untouched."""
from workflow_studio.qt_host import show_maya
def show():
    return show_maya()
