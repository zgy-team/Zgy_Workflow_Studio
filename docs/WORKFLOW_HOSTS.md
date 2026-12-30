# Workflow Studio host entry points

## Standalone
Run `python launch_workflow_studio.py` in an environment with PySide2 or
PySide6. This entry owns the event loop and permits explicit Maya and Blender
tasks. The single window offers graph authoring, module workshop and quick-run. Ordered drafts remain available under Tools; switching does not overwrite drafts or saved workflow snapshots. Select a trusted host executable; no automatically launched projects.

## Maya
From Maya's Python Script Editor, after adding the extracted Studio root to
the Python path:

```python
import maya_workflow_studio
maya_workflow_studio.show()
```

The entry obtains Maya's actual main window from MQtUtil and wraps it with the
matching shiboken binding. It uses the host's existing QApplication/event loop,
opens one modeless child window, and closes/reopens without replacing Maya's
application. Embedded workflows may execute only Maya modules. The standalone
window is the cross-DCC entry. The previous standalone ABC/Hair Ctrl Exporter remains available only in its historical releases. The current package uses the Studio UI and the relocated headless Maya engine. Interactive main-window behavior is still pending real Maya GUI
verification; Qt5 Maya2024 and Qt6 Maya2025 offscreen existing-app, modeless
parent, singleton, reopen and cross-host rejection are tested.

## Maya · 开发代码热重载

先停止当前任务和批量队列，关闭工作台；在**原安装目录**更新源码，保留 config。UI Kit 版本和激活路径未改变时，将 `reload_workflow_studio.py` 拖进 Maya，可安全重新加载工作台核心并打开窗口。

这个开发入口检查源码、拒绝运行中的任务及未关闭的旧窗口，只重载本项目 Python 模块，不重载 Qt/UI Kit、不修改场景。换目录、激活了不同 UI Kit 或无法确认窗口已释放时必须重启 Maya。已成功重启进入新版在线缓存后，不要求该版本与内置回退包一致；继续同目录代码热重载即可。如 Maya 缓存了旧重载脚本，在 Python Script Editor 中执行：

```python
import importlib
import reload_workflow_studio
importlib.reload(reload_workflow_studio).reload_in_maya()
```

不要重载 PySide 或 zgy_ui 本身。

## Blender
Blender uses its native bpy UI, not PySide. Build the small addon ZIP from the
extracted Studio tree:

```sh
python tools/build_blender_addon.py Zgy_Workflow_Studio_Blender_Addon.zip
```

Install this ZIP from Blender's add-on preferences (install from disk),
enable Zgy Workflow Studio, and set the trusted extracted Studio root in its
preferences. The ZIP intentionally contains only the native add-on, not a
copy of the core or private configuration. The current workflow JSON is chosen
in 3D View > N sidebar > Zgy Workflow. Preferences may remember the trusted
root and workflow path through Blender's normal save-preferences mechanism;
the add-on does not silently write user preferences or modify scenes.

Preview and Run are explicit user actions. Workflows containing Maya source
or Maya modules, including those inside a composite, are rejected. The panel
shows preflight task/output count, status, execution progress and a button to
open the local ledger/log folder. It uses the trusted installed core to plan,
then a Qt-free subprocess controller that periodically polls a single active
background Blender worker. The private request, environment, output collision,
source identity, exact run receipt and nonempty output checks are retained.
Cancellation stops the current child and later tasks; completed verified
outputs are left intact. Unregister shuts down active work and unregisters
its timer. Existing user scenes remain loaded and untouched.

The native Blender panel runs saved workflows and explicitly checks/installs Blender and Common catalog versions. Authoring and upgrading individual saved workflow instances belong to standalone Studio. It is not a
native Blender graph editor. Tested with real Blender 5.0 and 5.2 background
processes through the Blender add-on enable/disable operators, plus standalone
direct register/unregister, preflight, native run, two actual background
exports with verified receipts, repeated-run output collision, cross-DCC
reject, cancellation with later step skipped, no changes to source SHA256.
Interactive viewport visual testing remains pending. Blender 4.x is declared
as an intended compatibility floor, not verified here.

## Build and data boundaries

The core, native addon and Qt editor share the local versioned module model.
Changes to the trusted core location require restart; a previously loaded
different core is rejected rather than imported over it. No arbitrary downloaded
script is executed. The Blender add-on runs pure model/compiler + trusted
native executor. Run ledgers and background logs stay under the local
Studio configuration `config/workflow_studio/native_runs/`. The native runner records its own ledger and does not read or modify the original Maya exporter configuration. No network/startup check is triggered by the host entry. The native catalog controls use a background thread and accept only Blender/Common entries.

## 独立工作台的本机只读连接

[连接面板实拍（Qt 过渡客户端）](host-bridge-monitor.png)

1. Maya：将根目录的 `maya_studio_bridge.py` 拖进正在运行的 Maya；复制轻量窗口里的配对码。Blender：重新构建并安装本版 Add-on ZIP，在 N 侧栏「Studio 本机连接」启用连接、点击复制配对码。
2. 独立运行 `python launch_workflow_studio.py`，打开「工具 → 宿主连接」，粘贴配对码。可逐一添加 Maya / Blender，同时保留多宿主会话。选中宿主并点击读取当前场景。如果连接的 Blender 已明确提供场景检查能力，点击「检查当前场景」可读取同一已核对场景的网格、相机、骨架及外部库数量；场景状态变化时会清空旧结果，需要显式重新读取。Maya 尚只提供快照；不支持时按钮不可用。新版 Blender 连接器和新版工作台请配套更新，旧工作台可能拒绝新增能力的配对。
3. 不需要图形客户端时，`python tools/inspect_host_bridge.py` 可从不回显的配对输入读取一次快照；加 `--report` 可显式请求支持的当前场景检查，不支持时明确失败；不把配对码放进命令行或日志。
4. 在宿主中显式停止连接，或关闭 Maya 连接小窗口；在独立端断开只清除客户端会话，不自行关闭 DCC。Maya 热重载前先停止本机连接，以免旧原生回调遗留。

目前只读，场景检查只统计当前场景对象，不写场景或输出文件；不支持在线生成、修改或保存当前场景。工作流后台执行与宿主内原有当前场景模式保持不变。


### 用当前 Blender 场景核对画布 FBX 帧范围

在独立 **Qt 工作台 → 工作流编排** 打开含 Blender 动画 FBX 节点的图（可直接用内置「选中对象导出 FBX」），再进 **工具 → 宿主连接**。配对 Blender 并读取场景，点 **预览画布 FBX 帧范围**。它重新读取同一连接的场景快照；场景、选择或时间已变化时会拒绝旧结果，点「读取当前场景」再预览即可。

每个 FBX 节点按自己的**实际连线**取时间：未接时间输入或设为场景时间时使用当前 Blender 播放范围；自定义范围保留原值，超出播放区间会提示，不自动裁剪。显示起止帧、含首尾的总帧数和按当前 FPS 的播放时长（不是导出耗时）。单帧可用；负起始帧、倒序或超出范围不会取整/纠正。图只允许一个 Blender 场景来源。此操作不会打开源文件、读取输出目录、检查目标存在性或批准执行。仅预览时间参数，不等于整个工作流通过预检。顺序工作流、Maya 连接、Web/固定 EXE 目前不提供此入口。


### 核对画布 Blender FBX / OBJ 导出对象

在独立 Qt 工作台「工作流编排」加载 FBX 或指定帧 OBJ 图，连接到 Blender 后在「工具 → 宿主连接」读取场景并点击 **检查画布导出对象**。按各节点实际连接的精确对象节点核对：显式名称照原值检查，空列表使用完整当前选择（截断则明确拒绝）。结果按节点显示通过数量及失败原因：在当前视图层不存在、不可见、禁止选择、OBJ 非网格。FBX 不限制为网格。最多核对 128 个不同格式/名称组合，总名称 32 KiB。

每次点击都重新到当前宿主读取资格。变化仅在对象可见性等未体现在快照摘要中的状态时，重新检查可得到新结果；若场景摘要变了则清空结果，需重新读取。图的对象参数在读请求中变化时，同样拒绝旧结果。资格只是当时的只读信息，不能证明对象几何、导出路径、时间、输出冲突或完整工作流就绪，不能当成执行许可。未开启物体模式时不检查。不会读取文件、修改场景、切换选择或导出；Web、Maya、旧 Blender 配对端不提供此按钮能力。新版工作台支持旧宿主快照或数量报告，新版 Blender 新增能力后旧工作台可能要求两端同步更新重新配对。
