"""Read-only selection bridge, invoked only in interactive Maya."""
def pick_current():
    import sys
    cmds=sys.modules.get("maya.cmds")
    if cmds is None or cmds.about(batch=True):
        raise RuntimeError("请在 Maya 交互界面中拾取引用；独立工作台可手动填写。")
    from workflow_studio.runtime.adapters.maya.engine.reference_swap import pick
    return pick(cmds)

def pick_models():
    import sys
    cmds=sys.modules.get("maya.cmds")
    if cmds is None or cmds.about(batch=True):
        raise RuntimeError("请在 Maya 交互界面中拾取模型；独立工作台可手工填写。")
    from workflow_studio.runtime.adapters.maya.engine.abc_selection import resolve
    paths=cmds.ls(selection=True,long=True) or []
    return resolve(cmds,paths)["nodes"]
