"""Current-scene UI only; never auto-select live mode."""
from zgy_ui.qt import QtCore as c,QtWidgets as w
from .live import maya_available,compile_live,run_live
from .dialogs import confirm

def mode_toggle(host,parent,changed):
    box=w.QCheckBox("当前场景",parent)
    box.setToolTip("启用后使用当前 Maya 场景（包括未保存修改），不读取源文件节点；仅支持已验证的当前场景命令。")
    box.setVisible(maya_available(host))
    box.toggled.connect(changed)
    return box

def enabled(box):
    # Hidden in standalone and noninteractive hosts; do not accidentally run live.
    return box.isChecked() and not box.isHidden()

def plan_text(plan):
    return "当前场景："+plan.binding.scene_label+("（未保存修改）" if plan.binding.dirty else "")+"\n"+"\n".join(str(p) for p in plan.outputs)

def confirm_plan(parent,plan):
    msg=plan_text(plan)+"\n将直接使用当前场景，忽略源文件路径；不会保存或重开场景。\n原生导出期间界面可能暂时无法操作，结束后恢复选择及时间。是否继续？"
    return confirm(parent,"运行当前场景",msg)

def execute(parent,graph,plan):
    w.QApplication.setOverrideCursor(c.Qt.WaitCursor)
    try:return run_live(graph,plan.binding.host,expected=plan)
    finally:w.QApplication.restoreOverrideCursor()
