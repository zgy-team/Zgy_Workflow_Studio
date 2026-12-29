"""Native Maya graph/Studio entry, loads only a verified compatible Kit."""
def show():
    from workflow_studio.kit_bootstrap import prepare_kit
    prepare_kit()
    from workflow_studio.qt_host import show_maya
    return show_maya()
