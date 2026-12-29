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

def plan_text(plan,limit=None):
    lines=["当前场景："+plan.binding.scene_label+("（未保存修改）" if plan.binding.dirty else "")]
    for task in plan.tasks[:limit]:
        detail=[]
        if task.targets:detail.append("对象：{} 个".format(len(task.targets)))
        if task.frames is not None:detail.append("帧：{} — {}".format(*task.frames))
        lines.append(task.format.upper()+(" · "+" · ".join(detail) if detail else "")+"\n"+str(task.path))
    if limit is not None and len(plan.tasks)>limit:lines.append("另有 {} 项输出，请在预检日志核对。".format(len(plan.tasks)-limit))
    if plan.conflicts:lines.append("输出已存在，请修改输出名称。")
    if any(task.format=="abc" for task in plan.tasks):
        lines.append("ABC 当前场景导出不提供空间估算或中途取消，大文件推荐后台队列。")
    return "\n".join(lines)

def confirm_plan(parent,plan):
    msg=plan_text(plan,limit=4)+"\n将直接使用当前场景，忽略源文件路径；不会保存或重开场景。\n原生导出期间界面可能暂时无法操作，结束后恢复选择及时间。是否继续？"
    return confirm(parent,"运行当前场景",msg)

def execute(parent,graph,plan):
    w.QApplication.setOverrideCursor(c.Qt.WaitCursor)
    try:return run_live(graph,plan.binding.host,expected=plan)
    finally:w.QApplication.restoreOverrideCursor()
