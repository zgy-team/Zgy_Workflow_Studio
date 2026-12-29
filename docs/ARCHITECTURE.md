# 架构与目录规范

Zgy Workflow Studio 是通用 DCC 制作流程工作台。旧 ABC/Hair Ctrl
独立界面已退出当前分发包，已验证的 Maya 后台算法保留在专门的宿主执行层。

## 项目结构

```text
Zgy_Workflow_Studio/
├── launch_workflow_studio.py       # 独立顺序工作台
├── launch_workflow_graph.py        # 独立节点画布
├── maya_workflow_studio.py         # Maya 原生入口
├── install_workflow_studio.py      # Maya 拖拽工具架入口
├── run_export_job.py               # 可信后台执行 CLI
├── workflow_studio/                # 工作流/模块领域、画布与 Qt 视图
│   ├── model.py, graph.py          # schema 1/2 与版本化实例
│   ├── graph_composite.py          # 类型端口、子图封装和展开
│   ├── compiler.py, graph_compiler.py  # typed branch-local contexts; reference transform
│   ├── process.py, native_run.py   # 工作流顺序调度与实际回执
│   ├── batch/                     # 独立持久队列、编排、Qt 窗口；复用可信后台任务
│   ├── modules/                   # 信任索引及按 DCC/ID/版本独立的声明
│   ├── module_paths.py, storage.py, graph_storage.py
│   ├── editor.py, graph_editor.py  # 顺序与节点工作台
│   ├── module_gallery.py, registry.py, graph_catalog.py
│   └── kit_bootstrap.py, kit_manager.py, resources/
├── export_workbench/               # 不依赖 Qt 的任务契约与执行
│   ├── model.py, runner.py, receipt.py
│   ├── editor_model.py             # 可移植任务草稿、预检、启动参数
│   ├── capture.py, png_verify.py, capture_video.py
│   └── adapters/
│       ├── maya.py, blender.py
│       ├── capture_maya.py, capture_blender.py
│       └── maya_engine/            # Maya 后台算法，非独立插件
│           ├── core.py            # ABC/Hair FBX/CSV 组合管线
│           ├── abc_config.py, abc_selection.py
│           ├── extra_csv.py, reference_swap.py
│           ├── disk_space.py, progress.py
│           └── resume.py, checkpoint_lock.py
├── workflow_studio_blender/        # Blender bpy 原生面板
├── registry/                       # 审核发布的版本化数据模块
├── zgy_ui/                         # 独立维护的 vendored UI Kit
├── tests/                          # 纯契约、Qt、真实宿主合成验收
├── docs/                           # 用户使用、协议与历史验证证据
└── config/workflow_studio/          # 运行时本地配置，不进入 Git
    ├── module_library/             # DCC/模块/版本与原子索引、历史备份
    ├── graph/                      # 独立宿主图草稿
    ├── runs/                       # 执行记录
    └── ui_kit_cache/               # 独立 Kit 缓存
```

## 分层边界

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
