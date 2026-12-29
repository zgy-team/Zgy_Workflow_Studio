# 架构与目录规范

Zgy Workflow Studio 是通用 DCC 制作流程工作台。旧 ABC/Hair Ctrl
独立界面已退出当前分发包，已验证的 Maya 后台算法保留在专门的宿主执行层。

## 项目结构

```text
Zgy_Workflow_Studio/
├── launch_workflow_studio.py       # 单一独立工作台：节点/顺序模式
├── maya_workflow_studio.py         # Maya Qt 工作台入口
├── maya_studio_bridge.py           # Maya 轻量本机连接入口（不依赖 Qt）
├── install_workflow_studio.py      # Maya 工具架安装入口
├── reload_workflow_studio.py       # 同目录、同 Kit 的开发热重载入口
├── run_workflow_task.py            # 标准 DCC 后台任务入口
├── workflow_studio/                # 唯一生产工作台 Python 包
│   ├── version.py, paths.py        # 统一版本与项目根路径
│   ├── modules/                    # 内置模块：DCC / ID / 版本 / manifest.json
│   ├── runtime/                    # 可信任务运行时，不依赖 Qt
│   │   ├── cli.py                  # 命令行协议
│   │   ├── model.py, runner.py     # 任务契约、执行及独占输出发布
│   │   ├── task_profile.py         # 任务草稿、预检和宿主 argv
│   │   ├── receipt.py, durable.py  # 普通/持久回执、完整性校验
│   │   ├── capture.py, capture_video.py, png_verify.py
│   │   ├── reference.py
│   │   ├── bridge/                # 本机只读协议：不依赖 DCC 与 Qt
│   │   │   ├── protocol.py         # 类型、认证消息、版本与数据上限
│   │   │   ├── transport.py        # 固定环回地址、限长帧传输
│   │   │   ├── service.py          # 连接生命周期与主线程读取队列
│   │   │   ├── client.py           # 独立客户端、会话与验证
│   │   │   └── connections.py      # 多宿主连接登记与状态
│   │   └── adapters/               # DCC 专属可信执行实现
│   │       ├── maya/               # Maya 专属执行器
│   │       │   ├── bridge.py       # Maya 原生只读桥接/idle 回调
│   │       │   ├── export.py, capture.py, timeline.py
│   │       │   └── engine/         # ABC/Hair FBX/CSV 基础算法
│   │       └── blender/            # Blender 专属执行器
│   │           ├── bridge.py       # Blender 原生只读桥接/timer 回调
│   │           └── export.py, capture.py
│   ├── batch/                      # 持久队列、调度、Qt 队列窗口
│   ├── authoring/                 # Web 无宿主图编辑、原子历史、子图投影与预检
│   ├── model.py, graph.py, graph_composite.py
│   ├── compiler.py, graph_compiler.py
│   ├── process.py, native_run.py   # 工作流顺序调度
│   ├── qt_task_process.py          # Qt 子进程桥接（不进入纯 runtime）
│   ├── module_paths.py, storage.py, graph_storage.py
│   ├── editor.py, graph_editor.py, module_gallery.py
│   ├── bridge_ui.py                # 过渡 Qt 独立客户端连接面板
│   ├── workflow_library.py, run_center.py, compact_status.py
│   ├── bounded_scroll.py, window_geometry.py
│   ├── registry.py, graph_catalog.py
│   └── kit_bootstrap.py, kit_manager.py, resources/
├── workflow_studio_blender/        # Blender bpy 原生 Add-on
│   └── bridge_panel.py             # 只读连接面板，与旧运行面板分离
├── registry/                       # 已审核的公共数据模块
├── zgy_ui/                         # 独立维护的 UI Kit
├── tools/                          # 开发、检查、发布打包与模板提交工具
├── tests/                          # 单元、Qt、真实 DCC 合成验收
├── docs/                           # 用户指南、模块标准与迁移记录
└── config/workflow_studio/         # 本地配置，不进入 Git
    ├── module_library/             # DCC / 模块 / 版本 / manifest.json
    ├── graph/                      # 工作流草稿
    ├── module_drafts/              # 模块内部编辑草稿
    ├── workflows/                  # 按 DCC 保存运行快照
    ├── batch_queue/                # 各宿主持久任务、日志、回执
    ├── runs/                       # 执行记录
    └── ui_kit_cache/               # UI Kit 独立更新
```

## 目录与命名约定

- Python 包、模块、函数和字段统一用小写 `snake_case`；一般类名用 `PascalCase`，Blender Operator/Panel 继承宿主命名约定。仓库和产品展示名称保持既有品牌。
- 基础命令的固定 ID 使用 `builtin.<dcc>.<domain>.<operation>@<semver>`，通用与历史 ID 不改名；本地组合与内置示例各自有稳定命名空间。参数、端口、协议字段采用明确的英文机器键，中文展示标签与帮助由客户端映射。
- 工作流文档、模块清单、桥接协议和应用修订号各自版本化。协议标识分别为 endpoint_id、session_id、request_id、scene_id，不使用意义不清的通用 ID。
- 根目录仅保留可执行入口与必要安装入口，开发/验证脚本进入 tools，测试与合成场景进入 tests；工作区数据写入 config，不混入源文件。测试命名分别使用 test_*.py（纯合同）、*_qt_smoke.py（GUI）、*_native_smoke.py（真实 DCC）及 *_fixture.py（隔离输入）。
- 新宿主必须使用独立 runtime/adapters/<dcc>/ 实现，复用 bridge 协议与传输，不直接访问其他 DCC。Qt 与未来 Web 客户端只能使用明确的核心接口，不能替代编译、读取宿主 SDK 或执行用户提供的任意代码。
- 未来独立端在明确开始实施时使用独立 desktop/（Web 前端及 Tauri 外壳），按 features、components、bridge、types 分层，与 Python 核心通过固定协议交换数据。现有大型 Qt 编辑器在独立端逐步替代后拆分，不为目录好看而提前搬迁已验证模块。

## 单窗口编辑

主窗口分为「工作流编排 / 模块封装 / 快速运行」三页，顺序草稿放入工具菜单仅作补充编排及迁移。工作流和模块内部草稿分别保存；本地已命名工作流以快照加入运行库，快速运行只读取已保存快照并走原有预检和执行器。隐藏页面不参与活动窗体的最小尺寸计算。

## 分层边界

内置模块是版本化的 JSON 声明，不是任意 Python 文件。可信执行器只由 runtime 中的已审核代码提供，不扫描用户模块库执行脚本。

框架打磨期只维护 workflow_studio.runtime 及标准入口 run_workflow_task.py，不保留旧导入别名或旧任务入口。产品采用 0.1.x-dev，每次提交推送仅递增修订号，变更累积于 Unreleased；模块声明和执行器分别管理。

- UI 不直接加载 DCC SDK 或执行任意模块脚本。模型和编译器仅解释既有
  类型端口、模块版本、依赖锁与参数；不在预检时打开源场景。
- 可信后台任务经过 `Job`、adapter validation、独占暂存和真实回执。
  mayapy / Blender 子进程使用显式 argv 和隔离工作目录。工作台不
  修改用户当前互动场景。
- Maya 引擎保留已验证的精确 ABC 选择、Hair 默认姿势/烘焙、CSV、
  预热、磁盘预估和参考替换算法。旧前台 Qt 控制器、旧安装/配置读取、
  独立 worker 入口、单独队列界面不在当前包中。
- 内部快照、参考替换与 checkpoint 组件是已验证的后续模块化基础；
  未接入当前通用流程的旧高级功能不得标注为已实现（详见迁移清单）。
- 原生 Blender 面板只负责 Blender 任务，Maya 嵌入只负责 Maya；独立
  工作台允许明确的跨 DCC 分支。UI Kit 独立版本与工作流业务解耦。
- registry 模块是声明式数据，不下载执行任意 Python。公开模块须审核、
  固定版本和 SHA256；本地配置、场景、日志、凭据不会进入公开目录。

## 任务与执行

Job schema 1 保持兼容，包含 host、源场景、输出目录、名称、格式、
选择、帧范围与宿主选项。工作流 schema 1（顺序）与 schema 2（类型
图）统一编译为后台任务。图式组合模块在预检真实展开，检查 DCC、
场景来源、端口类型、依赖、全局输出冲突、循环/深度/数量。

导出任务只写同目标盘的私有 stage，再按计划使用无覆盖发布。现阶段
不支持的文件系统安全失败，不降级到覆盖文件。真实宿主回执确认
身份和全部非空产物；失败、取消、不确定状态停止后续任务。
已有成功产物保留，不自动删除或重跑。相机预览与实际交互视口捕获
是不同模块，当前支持的是隔离后台相机渲染。

## 扩展规则

新增宿主必须经固定注册表实现 capabilities、validate、files 和
export，禁止用用户输入动态导入执行器。新增模块不得改变已发行 ID
或既有锁定 digest；需要兼容变更时发布新版本。所有功能需纯模型
测试、对应宿主真实合成场景验证、源文件 SHA 及防覆盖回归。

内置及已安装模块详细字段、版本锁、迁移和信任边界见 [模块标准](MODULE_STANDARD.md)。

## Web desktop preview

`desktop/web/` owns the Vue renderer, locked dependencies and checked static assets. `tools/export_web_snapshot.py` projects only trusted built-in catalog data; `launch_web_studio.py` serves only those assets from a loopback port. The Python runtime is unchanged and must remain the sole execution/validation authority. See [migration](WEB_DESKTOP_MIGRATION.md).

`workflow_studio/authoring/` is the host-neutral transactional graph authoring boundary. Browser transport imports it; native transport will use the same versioned commands. See [Web authoring](WEB_AUTHORING.md).
