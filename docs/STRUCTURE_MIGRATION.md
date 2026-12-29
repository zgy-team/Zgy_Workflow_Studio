# 从旧 ABC 工具到 Workflow Studio

本次清理仅改变当前软件包和仓库结构，不会删除用户电脑里的旧插件、
配置、队列、导出文件、工具架，也不会修改已有历史发行版本。

| 旧组件 | 当前处理 |
|---|---|
| abc_hair_exporter 顶层包 | 退出当前发行 |
| ABC 单独 Qt 界面、旧 QSS/icon、旧独立 UI Kit 边界 | 移除；使用新工作台及共享 UI Kit |
| launch.py / 旧 ABC 拖拽安装器 | 移除；新 Maya 入口和 install_workflow_studio.py |
| 旧单任务 Qt 表单 workbench_editor.py | 移除重复入口；顺序工作台、节点画布、CLI 保留 |
| 旧前台 BackgroundJob、专用 worker.py、旧 FIFO 队列模型/ETA 面板和设置持久化 | 旧组件移除；从 2.2.0 起使用新 [持久化批量队列](BATCH_QUEUE.md) |
| ABC 精确选择、Hair FBX、CSV、预热、固定 FBX 设置、磁盘检查、进度 | 保留并迁入 workflow_studio/runtime/adapters/maya/engine |
| 引用替换 | 从 2.1.0 起恢复为 [独立 Maya 引用替换模块](MAYA_REFERENCE_SWAP.md)，支持顺序与节点流程 |
| 内部快照/恢复 checkpoint、独占 checkpoint 锁 | 保留后台基础和其算法回归；尚未作为新图模块公开 |
| 旧 UI 专属测试 | 随对应已删除界面移除；真实宿主、选择、Hair、CSV、预热、参考替换、checkpoint、空间、回执及现有图/模块/UI测试保留 |
| 旧用户配置和历史发布资产 | 不读取、不清空、不迁移、不修改 |

新 Maya 安装器将工作台按钮放到当前选中的工具架，命令指向解压目录，
不复制任何项目文件到 C 盘或 Maya 用户脚本。只按自身 docTag 识别
并更新自己的按钮；旧 ABC 按钮不动。不同安装位置已经加载时要求
重启 Maya，不强行卸载正在使用的模块。

旧完整 GUI 的任务级队列、拖拽加入及 ETA 已由新队列接管。旧单文件内部 checkpoint 恢复交互、旧项目配置/旧清单自动恢复仍未迁移；当前精确模型清单可在 Maya 中拾取和追加并保存工作流。后台 checkpoint 已验证算法仍留作后续基础，不等于支持单个导出文件内部恢复。现有顺序和节点工作流、模块库、显式版本
更新、跨 DCC 调度、取消与真实回执继续使用原有新架构。

## 当前开发阶段：目录与命名统一

旧根目录 `export_workbench/` 已迁入 `workflow_studio/runtime/`，不再作为第二套 Python 包。已发布模块 ID、版本、摘要、图/队列/本地配置 schema 均保持不变。

- 后台任务唯一入口：`run_workflow_task.py`；旧 `run_export_job.py` 已移除。开发阶段不维护旧 CLI 和旧 Add-on 的兼容转发；Blender 必须同步构建当前 Add-on。
- 内置模块：`workflow_studio/modules/<DCC>/<ID>/<version>/manifest.json`；执行代码属于 runtime，不与可安装数据模块混放。
- 开发打包、模板审核命令移入 `tools/`；旧 Python 内部导入路径改为 `workflow_studio.runtime`，不再维护重复包。
- 更新 ZIP 时先关闭 Maya、Blender 与工作台并确认队列暂停/结束，备份原项目的完整 `config/`，新目录解压并恢复该配置，再重新拖入 Maya 安装器。Git checkout 正常更新会删除已被追踪的旧包。不要将旧根目录引擎复制进新目录；更新后重启宿主，避免新旧 Python 模块同时留在内存。
