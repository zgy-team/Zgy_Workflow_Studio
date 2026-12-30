# Zgy Workflow Studio

**面向动画与数字内容制作的节点式工作流平台。**

以 [ComfyUI](https://docs.comfy.org/basic-concepts/workflow) 的节点编排体验为标杆，将制作命令组合为节点、子图和完整工作流；不是 ComfyUI 插件，也不限制于导出。

将场景处理、动画烘焙、缓存导出、镜头预览等命令组合为可重复运行的制作流程。Maya 与 Blender 使用独立命令和宿主适配器；本地制作无需自建服务器。

![Status](https://img.shields.io/badge/status-0.1.55--dev-orange)
[![License](https://img.shields.io/badge/license-AGPL--3.0-blue)](LICENSE)
![Maya](https://img.shields.io/badge/Maya-2024%20%2F%202025-134155)
![Blender](https://img.shields.io/badge/Blender-5.0%20%2F%205.2-134155)

[获取最新开发源码](https://github.com/zgy-team/Zgy_Workflow_Studio/archive/refs/heads/main.zip) · [历史开发预发布](https://github.com/zgy-team/Zgy_Workflow_Studio/releases) · [安装指南](docs/WORKFLOW_HOSTS.md) · [模块标准](docs/MODULE_STANDARD.md) · [更新日志](CHANGELOG.md)

![工作流编排](docs/graph-preview.png)

[嵌套模块实拍](docs/nested-module.png) · [兼容节点搜索](docs/connection-picker.png) · [双向换线实拍](docs/wire-replace.png) · [节点参数实拍](docs/node-parameters.png) · [高级参数](docs/node-options.png) · [模块封装实拍](docs/module-workshop-preview.png) · [快速运行实拍](docs/quick-run-preview.png)

> 当前为框架打磨阶段，尚未正式发布。当前为 `0.1.57-dev`，每次提交推送仅递增修订号，当前暂停 Tag 和 Release；历史高版本仅为开发测试快照。

## 核心功能

以下为项目已实现的能力，包含现有 Qt 工作台与逐步迁移的新 Web 工作台；各入口的能力边界见下表。

- **三个清晰入口**：模块封装（命令 → 可复用模块）、工作流编排（模块 → 工作流）、快速运行（内置或已保存工作流 → 配置本次参数 → 执行）。一个主窗口、统一主题。

- **可视化流程**：端口双向拖线、金色提示替换已有连线，属性自动应用和草稿保存（支持撤销），预检、执行并查看日志。选中子图封装为单节点，再嵌套组合；双击进入内部画布并查看实际实例参数。拖线到空白处搜索兼容节点，一次创建并连线。
- **跨 DCC**：Maya 与 Blender 使用独立模块和执行适配器；通用模块明确标记 Common。
- **模块中心**：分类卡片、版本管理、官方目录及链接安装。已安装模块、配置和流程本地保存。
- **安全执行**：固定版本与摘要校验，保护源场景及已有输出；模块分享不下载执行任意脚本。
- **本机宿主连接（只读）**：独立工作台通过配对码连接 Maya / Blender，读取当前场景、选择、帧范围；尚不执行在线任务。[连接指南](docs/WORKFLOW_HOSTS.md#独立工作台的本机只读连接) · [连接面板实拍](docs/host-bridge-monitor.png)
- **双执行模式**：默认后台；Maya 画布/快速运行和 Blender 原生侧栏可直接运行当前内存场景（未保存亦可），支持基础检查、OBJ、FBX 与精确 ABC。[当前场景运行指南](docs/CURRENT_SCENE.md)
- **批量队列**：多场景拖入、任务快照、独立输出目录、实际进度和基于历史耗时的 ETA；中断后复核回执并仅续跑未完成任务。
- **AI / MCP 接入**：查询基础命令、搭建工作流、静态验证连接与参数，并可选择暂存草稿。[接入指南](docs/MCP.md)
- **界面更新**：Qt 组件库通道可检查、验证、启用和回滚；桌面 Web 工作台已集成 Zgy UI Kit 1.18.2；受信浏览器可检查兼容签名资源、下载验证及明确下次启动版本，正式发行尚未配置，原生一键更新仍在开发。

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

| 当前入口 | 可用能力 | 尚待接入 |
| --- | --- | --- |
| Qt 工作台 / DCC 插件 | 编排、模块管理、预检、当前场景及后台运行、队列 | 独立客户端在线执行当前场景 |
| Web 编辑模式 | 真实图编辑、自动保存、撤销、子图只读钻取、当前实例一层展开、复合模块入库和跨流程复用、智能连线；显式启用的基础 FBX/指定帧 OBJ/场景与动画范围检查、对象变换采样 JSON 后台运行、串行持久队列、回执核对、失败/取消重新预检、日志尾部、报告概要及历史；分组、注释、连线插入 | 可控并行与更多恢复方式、更多执行能力、子图结构编辑、在线模块管理 |
| Windows Tauri EXE | 0.1.51 原生壳、0.1.28 离线保底；本机项目模式接入当前 Web/Python 编辑 | 签名资源在线切换、DCC 真正执行 |

## 快速开始

1. 获取 [main 开发源码](https://github.com/zgy-team/Zgy_Workflow_Studio/archive/refs/heads/main.zip)，解压到自己的工作目录，或使用 Git 克隆仓库。
2. 根据使用环境选择入口：
   - **Windows Tauri**：[下载原生 EXE](launchers/windows/native/ZgyWorkflowStudio.exe)，7.02 MiB，壳版本 0.1.51-dev；内置保底预览0.1.28；打开当前项目请使用 `launchers/windows/StartNativeStudio.cmd`，[原生桌面使用指南](docs/NATIVE_DESKTOP.md)。正式前端资源在线切换仍待接入。
   - **Web 工作台（开发版）**：双击 `launchers/windows/StartWebStudio.cmd`，或运行 `python launch_web_studio.py --authoring` 使用真实编辑和预检；不带参数仅预览。[使用指南](docs/WEB_AUTHORING.md) · [受限后台运行](docs/WEB_EXECUTION.md)。
   - **Windows EXE**：双击 `launchers/windows/ZgyWorkflowStudio.exe`（17 KiB），自动寻找已有 Python/Qt 环境。[启动器使用说明](docs/WINDOWS_LAUNCHER.md)。
   - **独立运行**：Python 3.8+，安装兼容的 PySide2 或 PySide6，运行 `python launch_workflow_studio.py`。
   - **Maya**：将 `install_workflow_studio.py` 拖入 Maya，安装工具架快捷入口。无需复制整个项目到 Maya 用户目录。同一目录、UI Kit 未变的代码迭代可拖入 `reload_workflow_studio.py` 安全重载；切换安装或 Kit 仍需重启。窗口异常超高时使用「工具 → 恢复窗口大小」；也可复制窗口诊断。
   - **Blender**：使用 `python tools/build_blender_addon.py Zgy_Workflow_Studio_Blender_Addon.zip` 构建当前 Blender Add-on ZIP，安装后在插件偏好选择完整 Studio 的解压目录。在 3D View → N 侧栏 → Zgy Workflow 预检与执行已保存流程；图形编排在独立工作台完成。
3. 在现有 Qt 工作台打开「工作流编排」，双击画布空白搜索节点，双击节点展开属性；画布 Ctrl+D 复制选中子图、Ctrl+Z/Y 撤销/重做、Ctrl+A 全选、F 聚焦选中节点；连接端口后使用顶部「运行」。也可从「快速运行」选择内置/已保存工作流，填写本次输入、预检、运行。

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

[内置示例与 Hair 中文属性实拍](docs/sample-composites.png)。各分支默认用不同文件后缀，原工作流引用固定清单。Hair/CSV 的必填参数直接用中文表单填写。内置示例可编辑为新的本地模块，不覆盖原版本。Web 编辑模式也可多选封装、保存到本地模块库并在其他兼容工作流中复用；在 Web 中可将当前图式复合实例展开一层并独立编辑，嵌套子图内部直接编辑仍待实现；原模块版本及其他实例不变。

## 模块分享与管理

在模块中心检查官方目录、选定 DCC 与版本并安装。把已审核模块的分享链接发给别人，对方使用「链接安装」即可；无需自己的服务器。本地组合模块可以生成公开审核稿，由 GitHub PR 审核后进入目录。

- 内置模块：`workflow_studio/modules/<DCC>/<ID>/<版本>/manifest.json`
- 安装模块：`config/workflow_studio/module_library/<DCC>/<ID>/<版本>/manifest.json`
- 配置、工作流和 UI Kit 缓存：`config/workflow_studio/`

更新不会自动改动已有流程或覆盖旧版本。旧的 `modules.json` 在首次显式保存时安全迁移，保留原文件与备份。

[基础命令与工作流](docs/BASIC_COMMANDS.md) · [模块开发规范](docs/MODULE_STANDARD.md) · [组合与分享](docs/GRAPH_COMPOSITES.md) · [UI Kit 更新](docs/UI_KIT_UPDATES.md)

## 开发路线图 · 对标 ComfyUI

目标：把 Workflow Studio 打磨成面向 DCC 制作的 **本地优先、可扩展的节点式工作流平台**。先闭合桌面编辑到真实执行的链路，再拓展节点生态；以实际验收结果勾选，而不是以 UI 原型或接口占位计为完成。

### 已完成基座（0.1.35-dev）

- [x] 类型化节点、端口和依赖图；Maya / Blender / Common 模块独立。
- [x] 本地草稿、自动保存、撤销重做、复合节点封装及固定版本跨工作流复用。
- [x] 现有 Qt/DCC 路径的后台与当前场景执行、预检、批量队列及任务级恢复。
- [x] 基础模块和内置模板、版本化官方模块目录、本地模块库、MCP 静态设计辅助。
- [x] 独立工作台本机只读 DCC 连接、Tauri 原生保底预览、独立 Web 资源包校验。

### P0 · 可用独立桌面基座（当前优先）

- [x] 独立 Python 侧进程启动与生命周期握手，真实本机 Web 编辑；不依赖 DCC 或 Qt。
- [x] 原生 EXE 本机项目模式接入真实 Web/Python 编辑入口与离线保底，草稿持久恢复。[原生桌面](docs/NATIVE_DESKTOP.md)
- [x] Web 资源包可信签名离线验签、候选暂存与重验后完整资源准备（生产签名未配置）。
- [x] 已准备前端资源的离线待选记录与重验；独立资源版号、可信本机浏览器加载与回退。
- [ ] 连续画布编辑与后台持久化解耦：已接入内存 FIFO/CAS 收据、持久恢复日志后端；前端恢复和原生关闭屏障待完成。[设计路线](docs/WORKFLOW_GESTURE_PERSISTENCE.md)
- [ ] Web 前端独立签名更新：已实现受信浏览器资源列表、验签下载、下次启动选择；正式公钥/发行、原生无重建切换与回滚待实现。[更新契约](docs/WEB_UPDATE_CONTRACT.md)
- [x] Web 已保存基础 FBX 工作流显式预检与确认、单后台运行、逐节点状态、取消与回执记录。[受限运行](docs/WEB_EXECUTION.md)
- [x] 指定帧 OBJ 后台运行、场景检查 JSON 报告与只读分页历史，运行中可查看旧回执，取消仍绑定活动任务。
- [x] Web 有界持久队列：保存精确快照，显式启动串行处理；失败/取消暂停，重启待项保留且不重放未知任务。
- [x] 显式核对已封存的队列终态、查看运行日志尾部，不重跑或续发。
- [x] 明确失败/取消的队列项重新预检，确认独立入队；不覆盖、不自动执行、不重发未知。
- [ ] 扩展实时日志、更多可信节点、进一步任务级恢复及可控并行。
- [ ] 已连接 DCC 的当前场景类型化执行；场景绑定、确认与撤销、任务去重、不误写场景。[宿主连接](docs/HOST_BRIDGE_DESIGN.md)

**验收：** 独立 EXE 能从空白工作流完成两种 DCC 的真实任务并回读产物；失败时可取消、恢复，界面升级不丢草稿。

### P1 · ComfyUI 式编辑体验

- [x] 双向拖线到空白筛选兼容节点（内置及本草稿固定模块），一次添加并连线，明确确认替换，无效释放自动取消。
- [x] 画布双击/右键空白快速搜索；智能连线加入本地已安装模块的精确版本候选。
- [x] 双击或右键现有连线，筛选两端兼容节点，一次插入和撤销。
- [x] 节点库分类/搜索与精确版本收藏，独立本地配置跨服务重启保留；快捷节点搜索、双向拖线和插边可筛选收藏。
- [x] 画布多选、框选、全选、成组移动、复制内部连接，单步撤销。
- [x] Web 画布可视分组与纯文本注释，随草稿自动保存和撤销。
- [x] 100 节点 / 150 连线真实浏览器基线与缩放、平移优化（保留[前后各三轮原始测量](docs/benchmarks/large-canvas-0.1.44.json)）。
- [x] 选中节点左/右/顶/底外框对齐、横纵等距排列，一步撤销。
- [x] 画布方向键微移（Shift ×10）、F 聚焦选区。
- [ ] 更多快捷键与上下文菜单；逐轮优化大图拖动，全部手势帧耗时达标。
- [x] 当前复合节点实例展开一层，独立可编辑、连接和参数保留、一次撤销，原模块不变。
- [ ] 真实可编辑子图、公开端口和参数、子图版本管理及可视化依赖；现有工作流不被隐式改版。
- [ ] 参数控件内联与属性面板、中文节点说明、必填缺失标记、模板搜索；导入/导出、保存为新工作流与恢复草稿。

**验收：** 100 节点 / 150 连线的合成图验证拖动、缩放、连接和撤销，目标交互帧耗时 P95 ≤ 16.7ms（记录设备与实际测量）。

### P2 · 制作执行与基础节点

- [ ] 按 DCC 补齐选集、引用、动画烘焙、变换/属性、相机、检查、清理、导出与跨节点产物处理；可复用的实用复合节点和模板。
- [ ] 节点产物预览、完整依赖和错误溯源、队列持久化及可控并行；缓存只用于可验证的确定性节点，不跳过真实场景副作用。
- [ ] 互动视口拍屏、视频转码、文件体积/空间预估、单文件中断恢复研究；按实际宿主能力逐项验收。[基础命令](docs/BASIC_COMMANDS.md)

**验收：** 分别用 Maya 与 Blender 的合成场景完成多节点流程、产物回读、失败定位与续跑；不修改原始场景。

### P3 · 节点生态与扩展

- [ ] 像 ComfyUI 节点库一样搜索、预览、收藏、检查缺失依赖、安装、更新、回滚；每个模块明确 DCC、版本、权限和来源。
- [ ] 分享链接、公共模板审核与版本化官方目录，以 GitHub 为起点，不要求维护者自建服务；旧工作流保持锁定。[模块标准](docs/MODULE_STANDARD.md)
- [ ] 开发者 SDK/节点契约、模板工具、MCP 辅助搭建与诊断；社区数据模板和可信执行扩展分开，限制任意脚本及未经授权的宿主操作。

**验收：** 两个独立项目可通过固定版本的分享链接安装、缺失依赖可诊断、升级可回滚；无服务器也能本地使用。

### 发布验收

跨平台开发；以合成场景测试、真实执行回读、断线及并发故障复验为门槛。新代码需通过独立开发、测试和审查；无法实测的宿主单独列出。正式发布前保持 0.1.x-dev，暂停 Tag 和 Release。

参考：ComfyUI 官方 [节点与端口](https://docs.comfy.org/basic-concepts/nodes)、[子图](https://docs.comfy.org/zh/interface/features/subgraph)、[节点管理器](https://docs.comfy.org/manager/pack-management)、[Registry](https://docs.comfy.org/registry/overview)。借鉴交互和生态理念，而非照搬 AI 推理调度或混用 DCC API。

## 最近更新

- **0.1.57-dev**：可信浏览器资源版本选择、验签下载与下次启动；恢复日志后端原子存储及防重复提交；原生热更新、生产发行和前端恢复接入仍待完成。
- **0.1.56-dev**：连续拖动后台 FIFO 收据保存（正常静默，故障保护待确认编辑）；独立编号 Web 资源、官方包验签准备及可信本机浏览器回退，正式在线安装尚未启用。
- **0.1.55-dev**：连续后台保存的原子手势收据、冲突核对；可信完整 Web 资源本机快照读取，并固定 UI Kit 1.18.2（未启用正式在线安装）。
- **0.1.54-dev**：短时位置保存保持操作按钮视觉状态，保留互斥；修复指针捕获取消边界。
- **0.1.53-dev**：修复注释拖动等待回执时位置回跳，减少纯布局操作对节点图的重绘；修复 Windows Kit 构建身份检查。
- **0.1.52-dev**：实际 Web 消费升级至 UI Kit 1.16.0；更新管理区分工作台与组件库，修复新版节点拖拽/点击兼容，新增离线待选状态核验。
- **0.1.51-dev**：原生项目工作台接入与保底分离（Windows WebView2 CI 已验证）；修复 Windows 前端待选更新并发发布。
- **0.1.50-dev**：P0 已验证前端资源离线待选记录（不激活）；P1 快捷搜索及兼容连线候选收藏。
- **0.1.49-dev**：P0 真实任务统计与日志跟随；P1 键盘微移即时预览。
- **0.1.48-dev**：P0 已核对报告结果概要；P1 复合节点展开一层后独立编辑。
- **0.1.47-dev**：P0 对象变换采样 JSON；P1 方向键微移与 F 聚焦选区。
- **0.1.46-dev**：P0 动画范围检查 JSON；P1 选区外框对齐与横纵等距排列。
- **0.1.45-dev**：P0 严格受限的场景检查 JSON 报告；P1 节点库分类与精确版本收藏。
- **0.1.44-dev**：P0 失败/取消任务手动重预检并独立入队；P1 精确连线标识与拖动预览合帧。
- **0.1.43-dev**：P0 离线候选重验和完整资源准备、修复 Python 3.8 故障注入测试；P1 单节点与连线独立增量渲染。
- **0.1.42-dev**：P0 Web 资源签名离线验签与候选暂存；P1 大图画布实测与性能打磨。
- **0.1.41-dev**：P0 独立 Python 编辑侧进程握手与生命周期；P1 现有连线兼容节点插入。
- **0.1.40-dev**：P0 中断队列的精确终态回执核对与有界日志；P1 持久可视分组及注释。
- **0.1.39-dev**：P0 显式持久队列与串行调度；P1 多选、框选、成组拖动和复制内部连线。
- **0.1.38-dev**：P0 指定帧 OBJ 后台运行、最近运行记录；P1 空白快速搜索、已安装版本兼容候选。
- **0.1.37-dev**：P0 基础 FBX 受限后台运行；P1 Web 双向拖线兼容节点选择及原子替换。
- **0.1.36-dev**：明确 ComfyUI 式产品路线及 Qt/Web/Tauri 当前能力边界（文档与版本同步）。
- **0.1.35-dev**：Web 复合模块显式入库，固定版本跨工作流复用。
- **0.1.34-dev**：Web 多选封装、自动保存、嵌套只读检查及单步撤销。
- **0.1.33-dev**：Web 已安装模块目录、DCC 过滤、固定摘要添加。
- **0.1.32-dev**：Web 真正子图钻取与无损返回父图。
- **0.1.31-dev**：Web 持久化撤销重做及修订冲突保护。

[完整版本记录](CHANGELOG.md) · [项目架构](docs/ARCHITECTURE.md) · [验收记录](docs/VALIDATION.md) · [历史功能迁移说明](docs/STRUCTURE_MIGRATION.md)

> 旧版本独立 ABC 工具继续使用原发行包；新工作台已支持任务级续跑，单个导出文件内部的断点恢复尚未接入。宿主回归基于隔离环境、合成场景，不代表所有生产工程已经验证。

## License

核心与 Maya 适配采用 [AGPL-3.0-only](LICENSE)，Blender 专用适配采用 [GPL-3.0-or-later](LICENSES/GPL-3.0-or-later.txt)，内置 Zgy UI Kit 采用 [Apache-2.0](zgy_ui/LICENSE.txt)。用户场景、动画、输出和私有流程不因使用本工具自动改变许可。[详情](docs/LICENSING.md)
