# 图形化工作流

当前有两个入口：`StartNativeStudio.cmd`（独立桌面开发版）或 `python launch_web_studio.py --authoring`（Web 编排）；`python launch_workflow_studio.py` 或 Maya 工具架为现有 Qt 工作台。两者共享工作流核心，但编辑器交互与可用执行能力不完全相同。

## Qt 工作台（原有宿主入口）

1. **模块封装**：将基础命令拖入模块内部画布，连接类型匹配的端口；选择要封装的命令（未选择时封装整个草稿），点击「封装为模块」。模块按 DCC 安装到本地模块库，实例参数保留在草稿，模板不包含私人路径。通过左侧「模块管理 → 打开组合模块内部」可以编辑图式组合，再保存新版本。
2. **工作流编排**：左侧区分基础命令和已封装模块。拖入模块、连接输入输出端口，选择区域也可直接封装为模块。自动排列按拓扑层级调整位置，不改变连接和参数。点击「保存工作流」创建本地可运行快照；同名更新须确认，避免覆盖他人的修改。
3. **快速运行**：选择已保存工作流，预检、立即执行、停止或加入批量队列。未保存的画布编辑不会影响这份运行快照。运行使用原有严格预检、DCC 子进程与回执，不重复执行或覆盖输出。

顺序格式仍可通过「工具 → 打开顺序草稿」或「导入」迁移成独立节点快照；原文件不变。模块草稿、流程草稿以及运行快照分别保存在本地 config 下。当前并非所有规划命令都已实现；不可用命令不能拖入执行。

## Qt 编辑与模块库（早期合同）

Drag an available module from the library onto the canvas, move nodes, connect
an output port by dragging to an input port or by clicking output then input.
Port colors and labels show the artifact type. Select a node to edit its
parameters in the form (path picker, host choice, frame range, object list,
checkbox, numeric and text input). Advanced options are editable through
parameter JSON. Apply or discard edits explicitly before changing or running
the graph. Invalid edits are retained in the local workspace rather than
silently discarded. Delete selected nodes or selected wires with the delete
button; Ctrl-wheel zooms, Fit adjusts the canvas.

The graph shelf reuses the trusted installed module library with real DCC
labels. Install or update a version using the existing Studio Module Center,
then click the graph's refresh-module button. Existing graph instances remain
version-pinned; graph-specific version-upgrade and graph composition UI are
not implemented. Existing self-contained sequential composite modules can be
placed as isolated graph nodes. They retain their immutable definitions and
execute using the existing expansion/receipt contract; graph-level typed
composite ports and reusable subgraphs are future work.

## Runtime semantics and boundaries

Schema 2 contains nodes with stable IDs, parameters and finite bounded
positions; directed edges identify source port and target port. Graph drafts
can have unconnected nodes, but execution requires each required input.
Edge types must match exactly; one producer per input, no self-edge, no
cycle. Optional frame/selection ports are handled from their specific
connected providers, never the last-edited global context. Scene origins
must match across all inputs of a consumer. Identical source file paths on
separate source nodes do not imply the same logical scene origin.

The compiler chooses a deterministic topological order using stable node IDs,
then compiles each branch using its own explicit source/output/selection/frame
inputs and the existing strict job preflight. Output collisions across all
branches, even before any node begins, prevent the full run. Independent
branches currently execute in that deterministic sequence, not in parallel.
A failure, cancellation or unknown receipt stops subsequent tasks; already
verified outputs are retained. Existing safe no-overwrite publication, actual
host execution, source identity and exact receipt semantics remain unchanged.

Available graph operations are source, output, object selection, frame range
and the current Maya or Blender export modules. Unimplemented scene mutation,
Playblast/capture, transcode, organize, independent packaging and other
artifact-consuming nodes remain disabled. Arbitrary asset dependency
processing and parallel scheduling are future work: do not interpret the
typed ports as proof that unsupported executors exist.

Graph and sequential documents use the same compile_workflow execution
entry, including Qt WorkflowProcess and Blender-native NativeWorkflowRun.
Embedded host filters and actual compiler checks prevent other-DCC execution
in host-owned workspaces. Standalone explicitly supports independent source
branches in Maya and Blender. An isolated graph workspace persists under
config/workflow_studio/graph/{maya,blender,standalone}/workspace.json with
atomic writes, local lock, stale-writer detection, pending input text and
executable paths. It does not replace the existing sequential workspace.

## Validation

- Pure model: graph branch isolation, deterministic ordering, incompatible
  ports, missing inputs, duplicate bindings, cycles, mixed-source context,
  cross-DCC rejection, output collisions, schema-1 migration, self-contained
  composites, huge coordinate rejection, workspace compare-and-swap.
- Maya2024 Qt5 and Maya2025 Qt6: actual Qt drop event, output/input port clicks,
  actual mouse node move, edge deletion, invalid graph preflight, typed form
  edits, pending multi-selection retention, save/load/restore, existing Studio
  graph entry. No real interactive Maya main window is opened.
- Actual independent branch execution and geometry reimport:
  Maya2024 + Blender5.2; Maya2025 + Blender5.0. Both Maya ABC branches export
  different selected shapes; Blender ABC and FBX likewise different siblings.
  Re-imported artifacts contain only their intended geometry, original scene
  hashes unchanged, repeat run refused. Four verified real backend processes
  per host-version pair.
- Blender native schema-2 genuine bpy preflight, execution of two real
  child exports with verified receipts and unchanged source hashes on Blender
  5.0 and 5.2. The full visual authoring UI remains Qt companion, not bpy.

## Integrated release validation

The final integrated 1.12.0 code (including license-package changes) ran 254
unit tests three times in each of Maya2024/PySide2 and Maya2025/PySide6.
The final rounded-node/filter canvas passed three interactive Qt smoke runs
per binding. Legacy editor, native host ownership, online module center and
ABC layout smoke tests passed on both binding versions. An independent
four-branch real-host run per Maya/Blender version pair used separate
selection, frame-range and destination branches and reimported each ABC/FBX
to verify only the requested geometry and unchanged source SHA256. Native
Blender graph and previous native sequential workflow smoke tests passed
on both 5.0 and 5.2. These are generated fixtures in isolated host processes,
not a production-scene or interactive native-window acceptance claim.

## 画布操作（当前 Web / Qt）

- 中键按住拖动平移，滚轮以指针为锚点缩放；底部 − / 百分比 / + 调节缩放，适应视图恢复全图。
- 左键拖动节点或在空白处框选；从输出圆点拖到匹配输入圆点松开。不兼容、已占用或会形成环的端口标红，不写入连接；Qt 普通无效释放取消；当前 Web 的拖线到画布空白处打开兼容节点搜索（见下），画布外释放、Esc、失焦取消。
- 选中连线或节点后 Delete 删除；节点和连线的底层数据格式不变。

## 工作流库

「工作流编排」左侧切换工作流库，快速运行也直接展示内置/已保存分类。按宿主过滤 3 个内置工作流（独立工作台可选 6 个）；打开替换草稿前执行保护，追加重映射节点 ID、保留子图内部连线并保持旧节点位置，已保存快照不变。内置资源目录为 workflow_studio/workflows/<DCC>/<ID>/<版本>/manifest.json 与 workflow.json，index.json 固定摘要，不含本机路径。快速运行直接选择内置或已保存工作流，填写本次输入参数；内置无需先保存，已保存工作流的本次覆盖只进入执行副本，不写回原快照。实际使用前核对源场景、输出目录、帧范围、模型/相机；未完成的草稿预检失败。Maya 场景 FBX 全量导出，使用源文件保存的时间范围或指定整数帧范围；不支持混用 Hair 或引用替换参数。拍屏为后台 OGS / Workbench 镜头预览，非交互式 playblast。

### 当前 Web 画布工作空间

- 左侧模块库的加号或双击直接添加：优先在当前可视区寻找靠近中心的无碰撞位置；画布拥挤时选择附近空位并最小平移揭示，原缩放不变。用户在保存途中主动调整视图时，不覆盖其相机。适应全图仍由用户主动触发。
- 鼠标从左侧卡片正文拖到画布：有效空白位置显示轻量节点轮廓，释放后在预览位置创建节点，不自动连线、缩放或重排原图。已有节点、注释等被占用落点不添加；Esc、画布外放开、失焦或切换工作区取消。加号/双击卡片仍自动寻找附近空位。双击空白/右键和端口拖线的节点搜索仍支持独立定位。

参考 [ComfyUI 官方工作流操作](https://docs.comfy.org/get_started/first_generation) 的画布优先交互而不是复制界面：双击空白可选节点、双击节点展开属性，资源和属性支持折叠；顶部集中运行按钮，宿主设置与日志按需展开，节点状态跟随真实执行。

## 画布编辑快捷键

- Ctrl+A：全选节点；F：适应选中节点（未选时适应整张画布）。
- Web 画布聚焦时按 Delete，或点「删除选区」，一次删除当前明确选区（最多128节点）及关联连线；Ctrl+Z 一次恢复。编辑文字、打开搜索、只读子图或正在拖动/保存时不会触发。不会修改源场景、已安装模块或独立注释。
- Ctrl+D：复制选中的节点及选中节点之间的内部连线，参数保留、ID 独立；外部连线需重新连接。复制导出节点时检查输出重名。
- Ctrl+Z / Ctrl+Y（Ctrl+Shift+Z）：撤销、重做画布编辑，支持增删节点与连线、拖动、参数应用和自动排列。一次拖动只占一步，最多记忆 40 步。
- 打开或导入另一工作流会重置编辑历史；不影响已保存工作流、DCC 场景和已输出文件。Web 有效字段编辑按现有草稿自动保存入口处理；无效或未提交输入保留或按界面处理，不把早期 Qt 的显式应用流程当作全部 Web 操作。

## 时间范围与节点属性

- 时间来源选择「使用场景时间范围」时，ABC / FBX / Hair / CSV 等支持跟随场景的命令在执行时读取播放范围：后台读取源文件保存的时间轴，当前场景模式读取当前播放范围。不会把选择时的帧数悄悄写死。
- 「自定义帧范围」显示起始帧、结束帧和包含起止帧的总帧数，支持负帧和单帧；结束帧不得小于起始帧。应用后节点底部显示范围，跟随模式显示场景时间。快速运行使用同一控件，仅改变本次执行副本。
- OBJ 后台必须自定义同一帧；变换采样和镜头预览的后台模式需明确区间；当前场景的 OBJ / 变换采样在未指定时取当前整数帧。属性面板随直接连接的命令提示这些限制，封装模块以实际预检为准。
- 高级宿主参数由对应宿主/格式声明生成中文控件，必填项直接展开，可选项勾选「自定义」才写入覆盖。当前场景模式不使用高级选项，既有值不会自动清除；其他高级 JSON 原值保留。

## 兼容节点搜索与嵌套模块

从任意端口拖向画布空白处释放，搜索面板仅列出相反方向、类型及宿主范围兼容的可执行端口（嵌套模块沿绑定检查实际子端口）。选择后创建节点并连线，同一操作可 Ctrl+Z 撤销；从已连接输入拖出时，原连接直到确认创建后才替换。Esc、外部释放、无效目标或未选择均不改图。候选只保证静态端口匹配，实际运行仍需要预检。

选中子图封装为单个节点后，可添加更多该模块的实例或继续嵌套封装。双击组合节点进入内部只读画布，虚线表示外部端口映射，可查看实际实例参数并继续进入子模块，Esc 或「上一级」返回。
