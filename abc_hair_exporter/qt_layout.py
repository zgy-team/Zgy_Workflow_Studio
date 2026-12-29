# -*- coding: utf-8 -*-
"""ABC Hair Exporter 原生 Qt 布局。导出、场景和持久化只通过控制器调用。"""
import os
from .ui_kit_boundary import kit as _kit
from ._zgy_ui.qt import QtCore, QtGui, QtWidgets
from ._zgy_ui import __version__ as kit_version
from ._zgy_ui.theme import THEME_IDS, THEMES, apply_theme, theme_for, status_colors
from ._zgy_ui.widgets import role, label as text, button, row as horizontal, GlassCard, scroll_page, SidebarPages, GlassCheckBox
from ._zgy_ui.material import GlassSurface
from ._zgy_ui.liquid import LiquidComboBox
from . import __version__

from .kit_update_panel import KitUpdatePanel
from .kit_update import ver
ver(kit_version)


class QueueRowDelegate(QtWidgets.QStyledItemDelegate):
    """Two-line rows with semantic status badge; no per-row widgets."""
    def sizeHint(self, option, index):
        base = super(QueueRowDelegate,self).sizeHint(option,index)
        return QtCore.QSize(base.width(), max(46, base.height()))

    def paint(self,painter,option,index):
        data = index.data(QtCore.Qt.UserRole)
        if not isinstance(data,dict):
            return super(QueueRowDelegate,self).paint(painter,option,index)
        tokens = theme_for(self.parent())
        painter.save()
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing,True)
            rect = QtCore.QRectF(option.rect.adjusted(2,1,-2,-1))
            selected = bool(option.state & QtWidgets.QStyle.State_Selected)
            hovered = bool(option.state & QtWidgets.QStyle.State_MouseOver)
            if selected or hovered:
                painter.setPen(QtCore.Qt.NoPen)
                painter.setBrush(QtGui.QColor(tokens["selected"] if selected else tokens["surface"]))
                painter.drawRoundedRect(rect,5,5)
            if selected:
                painter.fillRect(QtCore.QRectF(rect.left(),rect.top()+5,2,rect.height()-10),QtGui.QColor(tokens["accent"]))
            painter.setPen(QtGui.QColor(tokens["border"]))
            painter.drawLine(QtCore.QPointF(rect.left()+9,rect.bottom()),QtCore.QPointF(rect.right()-9,rect.bottom()))
            state=str(data.get("status","等待"))
            bg,fg=status_colors(tokens,state)
            width=61
            badge=QtCore.QRectF(rect.right()-width-7,rect.top()+9,width,23)
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor(bg))
            painter.drawRoundedRect(badge,5,5)
            badge_font=QtGui.QFont(option.font)
            badge_font.setPointSizeF(8.5)
            badge_font.setBold(True)
            painter.setFont(badge_font)
            painter.setPen(QtGui.QColor(fg))
            painter.drawText(badge,QtCore.Qt.AlignCenter,state)

            left=rect.left()+11
            text_width=int(max(1,badge.left()-left-8))
            title_font=QtGui.QFont(option.font)
            title_font.setBold(True)
            painter.setFont(title_font)
            painter.setPen(QtGui.QColor(tokens["text"]))
            title=QtGui.QFontMetrics(title_font).elidedText(str(data.get("title","")),QtCore.Qt.ElideMiddle,text_width)
            painter.drawText(QtCore.QRectF(left,rect.top()+4,text_width,21),QtCore.Qt.AlignVCenter|QtCore.Qt.AlignLeft,title)
            sub_font=QtGui.QFont(option.font)
            sub_font.setPointSizeF(8.5)
            painter.setFont(sub_font)
            painter.setPen(QtGui.QColor(tokens["subtle"]))
            subtitle=QtGui.QFontMetrics(sub_font).elidedText(str(data.get("subtitle","")),QtCore.Qt.ElideRight,text_width)
            painter.drawText(QtCore.QRectF(left,rect.top()+24,text_width,17),QtCore.Qt.AlignVCenter|QtCore.Qt.AlignLeft,subtitle)
        finally:
            painter.restore()


class QueueDropList(QtWidgets.QListWidget):
    """A dedicated local-file drop target; never lets Maya open a dropped scene."""
    def __init__(self, on_drop, parent=None):
        super(QueueDropList,self).__init__(parent)
        self.on_drop = on_drop
        self.drop_enabled = True
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragEnabled(False)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DropOnly)
        self.setDefaultDropAction(QtCore.Qt.CopyAction)
        self.setDropIndicatorShown(False)
        self.setTextElideMode(QtCore.Qt.ElideMiddle)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setSizeAdjustPolicy(QtWidgets.QAbstractScrollArea.AdjustIgnored)
        self.setUniformItemSizes(True)
        self.setProperty("dqRole","queueList")
        self.setItemDelegate(QueueRowDelegate(self))
        self.setMouseTracking(True)
        self.setAccessibleName("批量导出队列，可拖拽 Maya 文件")

    def sizeHint(self):
        return QtCore.QSize(260,min(254,max(145,self.count()*46+8)))

    def set_drop_enabled(self, enabled):
        self.drop_enabled = bool(enabled)
        self.updateGeometry()
        self.viewport().update()

    def _highlight(self, active):
        if self.property("dqDropActive") != bool(active):
            self.setProperty("dqDropActive", bool(active))
            self.style().unpolish(self)
            self.style().polish(self)
            self.viewport().update()

    def _accept_urls(self, event):
        if event.mimeData().hasUrls():
            event.setDropAction(QtCore.Qt.CopyAction)
            event.accept()
            self._highlight(self.drop_enabled)
        else:
            event.ignore()

    def dragEnterEvent(self, event):
        self._accept_urls(event)

    def dragMoveEvent(self, event):
        self._accept_urls(event)

    def dragLeaveEvent(self, event):
        self._highlight(False)
        event.accept()

    def dropEvent(self, event):
        self._highlight(False)
        if not event.mimeData().hasUrls():
            event.ignore()
            return
        # Consume the drop inside our UI, even when the exporter is busy or the
        # selection contains non-Maya files. The shared controller rejects them.
        event.setDropAction(QtCore.Qt.CopyAction)
        event.accept()
        paths = [url.toLocalFile() if url.isLocalFile() else "" for url in event.mimeData().urls()]
        self.on_drop(paths)

    def paintEvent(self, event):
        super(QueueDropList,self).paintEvent(event)
        if self.count() != 0:
            return
        tokens = theme_for(self)
        painter = QtGui.QPainter(self.viewport())
        painter.setRenderHint(QtGui.QPainter.Antialiasing,True)
        center=self.viewport().rect().center()
        active=bool(self.property("dqDropActive"))
        # 文件图标和角标保持轻量，避免大段提示撑宽窄窗口。
        if self.viewport().height()>=95:
            icon=QtCore.QRectF(center.x()-13,center.y()-43,26,31)
            painter.setPen(QtGui.QPen(QtGui.QColor(tokens["accent"] if active else tokens["subtle"]),1.6))
            painter.setBrush(QtCore.Qt.NoBrush)
            painter.drawRoundedRect(icon,4,4)
            painter.drawLine(QtCore.QPointF(icon.left()+6,icon.top()+10),QtCore.QPointF(icon.right()-6,icon.top()+10))
            painter.drawLine(QtCore.QPointF(icon.left()+6,icon.top()+17),QtCore.QPointF(icon.right()-10,icon.top()+17))
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(QtGui.QColor(tokens["accent"]))
            painter.drawEllipse(QtCore.QRectF(icon.right()-6,icon.bottom()-6,14,14))
            painter.setPen(QtGui.QPen(QtGui.QColor(tokens["accent_text"]),1.5))
            painter.drawLine(QtCore.QPointF(icon.right()-3,icon.bottom()+1),QtCore.QPointF(icon.right()+5,icon.bottom()+1))
            painter.drawLine(QtCore.QPointF(icon.right()+1,icon.bottom()-3),QtCore.QPointF(icon.right()+1,icon.bottom()+5))
        painter.setPen(QtGui.QColor(tokens["text"]))
        font=QtGui.QFont(self.font());font.setBold(True)
        painter.setFont(font)
        title="拖入 Maya 场景文件" if self.drop_enabled else "导出结束后再添加文件"
        painter.drawText(QtCore.QRectF(5,center.y()+1,max(0,self.viewport().width()-10),24),QtCore.Qt.AlignCenter,title)
        font.setBold(False);font.setPointSizeF(9)
        painter.setFont(font)
        painter.setPen(QtGui.QColor(tokens["muted"]))
        painter.drawText(QtCore.QRectF(5,center.y()+25,max(0,self.viewport().width()-10),19),
                         QtCore.Qt.AlignCenter,".ma / .mb · 支持多选和文件夹" if self.drop_enabled else "现有任务不会被修改")
        painter.end()


def sync_timeline_readout(owner, scene_range):
    """只更新阅读状态；不要改写手动帧、场景或持久化配置。"""
    controls = owner.controls
    stack = controls.get("timelineReadout")
    if stack is None:
        return
    manual = controls["timelineMode"].currentIndex() == 1
    if not manual and scene_range is not None:
        start, end = scene_range
        label = "场景有效范围：{} ~ {}".format(start, end)
        if controls["sceneRange"].text() != label:
            controls["sceneRange"].setText(label)
    stack.setCurrentIndex(int(manual))


def build_window(owner):
    w = QtWidgets
    owner.setProperty("dqRoot",True)
    owner.setAttribute(QtCore.Qt.WA_StyledBackground,True)
    root = w.QVBoxLayout(owner)
    root.setContentsMargins(12, 10, 12, 9)
    root.setSpacing(7)
    owner.setMinimumSize(330, 360)
    resource = os.path.join(os.path.dirname(__file__), "resources")
    icon = QtGui.QIcon(os.path.join(resource, "icons", "abc_hair_exporter.png"))
    if not icon.isNull():
        owner.setWindowIcon(icon)

    def register(key, widget):
        owner.controls[key] = widget
        return widget

    def card(layout, title):
        panel = GlassCard(title)
        panel.content.setContentsMargins(12, 9, 12, 9)
        panel.content.setSpacing(5)
        layout.addWidget(panel)
        return panel.content

    def page(tabs, name, icon):
        scroller, layout = scroll_page()
        tabs.addTab(scroller, name, icon)
        return layout

    def group(layout, groups=None):
        block = role(w.QWidget(), "block")
        col = w.QVBoxLayout(block)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(5)
        layout.addWidget(block)
        if groups is not None:
            groups.append(block)
        return col

    def check(key, label, default, callback=None):
        field = GlassCheckBox(label)
        owner.bind(key, field, default, callback)
        return field

    def line(key, default, caption, callback=None):
        field = w.QLineEdit()
        field.setSizePolicy(w.QSizePolicy.Ignored, w.QSizePolicy.Fixed)
        field.setMinimumWidth(48)
        field.setAccessibleName(caption)
        owner.bind(key, field, default, callback)
        return field

    def pick(layout, key, default, caption, label, callback, on_edit=None, field_label=None):
        field = line(key, default, caption, on_edit)
        field.setPlaceholderText(caption)
        if field_label:
            tag=text(field_label,"fieldLabel",False)
            tag.setFixedWidth(48)
            row=horizontal(layout,tag,field,button(label,callback,"ghost"))
            row.setStretch(1,1)
        else:
            row=horizontal(layout,field,button(label,callback,"accentOutline"))
            row.setStretch(0,1)
        return field

    def field_row(layout, caption, field):
        tag=text(caption,"fieldLabel",False)
        tag.setFixedWidth(48)
        horizontal(layout,tag,field).setStretch(1,1)
        return field

    def divider(layout):
        line_widget=role(w.QFrame(),"divider")
        line_widget.setFixedHeight(1)
        layout.addWidget(line_widget)

    def stat_card(layout, label, key, kind):
        panel=role(w.QFrame(),"stat")
        col=w.QVBoxLayout(panel)
        col.setContentsMargins(7,4,7,4)
        col.setSpacing(0)
        value=register(key,text("0",kind,False))
        value.setAlignment(QtCore.Qt.AlignCenter)
        caption=text(label,"statLabel",False)
        caption.setAlignment(QtCore.Qt.AlignCenter)
        col.addWidget(value)
        col.addWidget(caption)
        if key=="queueStatIssue":
            panel.setToolTip("异常包含失败、部分完成与中断任务")
        layout.addWidget(panel,1)


    def spin(key, default, label, lower=-2147483647):
        field = w.QSpinBox()
        field.setRange(lower, 2147483647)
        field.setSizePolicy(w.QSizePolicy.Ignored, w.QSizePolicy.Fixed)
        field.setMinimumWidth(58)
        field.setButtonSymbols(w.QAbstractSpinBox.NoButtons)
        field.setAccessibleName(label)
        field.setKeyboardTracking(False)
        owner.bind(key, field, default, owner._update_preview)
        return field

    def range_label(label, field):
        panel = w.QWidget()
        lay = w.QHBoxLayout(panel)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        lay.addWidget(text(label, "muted", False))
        lay.addWidget(field,1)
        return panel

    def log_text(key, initial):
        box = w.QPlainTextEdit(initial)
        box.setReadOnly(True)
        box.setLineWrapMode(w.QPlainTextEdit.WidgetWidth)
        box.setWordWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
        box.setAccessibleName("文件预览" if key == "filePreview" else "导出结果")
        return register(key, box)

    head = w.QHBoxLayout()
    head.setSpacing(8)
    emblem = w.QLabel()
    emblem.setFixedSize(34,34)
    emblem.setPixmap(icon.pixmap(34,34))
    emblem.setAccessibleName("导出器图标")
    head.addWidget(emblem)
    labels = w.QVBoxLayout()
    labels.setSpacing(0)
    labels.addWidget(register("hero", text("导出工作台","title",False)))
    labels.addWidget(register("subtitle", text("ABC / FBX / CSV · V" + __version__,"subtitle",False)))
    head.addLayout(labels,1)
    theme_box = LiquidComboBox()
    theme_box.setAccessibleName("界面主题")
    theme_box.setToolTip("切换五种主题；Liquid 使用实际像素折射（若 NumPy 不可用则自动静态回退）")
    for theme_id in THEME_IDS:
        theme_box.addItem(THEMES[theme_id]["label"])
    theme_box.setMinimumContentsLength(6)
    theme_box.setSizeAdjustPolicy(w.QComboBox.AdjustToMinimumContentsLengthWithIcon)
    theme_box.setFixedWidth(115)
    def change_theme():
        selected=theme_box.currentIndex()
        apply_theme(owner,selected)
        # Dense production tool layout: retain the existing 472px overview
        # density without altering the shared kit or Maya global stylesheet.
        owner.setStyleSheet(owner.styleSheet()+"""
QWidget[dqRoot="true"] QLabel[dqRole="title"] { font-size:19px; }
QWidget[dqRoot="true"] QLabel[dqRole="heading"] { font-size:14px; }
QWidget[dqRoot="true"] QPushButton, QWidget[dqRoot="true"] QToolButton { min-height:22px; padding:2px 8px; }
QWidget[dqRoot="true"] QPushButton[dqRole="primary"] { min-height:27px; }
QWidget[dqRoot="true"] QLineEdit, QWidget[dqRoot="true"] QComboBox, QWidget[dqRoot="true"] QSpinBox { min-height:21px; }
QWidget[dqRoot="true"] QCheckBox[dqRole="task"] { padding:4px 5px; }
""")
        if callable(getattr(type(owner),"_theme_changed",None)):
            owner._theme_changed(selected)
    owner.bind("uiTheme",theme_box,0,change_theme)
    head.addWidget(theme_box)
    root.addLayout(head)
    # The shelf action is not a theme option and is never visually "active".
    secondary = w.QHBoxLayout()
    secondary.addWidget(text("EXPORT WORKSPACE  /  ZGY","subtitle",False),1)
    secondary.addWidget(register("shelf",button("添加到工具架",owner._install_shelf_button,"ghost")))
    root.addLayout(secondary)

    tabs = register("body", SidebarPages())
    root.addWidget(tabs,1)
    overview = page(tabs,"总览","overview")
    abc_page = page(tabs,"ABC","mesh")
    hair_page = page(tabs,"Hair","hair")
    csv_page = page(tabs,"CSV","csv")
    reference_page = page(tabs,"引用","reference")
    queue_tab_index=tabs.count()
    queue_page = page(tabs,"队列","queue")
    result_page = page(tabs,"结果","result")
    settings_page = page(tabs,"设置","settings")

    tasks = card(overview,"导出任务")
    task_widgets=[]
    for key,caption,full,default in (("abcOn","ABC","ABC Alembic 缓存",True),("hairOn","FBX","Hair FBX 控制器",False),("csvOn","CSV","属性 CSV 采样",False)):
        field=role(check(key,caption,default,owner._sync_enabled),"task")
        field.setAccessibleName(full)
        field.setToolTip(full)
        task_widgets.append(field)
    task_row=horizontal(tasks,*task_widgets)
    task_row.setSpacing(5)
    for i in range(3): task_row.setStretch(i,1)
    background_mode = check("backgroundOn","后台导出（可取消、续传）",True,owner._update_preview)
    background_mode.setToolTip("导出在场景副本中执行，不把临时层、Cube 或归零写回当前场景。")
    tasks.addWidget(background_mode)
    outputs = card(overview,"输出位置")
    pick(outputs,"outputDir","","导出目录","浏览目录",owner._browse_output_dir,owner._on_output_dir_changed,field_label="目录")
    dir_status=register("outputDirStatus",text("请设置有效的输出目录。","muted"))
    estimate_button=register("spaceEstimate",button("空间预估",owner._estimate_space,"ghost"))
    horizontal(outputs,dir_status,estimate_button).setStretch(0,1)
    pick(outputs,"customName","","留空跟随场景","取场景名",owner._pick_scene_name,field_label="文件名")
    zip_check=check("enableZip","打包 ZIP",True,owner._update_preview)
    zip_check.setToolTip("打包 ZIP，同时保留原导出文件")
    zip_check.setAccessibleName("打包 ZIP（保留源文件）")
    horizontal(outputs,check("addTimestamp","添加时间戳",True,owner._update_preview),zip_check)

    estimate_label=register("spacePreview",text("尚未估算 · 导出前自动检查","preview"))
    estimate_label.setWordWrap(True)
    outputs.addWidget(estimate_label)
    estimate_label.hide()
    risk=check("spaceRisk","允许按较小估算尝试（仅后台）",False,owner._update_preview)
    risk.setToolTip("仅放宽保守的预估上限；较小估算、实际打包/发布与磁盘保留空间检查仍有效。")
    outputs.addWidget(risk)
    risk.setVisible(risk.isChecked())

    timing = card(overview,"动画范围")
    mode = LiquidComboBox()
    mode.setAccessibleName("时间轴来源")
    mode.addItems(["场景时间轴","手动范围"])
    owner.bind("timelineMode",mode,0,owner._sync_enabled)
    horizontal(timing,mode,button("刷新范围",owner._update_preview,"ghost")).setStretch(0,1)
    readout = register("timelineReadout", w.QStackedWidget())
    scene_range = register("sceneRange", text("场景有效范围：--", "preview"))
    scene_range.setAccessibleName("只读场景有效范围")
    readout.addWidget(scene_range)
    manual_range = w.QWidget()
    manual_layout = w.QVBoxLayout(manual_range)
    manual_layout.setContentsMargins(0, 0, 0, 0)
    horizontal(manual_layout,range_label("起始帧",spin("startFrame",1,"起始帧")),
               range_label("结束帧",spin("endFrame",120,"结束帧"))).setSpacing(4)
    readout.addWidget(manual_range)
    manual_range.setSizePolicy(w.QSizePolicy.Ignored,w.QSizePolicy.Preferred)
    timing.addWidget(readout)
    sync_timeline_readout(owner,None)
    ranges = w.QGridLayout()
    ranges.setContentsMargins(0, 0, 0, 0)
    ranges.setHorizontalSpacing(12)
    ranges.setVerticalSpacing(3)
    ranges.setColumnStretch(1, 1)
    for row, key, caption in ((0, "abcPreview", "ABC 导出"),
                               (1, "hairPreview", "Hair 烘焙"),
                               (2, "fbxPreview", "FBX 导出"),
                               (4, "csvPreview", "CSV 采样")):
        ranges.addWidget(text(caption,"fieldLabel",False), row, 0, QtCore.Qt.AlignTop)
        item = register(key,text("--","preview"))
        item.setAccessibleName(caption + "范围")
        ranges.addWidget(item, row, 1, QtCore.Qt.AlignTop)
    note = register("fbxNotes",text("","muted"))
    note.hide()
    ranges.addWidget(note, 3, 1)
    timing.addLayout(ranges)

    overview.addStretch(1)

    geo = card(abc_page,"Alembic 导出范围")
    abc_options = group(geo, owner.abc_controls)
    abc_options.addWidget(check("abcExact","只导出精确模型清单",False,owner._sync_enabled))
    root_panel = w.QWidget()
    root_layout = w.QVBoxLayout(root_panel)
    root_layout.setContentsMargins(0,0,0,0)
    root_layout.addWidget(text("根节点模式：包含所有子级","muted"))
    pick(root_layout,"groupPath","Geometry","例如 |Character|Geometry","拾取根节点",owner._pick_group,field_label="根节点")
    abc_options.addWidget(register("abcRootPanel",root_panel))
    exact_panel = w.QWidget()
    exact_layout = w.QVBoxLayout(exact_panel)
    exact_layout.setContentsMargins(0,0,0,0)
    exact_layout.addWidget(register("abcModelCount",text("已拾取：0 个","muted")))
    horizontal(exact_layout,*[button(label,cb,"danger" if label=="清空" else "ghost") for label,cb in (
        ("拾取",owner._pick_abc_models),("追加",owner._add_abc_models),
        ("移除",owner._remove_abc_models),("清空",owner._clear_abc_models))])
    model_list = register("abcModelList",w.QListWidget())
    model_list.setSelectionMode(w.QAbstractItemView.ExtendedSelection)
    model_list.setMinimumHeight(90)
    model_list.setMaximumHeight(160)
    model_list.setAccessibleName("ABC 精确模型清单")
    model_list.itemDoubleClicked.connect(lambda item:owner._select_abc_models())
    model_list.setHorizontalScrollMode(w.QAbstractItemView.ScrollPerPixel)
    model_list.setSizeAdjustPolicy(w.QAbstractScrollArea.AdjustIgnored)
    exact_layout.addWidget(model_list)
    horizontal(exact_layout,button("检查模型清单",owner._refresh_abc_models),
               button("恢复历史清单",owner._restore_abc_models,"ghost"))
    exact_layout.addWidget(register("abcModelPersistence",text("项目清单 · 切换场景不清空","muted")))
    exact_layout.addWidget(text("多选模型本身；组不自动展开。双击定位。","muted"))
    abc_options.addWidget(register("abcExactPanel",exact_panel))
    root_panel.setVisible(not owner.controls["abcExact"].isChecked())
    exact_panel.setVisible(owner.controls["abcExact"].isChecked())
    pre = card(abc_page,"解算预热")
    pre.addWidget(check("preRollOn","启用临时动画层预热（仅 ABC）",False,owner._sync_enabled))
    pre_options = group(pre,owner.pre_controls)
    owner.controls["preOptionsPanel"]=pre_options.parentWidget()
    pre.addWidget(register("preDisabledHint",text("启用 ABC 与预热后显示预热帧和临时层设置。","muted")))
    pre_options.addWidget(range_label("预热帧数",spin("preRollFrames",20,"预热帧数",0)))
    pre_options.addWidget(check("resetDefault","预热帧关键到属性默认值",True,owner._update_preview))
    pre_options.addWidget(check("restoreTL","导出后恢复原时间轴",False,owner._update_preview))
    pre_options.addWidget(check("keepLayer","保留临时层（调试用）",False,owner._update_preview))
    owner.controls["preOptionsPanel"].setVisible(owner.controls["preRollOn"].isChecked())
    owner.controls["preDisabledHint"].setVisible(not owner.controls["preRollOn"].isChecked())
    pose_card = card(abc_page,"共享角色控制器")
    pose = group(pose_card,owner.pose_controls)
    pose.addWidget(register("controllerCount",text("已拾取：0 个","muted")))
    horizontal(pose,*[button(label,cb,"danger" if label=="清空" else "ghost") for label,cb in (
        ("拾取",owner._pick_controllers),("追加",owner._add_controllers),
        ("移除",owner._remove_controllers),("清空",owner._clear_controllers))])
    controllers = register("controllerList",w.QListWidget())
    controllers.setSelectionMode(w.QAbstractItemView.ExtendedSelection)
    controllers.setMinimumHeight(90)
    controllers.setMaximumHeight(160)
    controllers.setAccessibleName("角色控制器列表")
    controllers.itemDoubleClicked.connect(lambda item:owner._select_controllers())
    remove_key = QtGui.QShortcut if hasattr(QtGui,"QShortcut") else w.QShortcut
    remove = remove_key(QtGui.QKeySequence(QtCore.Qt.Key_Delete),controllers)
    remove.setContext(QtCore.Qt.WidgetShortcut)
    remove.activated.connect(owner._remove_controllers)
    pose.addWidget(controllers)
    pose.addWidget(text("ABC 预热与 Hair 默认姿势共用。双击定位，Delete 移除。","muted"))
    abc_page.addStretch(1)

    hair = card(hair_page,"Hair 骨骼与 Cube")
    hair_options = group(hair,owner.hair_controls)
    pick(hair_options,"hairTarget","FKHead_M","目标骨骼 / Transform","拾取目标",owner._pick_hair_target,field_label="目标")
    field_row(hair_options,"Cube 名",line("hairCtrlName","hair_contrl","Hair Cube 名称",owner._update_preview))
    hair_options.addWidget(check("hairZeroPreFrame","前一帧归零并使用 Auto 切线",True,owner._update_preview))
    hair_options.addWidget(check("hairCleanup","导出后清理临时 Cube",True,owner._update_preview))
    hair_options.addWidget(role(check("hairResetCurves","全场景第 0 帧归零（危险）",False,owner._sync_enabled),"danger"))
    hair_options.addWidget(register("hairWarning",text("注意：归零会直接修改场景控制器动画。","warning")))
    hair_options.addWidget(text("先在角色默认姿势创建 Cube，再恢复原动画烘焙。FBX 包含前置帧。","muted"))
    hair_options.addWidget(button("设置共享角色控制器",lambda:tabs.setCurrentIndex(1)))
    hair_page.addStretch(1)

    csv = card(csv_page,"逐帧属性采样")
    csv_options = group(csv,owner.csv_controls)
    pick(csv_options,"csvNode",owner._csv_default_node(),"采样节点","拾取节点",owner._pick_csv_node,field_label="节点")
    csv_options.addWidget(range_label("采样步长",spin("csvStep",1,"采样步长",1)))
    csv_options.addWidget(text("1 表示逐帧采样；范围与原动画一致，不含预热和 FBX 前置帧。","muted"))
    csv_page.addStretch(1)

    ref = card(reference_page,"导出前替换引用")
    ref.addWidget(check("referenceOn","启用渲染版绑定替换",False,owner._sync_enabled))
    ref.addWidget(text("先选中动画角色的引用控制器，然后拾取引用。","muted"))
    pick(ref,"referenceNode","","源引用节点","拾取引用",owner._pick_reference,field_label="源引用").setReadOnly(True)
    source_field = field_row(ref,"源文件",line("referenceSource","","当前引用文件"))
    source_field.setReadOnly(True)
    namespace_field = field_row(ref,"命名空间",line("referenceNamespace","","源命名空间"))
    namespace_field.setReadOnly(True)
    ref.addWidget(register("referenceStatus",text("未保存源引用","preview")))
    ref.addWidget(text("渲染绑定文件 (.ma / .mb)","muted"))
    pick(ref,"referencePath","","粘贴绝对路径或浏览","浏览文件",owner._browse_reference)
    ref.addWidget(text("仅在独立后台场景副本执行；不保存原场景或绑定。名称/命名空间和动画引用编辑必须兼容，失败会停止导出。","muted"))
    reference_page.addStretch(1)
    queue = card(queue_page,"批量导出")
    stats=w.QHBoxLayout()
    stats.setSpacing(5)
    for label,key,kind in (("等待","queueStatWait","statNumber"),("进行中","queueStatActive","statActive"),
                           ("完成","queueStatDone","statGood"),("异常","queueStatIssue","statAlert")):
        stat_card(stats,label,key,kind)
    queue.addLayout(stats)
    queue.addWidget(register("queueStatus",text("队列为空","muted")))
    queue_progress = register("queueProgress",w.QProgressBar())
    queue_progress.setRange(0,1)
    queue_progress.setValue(0)
    queue_progress.setFormat("等待添加任务")
    queue_progress.setFixedHeight(17)
    queue.addWidget(queue_progress)
    actions=horizontal(queue,register("queueStart",button("开始 / 继续",owner._queue_start,"primary")),
               register("queuePause",button("暂停",owner._queue_pause)),
               register("queueCancelCurrent",button("取消当前",owner._cancel_export,"danger")))
    owner.controls["queuePause"].setToolTip("当前任务完成后暂停队列，不中断正在导出的任务")
    owner.controls["queuePause"].setAccessibleName("本项后暂停")
    actions.setSpacing(5)
    actions.setStretch(0,2)
    owner.controls["queueCancelCurrent"].setEnabled(False)

    files_card=card(queue_page,"场景列表")
    files_card.addWidget(register("queueDropHint",text("拖入 .ma / .mb 或文件夹（当前层） · 自动排队","muted")))
    qlist = register("queueList",QueueDropList(owner._queue_add_paths))
    qlist.setSelectionMode(w.QAbstractItemView.ExtendedSelection)
    qlist.setMinimumHeight(140)
    qlist.setSizePolicy(w.QSizePolicy.Expanding,w.QSizePolicy.Expanding)
    horizontal(files_card,register("queueAddCurrent",button("添加当前场景",owner._queue_add_current,"accentOutline")),
               register("queueAddFiles",button("添加文件",owner._queue_add_files,"accentOutline")))
    files_card.addWidget(qlist,1)
    feedback=register("queueAddFeedback",text("每项冻结入队配置 · 默认不覆盖已有文件","muted"))
    files_card.addWidget(feedback)
    divider(files_card)
    horizontal(files_card,register("queueUp",button("上移",owner._queue_up,"ghost")),
               register("queueDown",button("下移",owner._queue_down,"ghost")),
               register("queueRemove",button("移除选中",owner._queue_remove,"danger")))
    horizontal(files_card,register("queueLog",button("查看日志",owner._queue_log,"ghost")),
               register("queueReload",button("刷新",owner._queue_reload,"ghost")),
               register("queueClearCompleted",button("清理完成",owner._queue_clear_completed,"ghost")))
    files_card.addWidget(register("queueResume",button("续传选中任务",owner._queue_resume,"accentOutline")))
    strategy=card(queue_page,"运行策略")
    strategy.addWidget(check("queueContinue","失败后继续下一项",False,owner._update_preview))
    strategy.addWidget(role(check("queueOverwrite","覆盖已有输出（仅新任务）",False,owner._update_preview),"danger"))
    strategy.addWidget(text("默认遇到失败或部分完成暂停；当前任务完成后再暂停，不强杀 Maya。","muted"))
    queue_page.setStretch(1,1)
    files = card(result_page,"将写入的文件")
    preview = log_text("filePreview","")
    preview.setMinimumHeight(92)
    files.addWidget(preview)
    results = card(result_page,"最近导出结果")
    result = log_text("result","尚未执行导出。")
    result.setMinimumHeight(116)
    results.addWidget(result)
    directory = register("openDirectory",button("打开导出目录",owner._open_directory))
    background = register("backgroundLog",button("打开后台日志",owner._open_background_log))
    directory.setEnabled(False)
    background.setEnabled(False)
    horizontal(results,directory,background)
    result_page.addStretch(1)
    update_card=card(settings_page,"UI Kit 更新管理")
    update_panel=KitUpdatePanel(owner)
    update_card.addWidget(update_panel)
    settings_page.addStretch(1)
    tabs.currentChanged.connect(lambda _index:update_panel.refresh())

    footer = role(GlassSurface(radius=12),"footer")
    footer.setProperty("zgyLiquid",True)
    bottom = w.QVBoxLayout(footer)
    bottom.setContentsMargins(9,5,9,6)
    bottom.setSpacing(4)
    status = register("status",text("就绪","status"))
    bottom.addWidget(status)
    progress_label = register("progressLabel", text("等待导出","muted"))
    progress_label.setWordWrap(True)
    bottom.addWidget(progress_label)
    bar = register("progress", w.QProgressBar())
    bar.setRange(0,1000)
    bar.setValue(0)
    bar.setTextVisible(False)
    bar.setFixedHeight(8)
    role(bar,"activeProgress")
    bottom.addWidget(bar)
    progress_label.hide()
    bar.hide()
    cancel = register("cancelExport",button("取消后台导出",owner._cancel_export,"danger"))
    cancel.setEnabled(False)
    single_actions = w.QWidget()
    single_actions.setProperty("dqRole","block")
    single_row=w.QHBoxLayout(single_actions)
    single_row.setContentsMargins(0,0,0,0)
    single_row.setSpacing(6)
    single_row.addWidget(cancel)
    single_row.addWidget(register("resumeExport",button("续传上次后台",owner._resume_export,"ghost")))
    bottom.addWidget(single_actions)
    export = register("export",button("导出当前场景",owner.execute,"primary"))
    export.setToolTip("单次导出当前 Maya 场景；批量任务请点击队列中的开始 / 继续。")
    queue_hint=register("queueFooterHint",text("队列模式 · 使用上方队列控制","muted"))
    close_button=register("close",button("关闭",owner.close,"ghost"))
    row = horizontal(bottom,export,queue_hint,close_button)
    row.setStretch(0,1)
    row.setStretch(1,1)
    def sync_footer(index):
        in_queue=index==queue_tab_index
        single_actions.setVisible(not in_queue)
        export.setVisible(not in_queue)
        queue_hint.setVisible(in_queue)
    tabs.currentChanged.connect(sync_footer)
    sync_footer(tabs.currentIndex())
    root.addWidget(footer)
    change_theme()
    return tabs
