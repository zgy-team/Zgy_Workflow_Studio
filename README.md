# Zgy Workflow Studio

**为动画与数字内容制作而设计的模块化流程工作台。**

将场景处理、导出、镜头预览等工具拖入节点画布，组合、保存、复用和分享自己的制作流程。支持 Maya、Blender 与独立运行，无需搭建服务器。

![Status](https://img.shields.io/badge/status-0.1.35--dev-orange)
[![License](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)
![Maya](https://img.shields.io/badge/Maya-2024%20%2F%202025-134155)
![Blender](https://img.shields.io/badge/Blender-5.0%20%2F%205.2-134155)

[获取最新开发源码](https://github.com/zgy-team/Zgy_Workflow_Studio/archive/refs/heads/main.zip) · [历史开发预发布](https://github.com/zgy-team/Zgy_Workflow_Studio/releases) · [安装指南](docs/WORKFLOW_HOSTS.md) · [模块标准](docs/MODULE_STANDARD.md) · [更新日志](CHANGELOG.md)

![工作流编排](docs/graph-preview.png)

[嵌套模块实拍](docs/nested-module.png) · [兼容节点搜索](docs/connection-picker.png) · [双向换线实拍](docs/wire-replace.png) · [节点参数实拍](docs/node-parameters.png) · [高级参数](docs/node-options.png) · [模块封装实拍](docs/module-workshop-preview.png) · [快速运行实拍](docs/quick-run-preview.png)

> 当前为框架打磨阶段，尚未正式发布。当前为 `0.1.35-dev`，每次提交推送仅递增修订号，当前暂停 Tag 和 Release；历史高版本仅为开发测试快照。

## 核心功能

- **三个清晰入口**：模块封装（命令 → 可复用模块）、工作流编排（模块 → 工作流）、快速运行（内置或已保存工作流 → 配置本次参数 → 执行）。一个主窗口、统一主题。

- **可视化流程**：端口双向拖线、金色提示替换已有连线，属性自动应用和草稿保存（支持撤销），预检、执行并查看日志。选中子图封装为单节点，再嵌套组合；双击进入内部画布并查看实际实例参数。拖线到空白处搜索兼容节点，一次创建并连线。
- **跨 DCC**：Maya 与 Blender 使用独立模块和执行适配器；通用模块明确标记 Common。
- **模块中心**：分类卡片、版本管理、官方目录及链接安装。已安装模块、配置和流程本地保存。
- **安全执行**：固定版本与摘要校验，保护源场景及已有输出；模块分享不下载执行任意脚本。
- **本机宿主连接（只读）**：独立工作台通过配对码连接 Maya / Blender，读取当前场景、选择、帧范围；尚不执行在线任务。[连接指南](docs/WORKFLOW_HOSTS.md#独立工作台的本机只读连接) · [连接面板实拍](docs/host-bridge-monitor.png)
- **双执行模式**：默认后台；Maya 画布/快速运行和 Blender 原生侧栏可直接运行当前内存场景（未保存亦可），支持基础检查、OBJ、FBX 与精确 ABC。[当前场景运行指南](docs/CURRENT_SCENE.md)
- **批量队列**：多场景拖入、任务快照、独立输出目录、实际进度和基于历史耗时的 ETA；中断后复核回执并仅续跑未完成任务。
- **AI / MCP 接入**：查询基础命令、搭建工作流、静态验证连接与参数，并可选择暂存草稿。[接入指南](docs/MCP.md)
- **界面更新**：独立 Zgy UI Kit 更新管理，可检查、验证、启用与回滚。

| 已支持模块 | Maya | Blender |
| --- | --- | --- |
| 场景、精确选择、帧范围 | ✓ | ✓ |
| Alembic | ✓ | ✓ |
| 引用替换 | ✓ | — |
| FBX | 场景 FBX / 选中对象 FBX / Hair Ctrl FBX | 动画 FBX |
| 场景检查报告 / 动画范围检查 | JSON | JSON |
| 对象变换采样 | 逐帧 TRS / 世界矩阵 | 逐帧变换 / 世界矩阵 |
| 指定帧 OBJ | 精确直接网格 | 选中网格 |
| CSV | 控制器属性 | — |
| ZIP | ✓ | ✓ |
| 后台镜头预览 | OGS | Workbench |

镜头预览支持 PNG 序列与可选 MP4，不等同于交互视口拍屏。

## 快速开始

1. 获取 [main 开发源码](https://github.com/zgy-team/Zgy_Workflow_Studio/archive/refs/heads/main.zip)，解压到自己的工作目录，或使用 Git 克隆仓库。
2. 根据使用环境选择入口：
   - **Windows Tauri**：[下载原生 EXE](launchers/windows/native/ZgyWorkflowStudio.exe)，6.88 MiB，壳版本 0.1.28-dev；前端资源独立发布。
   - **Web 迁移预览**：双击 `launchers/windows/StartWebStudio.cmd`，或运行 `python launch_web_studio.py`。[迁移说明](docs/WEB_DESKTOP_MIGRATION.md)。
   - **Windows EXE**：双击 `launchers/windows/ZgyWorkflowStudio.exe`（17 KiB），自动寻找已有 Python/Qt 环境。[启动器使用说明](docs/WINDOWS_LAUNCHER.md)。
   - **独立运行**：Python 3.8+，安装兼容的 PySide2 或 PySide6，运行 `python launch_workflow_studio.py`。
   - **Maya**：将 `install_workflow_studio.py` 拖入 Maya，安装工具架快捷入口。无需复制整个项目到 Maya 用户目录。同一目录、UI Kit 未变的代码迭代可拖入 `reload_workflow_studio.py` 安全重载；切换安装或 Kit 仍需重启。窗口异常超高时使用「工具 → 恢复窗口大小」；也可复制窗口诊断。
   - **Blender**：使用 `python tools/build_blender_addon.py Zgy_Workflow_Studio_Blender_Addon.zip` 构建当前 Blender Add-on ZIP，安装后在插件偏好选择完整 Studio 的解压目录。在 3D View → N 侧栏 → Zgy Workflow 预检与执行已保存流程；图形编排在独立工作台完成。
3. 打开「工作流编排」，双击画布空白搜索节点，双击节点展开属性；画布 Ctrl+D 复制选中子图、Ctrl+Z/Y 撤销/重做、Ctrl+A 全选、F 聚焦选中节点；连接端口后使用顶部「运行」。也可从「快速运行」选择内置/已保存工作流，填写本次输入、预检、运行。

[宿主安装与运行](docs/WORKFLOW_HOSTS.md) · [节点画布指南](docs/WORKFLOW_GRAPH.md) · [镜头预览](docs/CAMERA_PREVIEW.md) · [Maya 引用替换](docs/MAYA_REFERENCE_SWAP.md) · [批量队列指南](docs/BATCH_QUEUE.md)

## 工作流库

![工作流库](docs/workflow-examples-preview.png)

工作流编排左侧「工作流库」与快速运行中都有内置和已保存分类。内置工作流按 DCC / 版本存放，目前 15 套，可搜索 FBX、ABC、镜头拍屏、指定帧 OBJ、场景/动画检查等。打开会替换草稿（有修改时确认）；追加复制节点与连线，不修改原有快照。内置只读，快速运行允许填写本次参数直接执行，不必保存；也可以保存自己的工作流反复使用。Maya 的 FBX 是完整场景后台动画导出，与 Hair Ctrl FBX 分离；Blender FBX 需要明确对象清单。拍屏为后台指定镜头 PNG ZIP，选配 MP4（需要 FFmpeg）；需填写相机和 1–500 帧范围。当前 Maya 场景已保存且无修改时会自动绑定文件与目录，切换场景后不会悄悄改写已保存工作流。

## 内置复合节点

在「节点库 → 组合」中直接拖入标有 **内置示例** 的节点，不需要联网安装。连接「打开源场景」的 Scene 端口，填写输出位置及相应参数，预检后运行。它们也可再次封装，双击进入内部结构。

| Maya | Blender |
| --- | --- |
| 动画交付 · FBX + 动画范围报告 | 选中对象交付 · ABC + FBX |
| 精确缓存 · ABC + 场景报告 | |
| Hair 数据交付 · FBX + CSV（仅后台） | |

[内置示例与 Hair 中文属性实拍](docs/sample-composites.png)。各分支默认用不同文件后缀，原工作流引用固定清单。Hair/CSV 的必填参数直接用中文表单填写。内置示例可编辑为新的本地模块，不覆盖原版本。

## 模块分享与管理

在模块中心检查官方目录、选定 DCC 与版本并安装。把已审核模块的分享链接发给别人，对方使用「链接安装」即可；无需自己的服务器。本地组合模块可以生成公开审核稿，由 GitHub PR 审核后进入目录。

- 内置模块：`workflow_studio/modules/<DCC>/<ID>/<版本>/manifest.json`
- 安装模块：`config/workflow_studio/module_library/<DCC>/<ID>/<版本>/manifest.json`
- 配置、工作流和 UI Kit 缓存：`config/workflow_studio/`

更新不会自动改动已有流程或覆盖旧版本。旧的 `modules.json` 在首次显式保存时安全迁移，保留原文件与备份。

[基础命令与工作流](docs/BASIC_COMMANDS.md) · [模块开发规范](docs/MODULE_STANDARD.md) · [组合与分享](docs/GRAPH_COMPOSITES.md) · [UI Kit 更新](docs/UI_KIT_UPDATES.md)

## 开发目标

- [x] 通用流程底座与 Maya / Blender 独立执行模块
- [x] 节点编排、子图封装、模块版本锁与在线安装
- [x] 镜头预览、独立 UI Kit 更新与本地配置持久化
- [x] Maya 独立引用替换模块、源 Rig / 渲染 Rig 保护
- [x] 批量队列、任务级断点续跑与实际耗时 ETA
- [x] MCP 本地只读设计辅助与可选草稿导入
- [x] 指定帧 OBJ、动画范围检查、工作流搜索
- [x] 当前场景与后台双执行模式（基础导出、检查）
- [x] 独立工作台只读在线连接 Maya / Blender（[设计路线](docs/HOST_BRIDGE_DESIGN.md)）
- [ ] 在线宿主执行、场景写入事务与 Tauri 桌面外壳
- [ ] 更多场景处理、产物后处理与 AI 开发诊断
- [ ] 单个 Alembic 文件内的分帧/分块恢复
- [ ] 交互式视口拍屏与更多场景处理模块
- [ ] 社区模块审核、搜索与收藏体验
- [ ] 并行调度与更多跨节点产物处理

## 最近更新

- **0.1.35-dev**：Web 复合模块可显式保存到本地模块库，其他工作流按固定版本复用。[使用指南](docs/WEB_AUTHORING.md)。
- **0.1.34-dev**：Web 画布多选封装、自动保存、当前草稿复用、嵌套只读检查及单步撤销。[使用指南](docs/WEB_AUTHORING.md)。
- **0.1.33-dev**：Web 模块库读取真实已安装版本，按 DCC 分类，固定摘要添加及独立草稿恢复。[使用指南](docs/WEB_AUTHORING.md)。
- **0.1.32-dev**: Nested Web composite drilldown, actual instance parameters and lossless return to the parent graph. [Web authoring](docs/WEB_AUTHORING.md).
- **0.1.31-dev**: Persistent Web undo/redo, atomic bounded history and stale revision protection. [Web authoring](docs/WEB_AUTHORING.md).
- **0.1.30-dev**: Web graph authoring, typed edits, automatic draft persistence and compiler preflight. [Web authoring](docs/WEB_AUTHORING.md).
- **0.1.29-dev**: Independent Web resource update bundle contract. [Update design](docs/WEB_UPDATE_CONTRACT.md).
- **0.1.28-dev**: Native Tauri Windows desktop build pipeline. [Native guide](docs/NATIVE_DESKTOP.md).
- **0.1.27-dev**：Web/Vue 桌面迁移预览，可通过新入口使用真实节点目录。
- **0.1.26-dev**：Windows 轻量 EXE 启动器，无需手动输入 Python 命令，自动探测已有环境。
- **0.1.25-dev**：独立客户端仅本机配对的 Maya/Blender 只读桥接、主线程场景快照与多宿主连接登记；明确协议、目录和命名规范。
- **0.1.24-dev**：修复已激活在线 UI Kit 后误报需要重启；同一已加载且通过验证的缓存可热重载工作台核心，真正切换或损坏仍要求重启。
- **0.1.23-dev**：四套可执行内置复合节点，Hair/CSV 等嵌套参数使用实际宿主控件；MCP 可查询、构建与静态验证组合示例。
- **0.1.22-dev**：多层组合模块内部浏览、边界端口映射、实例参数与新版本编辑；拖线到空白处过滤兼容节点，一步添加并连接。
- **0.1.21-dev**：双向拖线、直接替换已有输入连接、金色预览反馈与单步撤销；释放到空白或无效端口保留原连接；打开工作流时适应延迟布局，不覆盖用户缩放。
- **0.1.20-dev**：节点属性自动应用、合并连续输入的撤销记录；无效输入提示并保留最后有效值，保存工作流库仍独立。
- **0.1.19-dev**：时间节点场景/自定义模式、起止帧和帧数、节点摘要；属性中文化及按宿主声明呈现高级参数。
- **0.1.18-dev**：画布撤销/重做、子图复制、全选与聚焦，增删节点和连线使用增量更新。
- **0.1.17-dev**：同步工作流搜索验收数量，保持新增命令可见。
- **0.1.16-dev**：统一工作区图标、节点、资源及搜索；新增双 DCC 对象变换逐帧采样与两个示例。
- **0.1.15-dev**：当前场景支持精确 ABC 导出，不重新打开场景；仍保留后台预热与引用替换。
- **0.1.14-dev**：新增 Maya / Blender 当前场景运行，无需保存或重开场景，支持 OBJ、FBX 与检查报告，和后台队列独立。
- **0.1.13-dev**：双 DCC 指定帧 OBJ、动画范围检查，13 套内置工作流与搜索，MCP 单帧诊断。
- **0.1.12-dev**：Windows 长短路径模拟测试修正，跨平台回归加固。
- **0.1.11-dev**：新增 Maya 选中对象 FBX、Maya/Blender 场景检查报告，提供 MCP 工作流设计与草稿接入。
- **0.1.10-dev**：独立环境可查看预检输出；缺失执行程序时仅禁止运行。
- **0.1.9-dev**：画布为主，顶部运行、双击节点搜索、可折叠资源/属性/日志；快速运行直接配置内置和已保存工作流，本次参数隔离。
- **0.1.8-dev**：标准内置工作流资源和本地工作流库、打开与追加、统一主题确认弹窗、节点拖动性能优化。
- **0.1.7-dev**：顶部版本号，统一菜单箭头，六套内置示例，Maya 完整场景 FBX。
- **0.1.6-dev**：画布中键平移、滚轮缩放、拖线反馈与失败自动取消。

以下为历史开发测试快照，并非正式发布：
- **2.2.0**：跨 DCC 批量队列、持久化回执、取消/暂停/任务级续跑、历史耗时 ETA。
- **2.1.0**：Maya 引用替换模块，支持精确引用身份与渲染 Rig 导出，保持源场景和其他分支不变。
- **2.0.2**：修复 Maya 模块中心关闭时误触发列表刷新、窗口无法关闭的问题。
- **2.0.1**：仓库统一更名，迁移官方模块下载地址，新客户端兼容旧分享链接，更新发布文档。
- **2.0.0**：标准化模块清单与安装目录，重构旧 ABC 插件为独立底层能力，新增后台镜头预览与 MP4。
- **1.13.0**：卡片模块库、子图封装、分享链接与发布审核准备。

[完整版本记录](CHANGELOG.md) · [项目架构](docs/ARCHITECTURE.md) · [历史功能迁移说明](docs/STRUCTURE_MIGRATION.md)

> 旧版本独立 ABC 工具继续使用原发行包；新工作台已支持任务级续跑，单个导出文件内部的断点恢复尚未接入。宿主回归基于隔离环境、合成场景，不代表所有生产工程已经验证。

## License

核心与 Maya 适配采用 [AGPL-3.0-only](LICENSE)，Blender 专用适配采用 [GPL-3.0-or-later](LICENSES/GPL-3.0-or-later.txt)，内置 Zgy UI Kit 采用 [Apache-2.0](zgy_ui/LICENSE.txt)。用户场景、动画、输出和私有流程不因使用本工具自动改变许可。[详情](docs/LICENSING.md)
