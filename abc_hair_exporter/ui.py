# -*- coding: utf-8 -*-
"""Maya 原生 UI，使用共享核心状态。"""
import os
import time
import json
from . import __version__, core
from .preferences import SCENE_KEYS, EXACT_KEYS
from .batch_ui import BatchMixin
from .batch_queue import Queue
from .eta import ExportETA
from .shelf import install_shelf
from .ui_style import style_native, window_size, PALETTE, rgb

class ABCExporterWindow(BatchMixin):
    """只负责 UI、配置与结果展示，不参与动画求值。"""

    WINDOW = "abcExportWin"
    ACCENT = rgb(PALETTE["gold"])
    HEADER = rgb(PALETTE["navy"])
    WARNING = rgb(PALETTE["cinnabar"])

    def __init__(self):
        self.controls = {}
        self.batch = Queue(core.preferences._project_root())
        self.settings = {}
        self.defaults = {}
        self.reloading_scene = False
        self.pre_controls = []
        self.pose_controls = []
        self.abc_controls = []
        self.hair_controls = []
        self.csv_controls = []
        self.window = None
        self.last_output_dir = None
        self.last_background_log = None
        self.running = False
        self.progress_started = None
        self.eta = None
        self.persistence_error = False
        self._exact_dirty = set()
        # 保留失效记录，避免静默丢失部分角色控制器后导出错误参考姿势。
        self.controllers = core._opt_load("controllers", [])
        self.abc_models = core._opt_load("abcModels", [])

    def _field(self, key, command, default, parent, flag, **kwargs):
        """创建控件并登记设置映射，使用完整 UI 路径避免短名冲突。"""
        fn = getattr(core.cmds, command)
        value = core._opt_load(key, default)
        if key == "timelineMode":
            value = 2 if value == 1 else 1
        kwargs[flag] = value
        self.defaults[key] = default
        on_change = kwargs.get("changeCommand")
        def changed(*args):
            if key != "outputDir":
                self._save_key(key)
            if on_change and not self.reloading_scene:
                on_change(*args)
        kwargs["changeCommand"] = changed
        control = fn(parent=parent, **kwargs)
        self.controls[key] = control
        self.settings[key] = (command, flag)
        return control

    def _get(self, key):
        command, flag = self.settings[key]
        value = getattr(core.cmds, command)(
            self.controls[key], query=True, **{flag: True}
        )
        return (1 if value == 2 else 0) if key == "timelineMode" else value

    def _set(self, key, value):
        command, flag = self.settings[key]
        if key == "timelineMode":
            value = 2 if value == 1 else 1
        getattr(core.cmds, command)(
            self.controls[key], edit=True, **{flag: value}
        )
        self._save_key(key)

    def _setting_value(self, key):
        value = self._get(key)
        return core._normalize_output_dir(value) if key == "outputDir" else value

    def _save_key(self, key):
        if self.reloading_scene:
            return
        if key in EXACT_KEYS:
            self._exact_dirty.add(key)
            self._commit_exact_settings()
            return
        try:
            self.persistence_error = core._opt_save(key, self._setting_value(key)) is False
        except Exception as exc:
            self.persistence_error = True
            core.cmds.warning("[UI] 保存设置失败 {}: {}".format(key, exc))

    def save(self, *args):
        if self.reloading_scene:
            return
        # Exact model state is written on explicit edits, never by unrelated
        # scene/window saves. Retry only this instance's failed explicit edits.
        self._commit_exact_settings()
        values = {"controllers": self.controllers}
        for key in self.settings:
            if key in EXACT_KEYS:
                continue
            try:
                values[key] = self._setting_value(key)
            except Exception as exc:
                core.cmds.warning("[UI] 读取设置失败 {}: {}".format(key, exc))
        if self.window:
            try:
                width, height = window_size(core.cmds.window(self.window, query=True, widthHeight=True))
                values.update(windowWidth=width, windowHeight=height)
            except (RuntimeError, TypeError, ValueError):
                pass
        self.persistence_error = core._opt_save_many(values) is False

    def _reload_scene_settings(self, *args):
        self.reloading_scene = True
        try:
            for key in SCENE_KEYS:
                if key in self.settings:
                    self._set(key, core._opt_load(key, self.defaults[key]))
            self.controllers = core._opt_load("controllers", [])
            if "abcModels" not in self._exact_dirty:
                self.abc_models = core._opt_load("abcModels", [])
            if "abcExact" in self.settings and "abcExact" not in self._exact_dirty:
                self._set("abcExact", core._opt_load("abcExact", False))
        finally:
            self.reloading_scene = False
        self._refresh_controllers()
        self._refresh_abc_models()
        self._sync_enabled()

    def _column(self, parent, padding=0, spacing=5):
        return core.cmds.columnLayout(
            parent=parent, adjustableColumn=True, rowSpacing=spacing,
            columnAttach=("both", padding)
        )

    def _section(self, parent, label):
        frame = core.cmds.frameLayout(
            parent=parent, label=label, collapsable=True, collapse=False,
            marginWidth=10, marginHeight=9
        )
        return self._column(frame, spacing=6)

    def _label(self, parent, label, **kwargs):
        return core.cmds.text(parent=parent, label=label, align="left", **kwargs)

    def _check(self, parent, key, label, default, callback=None):
        return self._field(
            key, "checkBox", default, parent, "value", label=label,
            changeCommand=callback or self._update_preview
        )

    def _field_row(self, parent, key, default, button_text, callback,
                   change_callback=None):
        row = core.cmds.formLayout(parent=parent, height=28)
        field = self._field(
            key, "textField", default, row, "text", height=26,
            changeCommand=change_callback or self._update_preview
        )
        button = core.cmds.button(
            parent=row, label=button_text, width=96, height=26,
            command=callback
        )
        core.cmds.formLayout(
            row, edit=True,
            attachForm=[(field, "left", 0), (field, "top", 0),
                        (button, "right", 0), (button, "top", 0)],
            attachControl=[(field, "right", 6, button)]
        )
        return field, button

    def _buttons(self, parent, definitions):
        row = core.cmds.formLayout(parent=parent, height=27)
        buttons = []
        n = len(definitions)
        for index, (label, callback) in enumerate(definitions):
            button = core.cmds.button(
                parent=row, label=label, height=26, command=callback
            )
            core.cmds.formLayout(
                row, edit=True,
                attachForm=[(button, "top", 0)],
                attachPosition=[
                    (button, "left", 0 if index == 0 else 3, index * 100 // n),
                    (button, "right", 0 if index == n - 1 else 3,
                     (index + 1) * 100 // n),
                ]
            )
            buttons.append(button)
        return buttons

    def _range_fields(self, parent):
        row = core.cmds.formLayout(parent=parent, height=28)
        start_label = self._label(row, "起始帧", width=50, height=26)
        start = self._field(
            "startFrame", "intField", 1, row, "value", height=26,
            changeCommand=self._update_preview
        )
        end_label = self._label(row, "结束帧", width=50, height=26)
        end = self._field(
            "endFrame", "intField", 120, row, "value", height=26,
            changeCommand=self._update_preview
        )
        core.cmds.formLayout(
            row, edit=True,
            attachForm=[(start_label, "left", 0), (end, "right", 0)] +
                       [(control, "top", 0) for control in
                        (start_label, start, end_label, end)],
            attachControl=[(start, "left", 4, start_label),
                           (end, "left", 4, end_label)],
            attachPosition=[(start, "right", 8, 50),
                            (end_label, "left", 0, 50)]
        )
        return start, end

    def _build(self):
        self.window = core.cmds.window(
            self.WINDOW, title="Zgy Export Workbench  |  V" + __version__,
            widthHeight=window_size((core._opt_load("windowWidth", 500),
                                     core._opt_load("windowHeight", 680))), sizeable=True,
            closeCommand=self._queue_window_closed
        )
        root = core.cmds.formLayout(parent=self.window)
        header = self._column(root, padding=12, spacing=4)
        title_bar = core.cmds.formLayout(parent=header, height=34)
        self.controls["hero"] = self._label(
            title_bar, "导出工作台", font="boldLabelFont",
            height=32, backgroundColor=self.HEADER)
        self.controls["shelf"] = core.cmds.button(
            parent=title_bar, label="添加到工具架",
            annotation="把导出器添加到当前 Maya 工具架。",
            width=126, height=30, command=lambda *args: install_shelf())
        core.cmds.formLayout(
            title_bar, edit=True,
            attachForm=[(self.controls["hero"], "left", 0), (self.controls["hero"], "top", 0),
                        (self.controls["shelf"], "right", 0), (self.controls["shelf"], "top", 0)],
            attachControl=[(self.controls["hero"], "right", 8, self.controls["shelf"])]
        )
        self.controls["subtitle"] = self._label(
            header, "Alembic 缓存  /  Hair FBX  /  逐帧属性 CSV", height=18)
        core.cmds.separator(parent=header, height=3, style="in")

        scroll = core.cmds.scrollLayout(parent=root, childResizable=True)
        body = self._column(scroll, padding=12, spacing=9)

        section = self._section(body, "01   导出对象 / ABC")
        self._check(section, "abcOn", "启用 ABC (Alembic) 导出", True,
                    self._sync_enabled)
        abc = self._column(section, spacing=6)
        self.abc_controls.append(abc)
        self._check(abc, "abcExact", "精确模型清单（只导出拾取的模型）", False,
                    self._sync_enabled)
        root_options = self._column(abc, spacing=4)
        self.controls["abcRootPanel"] = root_options
        self._label(root_options, "根节点模式 / 包含所有子级")
        self._field_row(root_options, "groupPath", "Geometry", "拾取根节点",
                        self._pick_group)
        exact_options = self._column(abc, spacing=4)
        self.controls["abcExactPanel"] = exact_options
        self.controls["abcModelCount"] = self._label(exact_options, "已拾取：0 个")
        self._buttons(exact_options, [("拾取", self._pick_abc_models),
                                      ("追加", self._add_abc_models),
                                      ("移除", self._remove_abc_models),
                                      ("清空", self._clear_abc_models)])
        self.controls["abcModelList"] = core.cmds.textScrollList(
            parent=exact_options, allowMultiSelection=True, height=95,
            doubleClickCommand=self._select_abc_models)
        self._buttons(exact_options, [("检查清单", self._refresh_abc_models),
                                      ("恢复历史清单", self._restore_abc_models)])
        self.controls["abcModelPersistence"] = self._label(exact_options, "项目清单 · 不随场景清空")
        self._label(exact_options, "多选模型本身；组不会自动展开。双击定位。",
                    font="smallPlainLabelFont")

        section = self._section(body, "02   导出目录 / 文件命名与打包")
        self._label(section, "导出目录（ABC / FBX / CSV / TXT / ZIP 共用）")
        self._field_row(section, "outputDir", "", "浏览目录",
                        self._browse_output_dir, self._on_output_dir_changed)
        self.controls["outputDirStatus"] = self._label(
            section, "请设置有效的导出目录。", font="smallPlainLabelFont", height=20
        )
        self._label(section, "输出文件名（留空则跟随当前场景，不含扩展名）")
        self._field_row(section, "customName", "", "取场景名", self._pick_scene_name)
        self._check(section, "addTimestamp", "ABC / CSV / TXT / ZIP 添加时间戳", True)
        self._check(section, "enableZip", "生成 ZIP 压缩包（保留源文件）", True)
        self._buttons(section, [("预估文件大小 / 磁盘", self._estimate_space)])
        self.controls["spacePreview"] = self._label(section, "点击上方按钮预估；开始导出会重新检查。", height=146, wordWrap=True, manage=False)
        self._check(section, "spaceRisk", "允许按较小估算尝试（仅后台，有实时保护）", False)
        self._control("checkBox",self.controls["spaceRisk"],edit=True,manage=bool(self._get("spaceRisk")))
        self._label(section, "目录自动记忆；导出时不再弹窗。Hair FBX 保持固定后缀。",
                    font="smallPlainLabelFont")

        section = self._section(body, "03   执行方式")
        self._check(section, "backgroundOn", "后台导出（支持取消 / 续传）", True)
        self._label(section, "提交当前场景副本，继续在主 Maya 工作。", font="smallPlainLabelFont")
        self._label(section, "后台临时层、Cube 与归零修改不会回写主场景。", font="smallPlainLabelFont")

        section = self._section(body, "引用替换 / 渲染绑定")
        self._check(section, "referenceOn", "导出前替换引用（仅后台副本）", False, self._sync_enabled)
        self._label(section, "源引用节点：先选角色控制器")
        field, _button = self._field_row(section, "referenceNode", "", "拾取引用", self._pick_reference)
        core.cmds.textField(field, edit=True, editable=False)
        for key, title in (("referenceSource", "当前引用文件"), ("referenceNamespace", "源命名空间")):
            self._label(section, title)
            self._field(key, "textField", "", section, "text", editable=False)
        self.controls["referenceStatus"] = self._label(section, "未保存源引用", height=22)
        self._label(section, "渲染绑定文件（.ma / .mb）")
        self._field_row(section, "referencePath", "", "浏览文件", self._browse_reference)
        self._label(section, "仅替换后台场景副本；原场景与绑定文件不保存。")

        section = self._section(body, "04   动画时间轴")
        self._field(
            "timelineMode", "radioButtonGrp", 0, section, "select",
            numberOfRadioButtons=2, labelArray2=("场景时间轴", "手动范围"),
            changeCommand=self._sync_enabled
        )
        self._range_fields(section)
        self._buttons(section, [("刷新范围预览", self._update_preview)])
        self.controls["abcPreview"] = self._label(section, "ABC：--", height=22)
        self.controls["hairPreview"] = self._label(section, "Hair 烘焙：--", height=22)
        self.controls["fbxPreview"] = self._label(section, "FBX 导出：--", height=22)
        self.controls["fbxNotes"] = self._label(section, "", height=20,
                                                font="smallPlainLabelFont", manage=False)
        self.controls["csvPreview"] = self._label(section, "CSV 采样：--", height=22)

        section = self._section(body, "05   解算预热 / Pre-Roll")
        self._check(section, "preRollOn", "启用临时动画层预热（仅 ABC）", False,
                    self._sync_enabled)
        pre = self._column(section, spacing=6)
        self.pre_controls.append(pre)
        self._label(pre, "预热帧数")
        self._field("preRollFrames", "intField", 20, pre, "value", minValue=0,
                    height=26, changeCommand=self._update_preview)
        self._check(pre, "resetDefault", "预热帧 K 到属性默认值", True)
        self._check(pre, "restoreTL", "导出后恢复原时间轴", False)
        self._check(pre, "keepLayer", "保留临时层（调试用）", False)
        pose = self._column(section, spacing=6)
        self.pose_controls.append(pose)
        self._label(pose, "角色控制器（ABC 预热 / Hair 默认姿势共用）", font="boldLabelFont")
        self.controls["controllerCount"] = self._label(pose, "已拾取：0 个", height=20)
        self._buttons(pose, [("拾取", self._pick_controllers),
                            ("追加", self._add_controllers),
                            ("移除", self._remove_controllers),
                            ("清空", self._clear_controllers)])
        self.controls["controllerList"] = core.cmds.textScrollList(
            parent=pose, height=105, allowMultiSelection=True,
            deleteKeyCommand=self._remove_controllers,
            doubleClickCommand=self._select_controllers
        )
        self._label(pose, "Hair 必须拾取完整角色控制器；双击定位，Delete 移除。",
                    font="smallPlainLabelFont")

        section = self._section(body, "06   Hair Ctrl / FBX")
        self._check(section, "hairOn", "启用 Hair Ctrl 烘焙与 FBX 导出（独立）", False,
                    self._sync_enabled)
        hair = self._column(section, spacing=6)
        self.hair_controls.append(hair)
        self._label(hair, "烘焙目标骨骼 / Transform")
        self._field_row(hair, "hairTarget", "FKHead_M", "拾取目标",
                        self._pick_hair_target)
        self._label(hair, "Hair Cube 名称")
        self._field("hairCtrlName", "textField", "hair_contrl", hair, "text",
                    height=26, changeCommand=self._update_preview)
        self._check(hair, "hairZeroPreFrame", "数据前一帧归零并使用 Auto 切线", True)
        self._check(hair, "hairCleanup", "导出后清理临时 Cube", True)
        self._check(hair, "hairResetCurves", "全场景曲线第 0 帧归零（破坏性）", False,
                    self._sync_enabled)
        self.controls["hairWarning"] = self._label(
            hair, "注意：归零将直接修改场景控制器动画。", height=24,
            backgroundColor=self.WARNING
        )
        self._label(hair, "先在角色默认姿势创建 Cube，再恢复原动画烘焙。",
                    font="smallPlainLabelFont")
        self._label(hair, "角色控制器请在上方共享列表拾取；FBX 包含前置帧。",
                    font="smallPlainLabelFont")

        section = self._section(body, "07   逐帧属性 / CSV")
        self._check(section, "csvOn", "导出逐帧属性 CSV（独立）", False, self._sync_enabled)
        csv_options = self._column(section, spacing=6)
        self.csv_controls.append(csv_options)
        self._label(csv_options, "采样节点（多角色时请拾取具体节点）")
        self._field_row(csv_options, "csvNode", core.extra_csv.DEFAULT_NODE,
                        "拾取节点", self._pick_csv_node)
        self._label(csv_options, "采样步长（1 = 每帧）")
        self._field("csvStep", "intField", 1, csv_options, "value", minValue=1,
                    height=26, changeCommand=self._update_preview)
        self._label(csv_options, "与原动画帧段一致，不含预热帧和 FBX 前置帧。",
                    font="smallPlainLabelFont")

        section = self._section(body, "批量导出 / 队列")
        self._label(section, "添加当前场景副本或多个磁盘 .ma/.mb；队列顺序后台运行。")
        self.controls["queueStatus"] = self._label(section, "队列为空")
        self.controls["queueList"] = core.cmds.textScrollList(parent=section, allowMultiSelection=True, height=130)
        self.controls["queueAddFeedback"] = self._label(section, "原生备用界面：使用添加文件多选 Maya 场景。")
        for key, label, callback in (("queueAddCurrent","添加当前场景",self._queue_add_current),
                                      ("queueAddFiles","添加文件",self._queue_add_files),
                                      ("queueRemove","移除选中",self._queue_remove),
                                      ("queueStart","开始 / 继续队列",self._queue_start),
                                      ("queuePause","本项后暂停",self._queue_pause),
                                      ("queueCancelCurrent","取消当前队列任务",self._cancel_export),
                                      ("queueResume","续传选中任务",self._queue_resume),
                                      ("queueLog","查看选中日志",self._queue_log),
                                      ("queueReload","刷新队列",self._queue_reload),
                                      ("queueUp","上移等待任务",self._queue_up),
                                      ("queueDown","下移等待任务",self._queue_down),
                                      ("queueClearCompleted","清理完成记录",self._queue_clear_completed)):
            self.controls[key] = core.cmds.button(parent=section, label=label, height=26, command=callback)
        self._check(section,"queueContinue","失败后继续下一项",False)
        self._check(section,"queueOverwrite","允许覆盖已有输出（仅后续入队）",False)

        section = self._section(body, "08   输出预览 / 结果")
        self.controls["filePreview"] = core.cmds.scrollField(
            parent=section, editable=False, wordWrap=False, height=82, text=""
        )
        self.controls["result"] = core.cmds.scrollField(
            parent=section, editable=False, wordWrap=False, height=92,
            text="尚未执行导出。"
        )
        self.controls["openDirectory"] = core.cmds.button(
            parent=section, label="打开上次导出目录", height=27, enable=False,
            command=self._open_directory
        )

        footer = self._column(root, padding=12, spacing=5)
        core.cmds.separator(parent=footer, height=6, style="in")
        self.controls["status"] = self._label(footer, "就绪", height=22)
        self.controls["progressLabel"] = self._label(footer, "等待导出", height=38)
        self.controls["progress"] = core.cmds.progressBar(parent=footer, maxValue=1000, progress=0, height=12)
        self.controls["export"] = core.cmds.button(
            parent=footer, label="导出当前场景", height=34,
            backgroundColor=self.ACCENT, command=self.execute
        )
        cancel, resume_button = self._buttons(footer, [("取消后台导出", self._cancel_export), ("续传上次后台", self._resume_export)])
        self.controls["cancelExport"] = cancel
        self.controls["resumeExport"] = resume_button
        core.cmds.button(cancel, edit=True, enable=False)
        log_button, close_button = self._buttons(
            footer, [("打开后台日志目录", self._open_background_log), ("关闭", self.close)])
        self.controls["backgroundLog"] = log_button
        self.controls["close"] = close_button
        core.cmds.button(log_button, edit=True, enable=False)
        core.cmds.formLayout(
            root, edit=True,
            attachForm=[(header, "top", 5), (footer, "bottom", 5)] +
                       [(control, side, 0) for control in (header, scroll, footer)
                        for side in ("left", "right")],
            attachControl=[(scroll, "top", 5, header),
                           (scroll, "bottom", 5, footer)]
        )
        self.controls["body"] = body
        self._refresh_controllers()
        self._refresh_abc_models()
        self._sync_enabled()
        self._queue_refresh()
        core.cmds.showWindow(self.window)
        style_native(self.window, self.controls)
        self._attach_scene_events()
        return self.window

    def _new_scene_settings(self,*args):
        self._reload_scene_settings()
        # Blank new scene is a different scene even if Maya uses the same unnamed key.
        # Avoid silently reusing fixed filename or destructive switches there.
        if not (core.cmds.file(query=True,sceneName=True) or ""):
            for key,value in (("hairResetCurves",False),("customName","")):
                self.reloading_scene=True
                try:
                    self._set(key,value)
                finally:
                    self.reloading_scene=False
            self._sync_enabled()

    def _attach_scene_events(self):
        # 仅使用当前 Maya 版本实际支持的事件，随窗口销毁自动解除。
        try:
            events = core.cmds.scriptJob(listEvents=True) or []
            callbacks = (("playbackRangeChanged", self._update_preview),
                         ("SceneOpened", self._reload_scene_settings),
                         ("NewSceneOpened", self._new_scene_settings),
                         ("SceneSaved", self.save))
            for event, callback in callbacks:
                if event in events:
                    core.cmds.scriptJob(event=(event, callback), parent=self.window)
        except Exception as exc:
            core.cmds.warning("[UI] 自动预览刷新不可用: {}".format(exc))

    def _on_output_dir_changed(self, *args):
        """手动输入确认或浏览成功时立即保存目录。"""
        path = core._normalize_output_dir(self._get("outputDir"))
        self._set("outputDir", path)
        self._update_preview()

    def _browse_output_dir(self, *args):
        """只有主动点击浏览按钮时，才打开目录选择面板。"""
        current = core._normalize_output_dir(self._get("outputDir"))
        kwargs = dict(caption="选择 ABC 导出目录", fileMode=3,
                      okCaption="选择", dialogStyle=2)
        if current and os.path.isabs(current) and os.path.isdir(current):
            kwargs["startingDirectory"] = current
        picked = core.cmds.fileDialog2(**kwargs)
        if not picked:
            return
        self._set("outputDir", core._normalize_output_dir(picked[0]))
        self._update_preview()

    def _pick(self, key):
        selected = core.cmds.ls(selection=True, long=True) or []
        if not selected:
            core.cmds.warning("请先在场景中选择节点。")
            return
        self._set(key, selected[0])
        self._update_preview()

    def _pick_reference(self, *args):
        try:
            ref = core.reference_swap.pick(core.cmds)
            values={"referenceNode":ref["node"],"referenceSource":ref["source"],
                    "referenceNamespace":ref["namespace"],"referenceOn":self._get("referenceOn")}
            old=self.reloading_scene
            self.reloading_scene=True
            try:
                for key,value in values.items():
                    self._set(key,value)
            finally:
                self.reloading_scene=old
            # Commit the identity + toggle together, never mix fields from two roles.
            self.persistence_error = core._opt_save_many(values) is False
            self._update_preview()
        except Exception as exc:
            core.cmds.warning("[REF] " + str(exc))

    def _browse_reference(self, *args):
        picked = core.cmds.fileDialog2(fileMode=1, dialogStyle=2, caption="选择渲染版绑定",
                                     fileFilter="Maya scenes (*.ma *.mb)") or []
        if picked:
            self._set("referencePath", picked[0])
            self._update_preview()

    def _reference_template(self):
        return dict(node=self._get("referenceNode"),source=self._get("referenceSource"),
                    namespace=self._get("referenceNamespace"),path=self._get("referencePath"))

    def _reference_request(self):
        return self._reference_template() if self._get("referenceOn") else None

    def _reference_status(self):
        request=self._reference_template()
        if not request["node"] or not request["source"]:
            return "未保存源引用 · 请拾取角色",False
        enabled="已启用" if self._get("referenceOn") else "未启用"
        try:
            core.reference_swap.match(core.cmds,request)
        except Exception:
            return "已记忆 · {} · 当前场景未匹配（批量文件将在后台核对）".format(enabled),False
        return "已记忆 · {} · 当前场景引用匹配".format(enabled),True

    def _pick_group(self, *args):
        selected = core.cmds.ls(selection=True, long=True) or []
        if len(selected) > 1:
            core.cmds.warning("根节点模式只接受一个根节点；多选模型请启用精确模型清单。")
            return
        self._pick("groupPath")

    def _exact_abc(self):
        return "abcExact" in self.settings and bool(self._get("abcExact"))

    def _refresh_abc_models(self, *args):
        if "abcModelList" not in self.controls:
            return
        control = self.controls["abcModelList"]
        self._control("textScrollList", control, edit=True, removeAll=True)
        missing = 0
        count = set()
        for node in self.abc_models:
            try:
                plan = core.abc_selection.resolve(core.cmds, [node])
                count.update(plan["shapes"])
                label = node
            except Exception:
                missing += 1
                label = "[未匹配] " + node
            self._control("textScrollList", control, edit=True, append=label)
        self._control("text", self.controls["abcModelCount"], edit=True,
                      label="已拾取：{} 个 · 匹配：{} 形状 · 未匹配：{} 个".format(
                          len(self.abc_models), len(count), missing))
        self._update_abc_persistence_label()
        self._update_preview()

    def _update_abc_persistence_label(self):
        if "abcModelPersistence" in self.controls:
            label = ("清单尚未保存 · 检查 config 写权限" if self._exact_dirty else
                     "项目清单 · 切换场景不清空")
            self._control("text", self.controls["abcModelPersistence"], edit=True, label=label)

    def _commit_exact_settings(self):
        if not self._exact_dirty:
            return
        try:
            values = {}
            if "abcModels" in self._exact_dirty:
                values["abcModels"] = list(self.abc_models)
            if "abcExact" in self._exact_dirty:
                values["abcExact"] = bool(self._get("abcExact"))
            if core._opt_save_many(values) is not False:
                self._exact_dirty.clear()
        except Exception as exc:
            core.cmds.warning("[ABC] 清单保存失败：{}".format(exc))
        self._update_abc_persistence_label()

    def _save_abc_models(self, nodes):
        self.abc_models = list(nodes)
        self._exact_dirty.add("abcModels")
        self._commit_exact_settings()
        self._refresh_abc_models()

    def _restore_abc_models(self, *args):
        nodes = core.preferences.historical_abc_models(core.cmds, self.abc_models)
        if not nodes:
            core.cmds.warning("[ABC] 没有其他可恢复的历史清单。")
            return
        try:
            nodes = core.abc_selection.normalized_paths(nodes)
        except ValueError as exc:
            core.cmds.warning("[ABC] 历史清单无效：" + str(exc))
            return
        choice = core.cmds.confirmDialog(title="恢复历史模型清单",
            message="找到旧版场景记录中的 {} 个模型。是否替换当前清单？\n"
                    "恢复不会启动导出，模型仍需在实际渲染绑定里核对。".format(len(nodes)),
            button=["恢复", "取消"], defaultButton="取消",
            cancelButton="取消", dismissString="取消")
        if choice == "恢复":
            self._save_abc_models(nodes)

    def _capture_abc_models(self, append=False):
        # Keep the old list intact on any invalid pick. No silently dropped items.
        selected = core.cmds.ls(selection=True, long=True) or []
        try:
            picked = core.abc_selection.resolve(core.cmds, selected)["nodes"]
        except Exception as exc:
            core.cmds.warning("[ABC] " + str(exc))
            return
        nodes = list(dict.fromkeys((self.abc_models if append else []) + picked))
        self._save_abc_models(nodes)

    def _pick_abc_models(self, *args):
        self._capture_abc_models(False)

    def _add_abc_models(self, *args):
        self._capture_abc_models(True)

    def _abc_model_indices(self):
        return self._control("textScrollList", self.controls["abcModelList"],
                             query=True, selectIndexedItem=True) or []

    def _remove_abc_models(self, *args):
        indices = set(self._abc_model_indices())
        self._save_abc_models([node for index, node in enumerate(self.abc_models, 1)
                               if index not in indices])

    def _clear_abc_models(self, *args):
        self._save_abc_models([])

    def _select_abc_models(self, *args):
        nodes = [self.abc_models[i - 1] for i in self._abc_model_indices()
                 if 1 <= i <= len(self.abc_models)]
        if nodes:
            try:
                core.abc_selection.resolve(core.cmds, nodes)
                core.cmds.select(nodes, replace=True, noExpand=True)
            except Exception as exc:
                core.cmds.warning("[ABC] " + str(exc))

    def _pick_hair_target(self, *args):
        self._pick("hairTarget")

    def _pick_csv_node(self, *args):
        selected = core.cmds.ls(selection=True, long=True) or []
        if len(selected) != 1:
            core.cmds.warning("请在场景中只选择一个 CSV 采样节点。")
            return
        self._set("csvNode", selected[0])
        self._update_preview()

    def _pick_scene_name(self, *args):
        name = core.get_scene_basename()
        if not name:
            core.cmds.warning("场景尚未保存，无法获取场景名。")
            return
        self._set("customName", name)
        self._update_preview()

    def _control(self, command, *args, **kwargs):
        """Small display adapter: native controller delegates to Maya cmds."""
        return getattr(core.cmds, command)(*args, **kwargs)

    def _refresh_controllers(self):

        core._SELECTED_CONTROLLERS = list(self.controllers)
        control = self.controls["controllerList"]
        self._control('textScrollList', control, edit=True, removeAll=True)
        missing = 0
        for node in self.controllers:
            valid = core.cmds.objExists(node)
            missing += int(not valid)
            label = node if valid else "[失效] " + node
            self._control('textScrollList', control, edit=True, append=label)
        self._control('text', self.controls["controllerCount"], edit=True,
                  label="已拾取：{} 个  |  失效：{} 个".format(len(self.controllers), missing))
        self._update_preview()

    def _pick_controllers(self, *args):
        selected = core.cmds.ls(selection=True, long=True) or []
        if not selected:
            core.cmds.warning("请先在场景中选择控制器。")
            return
        self.controllers = list(dict.fromkeys(selected))
        self.persistence_error = core._opt_save("controllers", self.controllers) is False
        self._refresh_controllers()

    def _add_controllers(self, *args):
        selected = core.cmds.ls(selection=True, long=True) or []
        if not selected:
            core.cmds.warning("请先在场景中选择控制器。")
            return
        self.controllers = list(dict.fromkeys(self.controllers + selected))
        self.persistence_error = core._opt_save("controllers", self.controllers) is False
        self._refresh_controllers()

    def _selected_indices(self):
        return self._control('textScrollList',
            self.controls["controllerList"], query=True, selectIndexedItem=True
        ) or []

    def _remove_controllers(self, *args):
        indices = set(self._selected_indices())
        self.controllers = [node for index, node in enumerate(self.controllers, 1)
                            if index not in indices]
        self.persistence_error = core._opt_save("controllers", self.controllers) is False
        self._refresh_controllers()

    def _clear_controllers(self, *args):
        self.controllers = []
        self.persistence_error = core._opt_save("controllers", self.controllers) is False
        self._refresh_controllers()

    def _select_controllers(self, *args):
        nodes = [self.controllers[index - 1] for index in self._selected_indices()
                 if 1 <= index <= len(self.controllers)]
        nodes = [node for node in nodes if core.cmds.objExists(node)]
        if nodes:
            core.cmds.select(nodes, replace=True)

    def _sync_enabled(self, *args):
        if not self.window or "export" not in self.controls:
            return
        replace_reference = self._get("referenceOn")
        if replace_reference and not self._get("backgroundOn"):
            self._set("backgroundOn", True)
        self._control("checkBox", self.controls["backgroundOn"], edit=True, enable=not replace_reference)
        manual = self._get("timelineMode") == 1
        for key in ("startFrame", "endFrame"):
            self._control('intField', self.controls[key], edit=True, enable=manual)
        abc = self._get("abcOn")
        for control in self.abc_controls:
            self._control('columnLayout', control, edit=True, enable=abc)
        if "abcRootPanel" in self.controls:
            self._control("columnLayout", self.controls["abcRootPanel"], edit=True,
                          enable=abc and not self._exact_abc(), manage=not self._exact_abc())
            self._control("columnLayout", self.controls["abcExactPanel"], edit=True,
                          enable=abc and self._exact_abc(), manage=self._exact_abc())
        self._control('checkBox', self.controls["preRollOn"], edit=True, enable=abc)
        for control in self.pre_controls:
            self._control('columnLayout', control, edit=True, enable=abc and self._get("preRollOn"))
        for control in self.pose_controls:
            self._control('columnLayout', control, edit=True, enable=self._get("hairOn") or (abc and self._get("preRollOn")))
        for control in self.hair_controls:
            self._control('columnLayout', control, edit=True, enable=self._get("hairOn"))
        for control in self.csv_controls:
            self._control('columnLayout', control, edit=True, enable=self._get("csvOn"))
        self._control('text', self.controls["hairWarning"], edit=True,
                  manage=self._get("hairOn") and self._get("hairResetCurves"))
        self._update_preview()

    def _ranges(self):
        if self._get("timelineMode") == 0:
            start = int(core.cmds.playbackOptions(query=True, minTime=True))
            end = int(core.cmds.playbackOptions(query=True, maxTime=True))
        else:
            start, end = self._get("startFrame"), self._get("endFrame")
        pre_start = start - self._get("preRollFrames") if self._get("abcOn") and self._get("preRollOn") else start
        return start, end, pre_start

    def _display_timeline(self, start, end):
        # Optional view-only readout. Maya native fallbacks have no extra label.
        pass

    def _set_range_preview(self, key, title, value):
        self._control("text", self.controls[key], edit=True,
                      label="{}：{}".format(title, value))

    def _estimate_space(self,*args):
        if self.running or "spacePreview" not in self.controls:
            return
        try:
            config=self._capture_export_config()
            if not any(config.get(key) for key in ("enable_abc","enable_hair_ctrl","enable_csv")):
                raise ValueError("请至少启用一种文件格式")
            path=config.get("output_dir")
            plan=core.estimate_export_space(config, self._get("backgroundOn"))
            label=core.disk_space.describe(plan,path)
            if self._get("referenceOn"):
                label+="\n当前绑定参考值；替换渲染绑定后会重新检查。"
            if config.get("space_allow_risk") and self._get("backgroundOn"):
                label+="\n已允许按较小估算尝试；实际空间保护仍开启。"
            if not self._get("backgroundOn"):
                label+="\n前台原生导出不能安全强停；大文件建议后台。"
        except Exception as exc:
            label="暂时无法预估："+str(exc)
        self._space_expanded=True
        self._control("text",self.controls["spacePreview"],edit=True,label=label,manage=True)
        if "spaceRisk" in self.controls:
            self._control("checkBox",self.controls["spaceRisk"],edit=True,manage=True)

    def _update_preview(self, *args):
        if self.running or "filePreview" not in self.controls:
            return
        if not core.cmds.window(self.WINDOW, exists=True):
            return
        if "spacePreview" in self.controls:
            expanded=getattr(self,"_space_expanded",False)
            self._control("text",self.controls["spacePreview"],edit=True,
                          label="尚未估算 · 导出前自动检查",manage=expanded)
            if "spaceRisk" in self.controls:
                self._control("checkBox",self.controls["spaceRisk"],edit=True,manage=expanded or bool(self._get("spaceRisk")))
        start, end, pre_start = self._ranges()
        self._display_timeline(start, end)
        valid_range = end >= start
        abc = self._get("abcOn")
        hair = self._get("hairOn")
        csv_on = self._get("csvOn")
        if not abc:
            abc_text = "未启用"
        elif not valid_range:
            abc_text = "无效范围：结束帧不能小于起始帧"
        else:
            abc_text = "{} ~ {} · {} 帧".format(pre_start, end, end - pre_start + 1)
            if self._get("preRollOn"):
                abc_text += "（预热计划）"
            if self._exact_abc():
                abc_text += " · 精确 {} 项".format(len(self.abc_models))
        hair_text = fbx_text = "未启用"
        fbx_note = ""
        if hair and not valid_range:
            hair_text = fbx_text = "无效帧范围"
        elif hair:
            # 与核心的 FBX 范围一致：预热可能比原始首帧的前一帧更早。
            fbx_start = min(pre_start, start - 1)
            hair_text = "{} ~ {} · {} 帧".format(start, end, end - start + 1)
            fbx_text = "{} ~ {} · {} 帧".format(fbx_start, end, end - fbx_start + 1)
            fbx_note = "含计划预热前置帧" if fbx_start < start - 1 else "含动画开始前一帧"
            if self._get("hairZeroPreFrame"):
                fbx_note += "；第 {} 帧归零".format(start - 1)
        self._set_range_preview("abcPreview", "ABC 导出", abc_text)
        self._set_range_preview("hairPreview", "Hair 烘焙", hair_text)
        self._set_range_preview("fbxPreview", "FBX 导出", fbx_text)
        self._control("text", self.controls["fbxNotes"], edit=True, label=fbx_note, manage=bool(fbx_note))
        csv_step = max(1, self._get("csvStep"))
        csv_text = "未启用"
        if csv_on:
            csv_text = ("{} ~ {} · 步长 {} / {} 行".format(start, end, csv_step,
                (end - start) // csv_step + 1) if valid_range else "无效帧范围")
        self._set_range_preview("csvPreview", "CSV 采样", csv_text)
        if abc and self._exact_abc():
            name_source = self.abc_models[0] if len(self.abc_models) == 1 else "SelectedModels"
        elif abc:
            name_source = self._get("groupPath").strip() or "ExportedObject"
        elif hair:
            name_source = self._get("hairTarget").strip() or "Hair"
        else:
            name_source = self._get("csvNode").strip() or core.extra_csv.DEFAULT_NODE
        group = name_source.split("|")[-1] or "ExportedObject"
        # 与核心命名规则共用函数；时间戳为预览时间，实际导出时重新生成。
        base, final = core._export_names(self._get("customName"), group, start if csv_on else pre_start,
                                        end, self._get("addTimestamp"))
        names = ([final + ".abc"] if self._get("abcOn") else []) + [final + "_info.txt"]
        if self._get("hairOn"):
            names.append(core.sanitize_filename(base) + "_hair_contrl.fbx")
        if csv_on:
            names.append(final + ".csv")
        if self._get("enableZip"):
            names.append(final + ".zip")
        if not (abc or hair or csv_on):
            names = []
        output_dir = core._normalize_output_dir(self._get("outputDir"))
        path_error = core._output_dir_error(output_dir)
        self._control('text', self.controls["outputDirStatus"], edit=True,
                  label="目录未设置或无效" if path_error else "目录有效 · 自动记忆")
        preview_paths = [os.path.join(output_dir, name) for name in names] if output_dir else names
        self._control('scrollField', self.controls["filePreview"], edit=True, text="\n".join(preview_paths))
        # 预览不触发求值，不改变场景或帧范围。
        if not (abc or hair or csv_on):
            message = "请至少启用 ABC、FBX 或 CSV。"
        elif path_error:
            message = "请设置有效的导出目录。"
        elif not valid_range:
            message = "请修正帧范围。"
        elif abc and self._exact_abc() and not self.abc_models:
            message = "精确模式：请拾取模型清单。"
        elif not self._get("referenceOn") and self._get("hairOn") and (not self.controllers or not all(core.cmds.objExists(n) for n in self.controllers)):
            message = "Hair 默认姿势需要完整有效的角色控制器列表。"
        elif not self._get("referenceOn") and self._get("abcOn") and self._get("preRollOn") and not any(core.cmds.objExists(n) for n in self.controllers):
            message = "预热已启用，请拾取有效控制器。"
        else:
            stages = (["CSV"] if csv_on else []) + (["ABC"] if abc else []) + (["Hair FBX"] if self._get("hairOn") else []) + ["TXT"] + (["ZIP"] if self._get("enableZip") else [])
            message = "就绪  |  " + " → ".join(stages)
        ref_status, matched = self._reference_status()
        if "referenceStatus" in self.controls:
            self._control("text",self.controls["referenceStatus"],edit=True,label=ref_status)
        if self._get("referenceOn"):
            request = self._reference_request()
            if not all(request.get(k) for k in ("node", "source", "path")):
                message = "引用替换已开启：请拾取源引用并选择渲染绑定文件。"
            elif not matched:
                message = "源引用已保存 · 当前场景未匹配；可添加磁盘场景到队列。"
            else:
                message = "后台替换引用 · " + request["node"] + "  |  替换后验证导出节点"
        if self.persistence_error or self._exact_dirty:
            message = "设置未能写入项目 config，请检查目录权限。 " + message
        self._set_status(message)

    def _set_status(self, message):
        if core.cmds.window(self.WINDOW, exists=True):
            self._control('text', self.controls["status"], edit=True, label=message)

    def _progress_paint(self, fraction, label):
        if "progress" not in self.controls:
            return
        self._control("text", self.controls["progressLabel"], edit=True, label=label)
        self._control("progressBar", self.controls["progress"], edit=True,
                      progress=0 if fraction is None else round(fraction * 1000))

    def _progress_update(self, event):
        if not self.running or not core.cmds.window(self.WINDOW, exists=True):
            return
        elapsed = max(0, int(time.monotonic() - self.progress_started)) if self.progress_started else 0
        stage = event.get("stage", "处理中")
        detail = event.get("detail", "")
        space = event.get("space", "")
        done, total = event.get("done"), event.get("total")
        fraction = None
        count = ""
        if isinstance(done, int) and isinstance(total, int) and total > 0:
            fraction = max(0, min(1, done / total))
            if stage in ("校验文件","复制文件"):
                count = " · {:.1f}/{:.1f} MiB · {:.1f}%".format(done/1048576,total/1048576,100*fraction)
            else:
                unit = " 帧" if stage in ("CSV", "ABC") else " 项"
                count = " · {}/{}{} · {:.1f}%".format(done, total, unit, 100 * fraction)
        else:
            count = " · 处理中"
        hint = self.eta.update(dict(event,detail=event.get("eta_detail",detail))) if self.eta else ""
        self._progress_paint(fraction, "{}{}  {}  已用 {:02d}:{:02d}{}".format(
            stage, count, detail, elapsed // 60, elapsed % 60, (("  ·  " + hint) if hint else "") + (("\n" + space) if space else "")))

    def _progress_finish(self, result, partial=False):
        if self.eta:
            self.eta.finish(success=bool(result and not partial))
            self.eta = None
        if not core.cmds.window(self.WINDOW, exists=True):
            return
        self._progress_paint(1 if result and not partial else 0,
                             "全部完成" if result and not partial else ("部分完成 · 查看日志" if result else "未完成 · 查看日志"))

    def _start_eta(self, config, scene=None, continuing=False):
        if scene is None:
            try:
                scene = core.cmds.file(query=True,sceneName=True) or "未保存场景"
            except Exception:
                scene = "未识别场景"
        comparable = dict(config)
        if config.get("use_auto_timeline") and not continuing:
            try:
                comparable["active_range"] = list(self._ranges()[:2])
            except Exception:
                pass
        profile = json.dumps({"scene": scene, "config":comparable, "continuing":continuing}, sort_keys=True, ensure_ascii=False)
        try:
            self.eta = ExportETA(os.path.join(core.preferences._project_root(),"config","abc_export_eta.json"), profile)
        except Exception:
            self.eta = ExportETA()  # 预估器始终是辅助功能，不影响导出。


    def _refresh_resume_controls(self):
        if not core.cmds.window(self.WINDOW, exists=True):
            return
        job = core._BACKGROUND_JOB
        if "cancelExport" in self.controls:
            self._control("button", self.controls["cancelExport"], edit=True,
                          enable=bool(job and getattr(job,"process",None) is not None and not getattr(job,"cancel_requested",False)))
        if "queueCancelCurrent" in self.controls:
            self._control("button", self.controls["queueCancelCurrent"], edit=True,
                          enable=bool(self.batch.active and job and getattr(job,"process",None) is not None
                                      and not getattr(job,"cancel_requested",False)))
        if "resumeExport" in self.controls:
            self._control("button", self.controls["resumeExport"], edit=True,
                          enable=not self.running and bool(core.resume.candidates(core.preferences._project_root())))

    def _cancel_export(self, *args):
        job = core._BACKGROUND_JOB
        if job is None or not job.cancel():
            return
        if self.batch.running:
            self.batch.request_pause()
        self._set_status("正在取消后台进程，保留已完成的文件断点…")
        self._refresh_resume_controls()

    def _resume_export(self, *args):
        if self.running or core._EXPORT_RUNNING or core._PIPELINE_RUNNING or core._BACKGROUND_JOB is not None:
            return
        candidates = core.resume.candidates(core.preferences._project_root())
        if not candidates:
            self._set_status("没有可续传的后台任务")
            return
        _, directory, saved = candidates[0]
        config = saved["config"]
        source = saved.get("source_scene") or "未保存场景快照"
        answer = core.cmds.confirmDialog(title="续传后台导出", message="从原场景快照和已保存的设置继续？\n" + str(source) + "\n输出：" + config["output_dir"],
                                        button=["继续","取消"],defaultButton="继续",cancelButton="取消",dismissString="取消")
        if answer != "继续":
            return
        job = core._BackgroundJob(config,self._background_done)
        job.directory = directory
        job.prepared_job = saved
        job.resuming = True
        job.on_progress = self._progress_update
        self.running = core._EXPORT_RUNNING = True
        self.progress_started = time.monotonic()
        self._start_eta(config,source,continuing=True)
        try:
            self._control("columnLayout", self.controls["body"],edit=True,enable=False)
            for key in ("export","close"):
                self._control("button",self.controls[key],edit=True,enable=False)
            self._progress_update({"stage":"续传准备","detail":"校验快照与断点"})
            core._BACKGROUND_JOB = job
            job.start()
            self.last_background_log = job.log_path
            self._control("button",self.controls["backgroundLog"],edit=True,enable=True)
            self._set_status("正在续传原后台任务")
            self._refresh_resume_controls()
        except Exception as exc:
            if self._retain_live_background():
                return
            self._show_result("续传未启动",str(exc))
            self._progress_finish(None)
            self._unlock_export()

    def _open_directory(self, *args):
        if not self.last_output_dir or not os.path.isdir(self.last_output_dir):
            core.cmds.warning("输出目录不存在。")
            return
        try:
            # Maya 原生命令，Windows / macOS / Linux 使用系统文件管理器。
            core.cmds.launch(directory=self.last_output_dir)
        except Exception as exc:
            core.cmds.warning("无法打开目录: {}".format(exc))

    def close(self, *args):
        if self.running or core._PIPELINE_RUNNING:
            core.cmds.warning("正在导出，暂时不能关闭窗口。")
            return
        if not self._queue_confirm_close():
            return
        self.save()
        if core.cmds.window(self.WINDOW, exists=True):
            core.cmds.deleteUI(self.WINDOW, window=True)

    def _capture_export_config(self, replacement=None):
        auto = self._get("timelineMode") == 0
        abc, hair, csv_on = self._get("abcOn"), self._get("hairOn"), self._get("csvOn")
        config = dict(
            group_name=self._get("groupPath").strip(), use_auto_timeline=auto,
            abc_exact=self._exact_abc(), abc_models=list(self.abc_models),
            output_dir=core._normalize_output_dir(self._get("outputDir")),
            manual_start=None if auto else self._get("startFrame"),
            manual_end=None if auto else self._get("endFrame"),
            custom_name=self._get("customName").strip(),
            add_timestamp=self._get("addTimestamp"), enable_zip=self._get("enableZip"),
            enable_pre_roll=abc and self._get("preRollOn"),
            pre_roll_frames=self._get("preRollFrames"),reset_to_default=self._get("resetDefault"),
            restore_timeline_after=self._get("restoreTL"),keep_pre_roll_layer=self._get("keepLayer"),
            controllers=list(self.controllers), enable_hair_ctrl=hair,
            hair_target=self._get("hairTarget").strip(),
            hair_ctrl_name=self._get("hairCtrlName").strip() or "hair_contrl",
            hair_reset_curves=self._get("hairResetCurves"),hair_cleanup=self._get("hairCleanup"),
            hair_zero_preframe=self._get("hairZeroPreFrame"),enable_abc=abc,
            enable_csv=csv_on,csv_node=self._get("csvNode").strip(),csv_step=self._get("csvStep"),
            space_allow_risk=bool(self._get("spaceRisk")) if "spaceRisk" in self.controls else False)
        if replacement is not None:
            config["reference_replace"] = dict(replacement)
        return config

    def execute(self, *args):

        if self.running or core._EXPORT_RUNNING or core._PIPELINE_RUNNING or core._BACKGROUND_JOB is not None:
            core.cmds.warning("导出正在进行，请勿重复点击。")
            return
        self._update_preview()
        group = self._get("groupPath").strip()
        abc = self._get("abcOn")
        hair = self._get("hairOn")
        csv_on = self._get("csvOn")
        if not (abc or hair or csv_on):
            self._set_status("请至少启用 ABC、FBX 或 CSV。")
            core.cmds.warning("请至少启用 ABC、FBX 或 CSV。")
            return
        if abc and self._exact_abc():
            try:
                if self._get("referenceOn"):
                    core.abc_selection.normalized_paths(self.abc_models)
                else:
                    core.abc_selection.resolve(core.cmds, self.abc_models)
            except Exception as exc:
                self._set_status(str(exc))
                core.cmds.warning("[ABC] " + str(exc))
                return
        elif abc and not group:
            self._set_status("请填写要导出的物体名。")
            core.cmds.warning("请填写要导出的物体名。")
            return
        # 读取输入框当前值，避免未触发 changeCommand 的输入被遗漏。
        output_dir = core._normalize_output_dir(self._get("outputDir"))
        self._set("outputDir", output_dir)
        error = core._output_dir_error(output_dir)
        if error:
            self._set_status("请设置有效的导出目录。")
            core.cmds.warning(error)
            return
        try:
            replacement = self._reference_request()
            if replacement is not None:
                replacement = core.reference_swap.prepare(core.cmds, replacement)
        except Exception as exc:
            self._show_result("引用替换参数无效", str(exc))
            core.cmds.warning("[REF] " + str(exc))
            return
        self.running = core._EXPORT_RUNNING = True
        self.progress_started = time.monotonic()
        self._progress_update({"stage": "准备", "detail": "检查任务参数"})
        try:
            self._control('columnLayout', self.controls["body"], edit=True, enable=False)
            for key in ("export", "close"):
                self._control('button', self.controls[key], edit=True, enable=False)
            self._control('button', self.controls["export"], edit=True, label="导出中...")
            self._set_status("正在执行导出，请查看 Script Editor 日志。")
            self.save()
            config = self._capture_export_config(replacement)
            self._start_eta(config)
            if replacement is not None or self._get("backgroundOn"):
                self._set_status("正在创建场景副本，请稍候...")
                job = core._BackgroundJob(config, self._background_done)
                job.on_progress = self._progress_update
                self._progress_update({"stage": "后台准备", "detail": "创建场景副本并启动 Maya"})
                core._BACKGROUND_JOB = job
                job.start()
                self.last_background_log = job.log_path
                self._refresh_resume_controls()
                self._control('button', self.controls["backgroundLog"], edit=True, enable=True)
                self._show_result("后台导出中，可继续操作 Maya。", "[BG] " + job.log_path)
                return
            with core.progress.listen(self._progress_update):
                result = core.export_group_to_abc(**config)
            if not result:
                self._progress_finish(None)
                message = "未完成导出（取消或失败），请查看 Script Editor 日志。"
                print("[EXPORT] " + message)
                self._show_result(message, message)
                return
            lines, partial = self._result_lines(result, config)
            self._progress_finish(result, partial)
            status = "部分完成，请检查日志。" if partial else "导出完成。"
            text = "\n".join(lines)
            print("\n[EXPORT] " + status + "\n" + text)
            self.last_output_dir = output_dir
            self._show_result(status, text)
            if core.cmds.window(self.WINDOW, exists=True):
                self._control('button', self.controls["openDirectory"], edit=True, enable=True)
        except Exception as exc:
            if self._retain_live_background():
                return
            message = "导出异常: {}".format(exc)
            core.cmds.warning(message)
            self._progress_finish(None)
            self._show_result("导出异常，请检查日志。", message)
        finally:
            if core._BACKGROUND_JOB is None:
                self._unlock_export()

    def _retain_live_background(self):
        job = core._BACKGROUND_JOB
        if job is None:
            return False
        process = getattr(job,"process",None)
        if process is not None and process.poll() is None:
            self._set_status("后台仍在运行，监控异常；请取消或检查日志。")
            self._refresh_resume_controls()
            try:
                job.timer.start()
            except Exception:
                # 仍保持全局工作锁，不误启下一项。
                core.cmds.warning("后台监控未启动，不能重复导出。")
            return True
        core._BACKGROUND_JOB = None
        return False

    def _unlock_export(self):

        self.running = core._EXPORT_RUNNING = False
        if core.cmds.window(self.WINDOW, exists=True):
            self._control('columnLayout', self.controls["body"], edit=True, enable=True)
            self._control('button', self.controls["close"], edit=True, enable=True)
            self._control('button', self.controls["export"], edit=True, enable=True,
                        label="导出当前场景")
            self._refresh_resume_controls()

    def _open_background_log(self, *args):
        if self.last_background_log:
            core.cmds.launch(directory=os.path.dirname(self.last_background_log))

    @staticmethod
    def _result_lines(result, config):
        zip_path, abc_path, info_path, fbx_path = result[:4]
        csv_path = result[4] if len(result) > 4 else None
        outputs = [
            ("CSV", csv_path, config.get("enable_csv", False)),
            ("ABC", abc_path, config["enable_abc"]),
            ("FBX", fbx_path, config["enable_hair_ctrl"]),
            ("TXT", info_path, True),
            ("ZIP", zip_path, config["enable_zip"]),
        ]
        lines=[]
        total=0
        for label,path,enabled in outputs:
            if path:
                try:
                    size=os.path.getsize(path)
                    total+=size
                    lines.append("[{}] {} · {}".format(label,core.disk_space.human(size),path))
                except OSError:
                    lines.append("[{}] {}".format(label,path))
            else:
                lines.append("[{}] {}".format(label,"未生成" if enabled else "未启用"))
        if total:
            lines.insert(0,"实际成品总大小："+core.disk_space.human(total))
        return (lines, any(enabled and not path for _, path, enabled in outputs))

    def _background_done(self, result, error, log_path):

        job = core._BACKGROUND_JOB
        config = job.config
        cancelled = getattr(job,"cancel_requested",False)
        core._BACKGROUND_JOB = None
        try:
            if result:
                lines, partial = self._result_lines(result, config)
                self._progress_finish(result, partial)
                status = "后台导出部分完成。" if partial else "后台导出完成。"
                self.last_output_dir = config["output_dir"]
                if core.cmds.window(self.WINDOW, exists=True):
                    self._control('button', self.controls["openDirectory"], edit=True, enable=True)
            else:
                self._progress_finish(None)
                status = ("空间不足，已停止；释放空间后续传。" if getattr(job,"space_reason","") or "空间不足" in error else ("已取消，可续传上次后台任务。" if cancelled else "后台导出失败，可检查日志后续传。"))
                lines = [error]
            text = "\n".join(lines + ["[LOG] " + log_path])
            print("[BG] " + status + "\n" + text)
            self._show_result(status, text)
        finally:
            self._unlock_export()

    def _show_result(self, status, text):
        if core.cmds.window(self.WINDOW, exists=True):
            self._control('scrollField', self.controls["result"], edit=True, text=text)
            self._set_status(status)


_UI_INSTANCE = globals().get("_UI_INSTANCE")


def show_export_ui():
    """创建或重建窗口；可在 Script Editor 中直接调用。"""
    global _UI_INSTANCE
    if core._EXPORT_RUNNING or core._PIPELINE_RUNNING or core._BACKGROUND_JOB is not None:
        core.cmds.warning("正在导出，不能重建窗口。")
        return None
    prior_queue = getattr(_UI_INSTANCE, "batch", None)
    if core.cmds.window(ABCExporterWindow.WINDOW, exists=True):
        if _UI_INSTANCE is not None:
            if prior_queue and prior_queue.entries:
                core.cmds.showWindow(_UI_INSTANCE.window)
                return _UI_INSTANCE.window
            _UI_INSTANCE.save()
        core.cmds.deleteUI(ABCExporterWindow.WINDOW, window=True)
    try:
        from .qt_controller import create_modern_window
        _UI_INSTANCE = create_modern_window()
        if prior_queue is not None:
            _UI_INSTANCE.batch = prior_queue
        return _UI_INSTANCE._build()
    except Exception as exc:
        _UI_INSTANCE = None
        if core.cmds.window(ABCExporterWindow.WINDOW, exists=True):
            core.cmds.deleteUI(ABCExporterWindow.WINDOW, window=True)
        core.cmds.warning("现代界面不可用，已回退到 Maya 原生界面：{}".format(exc))
    _UI_INSTANCE = ABCExporterWindow()
    if prior_queue is not None:
        _UI_INSTANCE.batch = prior_queue
    try:
        return _UI_INSTANCE._build()
    except Exception:
        if core.cmds.window(ABCExporterWindow.WINDOW, exists=True):
            core.cmds.deleteUI(ABCExporterWindow.WINDOW, window=True)
        _UI_INSTANCE = None
        raise
