# Workflow Studio 执行与属性编辑底座（本地候选，未发布）

> Historical validation / candidate record. The old standalone ABC UI, single-job Qt editor and old launch/installer files were later removed; see [current architecture](ARCHITECTURE.md) and [migration](STRUCTURE_MIGRATION.md). Historical commands refer to their original release, not the current tree.


此候选保留已验证的通用任务契约和原 Maya 工作台，新增能力元数据、可修改的独立任务草稿与 Qt/QProcess 执行底座。用户最终希望可组合的动画制作流程工作台，所以固定表单仅是模块属性与执行原型，**不作为最终产品发布**。当时仓库名为 Zgy_Export_Workbench（现已更名为 Zgy_Workflow_Studio）；后续视觉编排与模块中心按 MODULE_WORKFLOW_DESIGN 继续。

## 底座

- `workflow_studio.runtime.task_profile`（现行路径，历史为旧工程的任务草稿模块）：宿主/格式/类型化参数描述，跨设备草稿（允许尚未挂载的路径，预检严格要求本地实际文件），JSON 的显式保存/加载，输出冲突检查、可复制安全命令、独立 config。
- `prepare_run`：仅用户明确点击执行后生成私有任务快照与请求 UUID，检查实际宿主程序路径，创建独立 Maya/Blender 用户配置目录；不修改源/原配置或原 GUI。
- `process.TaskProcess`：QProcess 直接 program + argv、异步有界日志、运行/取消、禁止重入、退出状态。Qt5 初测重复销毁 QProcess 在信号回调中产生崩溃，改为每控制器持有唯一可复用 QProcess 与自有取消定时器。
- `receipt`：真实 CLI 在正常完成后写请求 ID 与计划输出路径；控制器同时核对正常退出、精确回执、实际非空文件才能标成功。缺少回执、有部分输出或异常退出时标未知/失败/取消，禁止盲目重发，不伪造进度百分比。
- `workbench_editor.py`：单任务表单原型，使用现有 zgy_ui 1.5.4（独立 UI Kit 1.6.0 更新机制已另行完成；此候选未重复改写原更新器）。支持两栏/窄屏回流、宿主动态参数、命令与后台执行。之后作为流程编排中的模块属性编辑器或调试入口使用。
- 独立编辑器配置为 `config/workbench_editor/editor.json`，只写自身 schema，原 Maya 配置/队列不读取或修改。无自动网络、未完成任务不允许关闭窗口，取消只作用于当前后台进程。突发中断可能留下输出目录中的暂存文件，需人工核查。

## 实测

所有数据为隔离临时合成场景/配置。

- 普通 Python 新增编辑器契约 9 项通过；单测总计 230 × 3 轮 × Maya2024/2025 = 1380 次通过（包括原 Maya 业务回归）。
- 真 PySide2/PySide6 编辑器 smoke 各 3 轮：两种宿主任意切换、格式与选项动态、JSON 往返、独立配置持久化、原配置哨兵、390/560/820/1010 宽响应、输出冲突、QProcess 成功/失败/未知/取消、无重复启动、关闭保护等通过。
- 真 Qt5 Maya2024 编辑器启动实际 mayapy（ABC、Hair FBX、CSV、ZIP）和 Blender5.2（ABC/动画 FBX/ZIP）；真 Qt6 Maya2025 同样启动 mayapy 与 Blender5.0；计划输出、CSV 逐帧、ZIP 文件成员、回执和原源文件 SHA 不变，均通过。
- 原生产 Maya/Blender 场景、网络盘、大文件、复杂毛发/骨架、统一多模块流程调度仍待验收。底座未发布，不覆盖公开 v1.10.0。

复现：在候选目录执行 `mayapy tests/editor_qt_smoke.py`、`mayapy -m unittest discover -s tests -p 'test_*.py'`；实际宿主测试执行 `mayapy tests/editor_host_smoke.py --blender <Blender可执行文件>`（全部使用独立合成临时数据）。独立界面预览使用 `python workbench_editor.py`（有 PySide 环境）。
