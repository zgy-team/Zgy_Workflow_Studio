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


### 用配对的 Maya / Blender 场景核对画布 FBX 帧范围

在独立 **Qt 工作台 → 工作流编排** 打开 Maya「场景 FBX」或 Blender「动画 FBX」的图（可直接用对应内置模板），再进 **工具 → 宿主连接**。配对对应 DCC 并读取场景，点 **预览画布 FBX 帧范围**。只使用当前选中、支持场景快照的已配对连接，不能混用两种 DCC。每次重新读取同一连接的场景快照；场景、连接、选择或时间变化时拒绝旧结果，点「读取当前场景」再预览。读请求期间图的节点、连接、参数或复合定义发生变化也要求重新预览；仅移动画布中的节点位置不影响时间语义。

每个 FBX 节点按自己的**实际连线**取时间：未接时间输入或设为场景时间时使用当前宿主播放范围；自定义范围保留原值，超出播放区间会提示，不自动裁剪。显示起止帧、含首尾的总帧数和按当前 FPS 的播放时长（不是导出耗时）。单帧可用，小数、倒序或超出范围不会取整/纠正；Blender 负起始帧仍拒绝，Maya 场景 FBX 仅按现有执行器的整数闭区间静态规则允许负帧，不是对安装的 Maya FBX 插件实际导出的验证。图只允许一个对应宿主场景来源。此操作不会打开源文件、读取输出目录、检查目标存在性或批准执行。仅预览时间参数，不等于整个工作流通过预检。Maya 选中对象 FBX / Hair 节点、顺序工作流、Web/固定 EXE 不提供此入口；Maya 仍不支持此桥的数量报告与对象资格检查。


### 核对画布 Blender FBX / OBJ 导出对象

在独立 Qt 工作台「工作流编排」加载 FBX 或指定帧 OBJ 图，连接到 Blender 后在「工具 → 宿主连接」读取场景并点击 **检查画布导出对象**。按各节点实际连接的精确对象节点核对：显式名称照原值检查，空列表使用完整当前选择（截断则明确拒绝）。结果按节点显示通过数量及失败原因：在当前视图层不存在、不可见、禁止选择、OBJ 非网格。FBX 不限制为网格。最多核对 128 个不同格式/名称组合，总名称 32 KiB。

每次点击都重新到当前宿主读取资格。变化仅在对象可见性等未体现在快照摘要中的状态时，重新检查可得到新结果；若场景摘要变了则清空结果，需重新读取。图的对象参数在读请求中变化时，同样拒绝旧结果。资格只是当时的只读信息，不能证明对象几何、导出路径、时间、输出冲突或完整工作流就绪，不能当成执行许可。未开启物体模式时不检查。不会读取文件、修改场景、切换选择或导出；Web、Maya、旧 Blender 配对端不提供此按钮能力。新版工作台支持旧宿主快照或数量报告，新版 Blender 新增能力后旧工作台可能要求两端同步更新重新配对。


### 独立宿主只读查看器（开发者主动启动）

除现有 Qt 工作台外，开发源码新增独立**控制台 + 只读结果窗口**。它不依赖 Qt，也不需要自建服务器；这是开发入口，不是固定 EXE 已经支持的功能。

**单窗口本机控制面板（可选源码开发版，不需要独立 EXE）**

```powershell
launchers\windows\StartHostViewCompanion.cmd panel
```

Linux 等具备桌面及已安装 Python Tk 的环境可直接使用
`python -I -B tools/host_view_native_panel.py`。不安装依赖、不联网获取资源，
不启动 WebView2、不改变常规工作台、发布 EXE 或原 TTY 入口。这是独立
开发控制面板，不是最终 UI Kit 设计。

在 Maya / Blender 内开启本机连接器，选择连接目标，把配对码手动输入或
粘贴到掩码输入框，点击「连接」。提交立即清空输入，不主动读取或写入剪贴板、
不将配对码写入日志/参数/环境/配置。每次重新配对（含失败）先撤销旧读取与
本地连接。用「读取场景」确认最新数据；Blender 支持数量报告及**当前选择**
FBX/OBJ 资格检查（不导出）。过期/错误清空旧结果，清空操作也撤销当前
读取凭据；「断开」只清除本地连接，不会停止宿主程序或其连接器。
只显示已核对的固定脱敏字段，不显示路径、对象名或凭据，不自动重连。
关闭窗口先禁用操作并清除输入/结果，等待唯一 owner 工作线程完成实际在途
读取并断开、确认完成后才退出；未确认则保留窗口并明示状态，不强制结束。
缺少 Tk / 桌面直接报错，不自动下载安装，也不需要提前执行 build。

**Windows 原生结果窗口（保留既有终端开发入口）**

从仓库根目录双击或运行 `launchers/windows/StartHostViewCompanion.cmd`，默认仅检查本地构建状态，交互检查会保留提示直到按 Enter。也可在 terminal 中显式调用：

```powershell
launchers\windows\StartHostViewCompanion.cmd check
launchers\windows\StartHostViewCompanion.cmd build
launchers\windows\StartHostViewCompanion.cmd run
```

- `check`：只读，核对本地独立查看器 EXE 的 PE 架构、源输入摘要、构建记录和二进制摘要；不启动或安装依赖。
- `build`：显式执行锁定离线 Cargo build（`--locked --offline`）。必须先由你本人准备本机 Python（建议 3.12）、Rust MSVC、C++ Build Tools 以及锁定依赖缓存。若缓存缺失，可在确认联网后手动运行 `cargo fetch --locked --manifest-path desktop/native/Cargo.toml`；本启动器不会下载/安装或自动构建。产物始终是 `desktop/native/target/release/examples/host-view-companion.exe`，不替换固定 Studio EXE。仅编译成功且 Cargo 证明固定产物才写入本地验证记录；记录是本机源码/产物新鲜度保护，不是数字签名。
- `run`：只使用已核验的独立产物；缺失或陈旧则提示显式 build，不自动下载、编译或覆盖。可创建带 `run` 参数的快捷方式一键打开。build/run 共享 Windows 文件独占锁，发生并行时明确拒绝，进程退出自动释锁；不会删除其他进程的活锁。

**Linux / 浏览器开发窗口**（Windows 亦可选择）：建议使用 Python 3.12，在有桌面环境且安装 Playwright / Chromium 的 Python 环境执行：

```bash
python -m pip install playwright
python -m playwright install chromium
python tools/launch_host_view_companion.py --browser
```

1. 在本机 Blender / Maya 端显式开启只读连接，复制配对码。
2. 在可信终端按 `c`，选择 `blender` 或 `maya`，配对码以隐藏输入输入（不是命令参数）。输入必须是真实交互终端，不支持非交互 stdin 代输和可能回显的 fallback。Windows 使用可取消的 UTF-16 ConsoleInput（关闭终端回显、结束时恢复原模式），POSIX 使用可取消的 canonical TTY 隐藏输入。终端只接受固定动作。
3. `r` 读取并显示当前帧、播放范围/FPS、选择数量及保存状态；Blender 支持 `i` 数量报告、`f`/ `o` 精确对象资格核对。选择 `s` 使用完整当前选择（截断拒绝），或 `e` 逐行输入精确对象名称；窗口仅显示序号和资格状态，名称不会进入查看器。
4. 结果窗口无远程控制输入。每次新查询先清除旧数据，读取凭据约 30 秒自动失效并清空结果，场景变化/断开/错误必须重新读取。关闭输出窗口会撤销持有的本地配对，并取消当前等待中的菜单、隐藏配对码或对象名称输入；不用补按回车。未输入完成的内容不会发送给宿主。
5. `d` 断开本机连接，`q`（或终端 EOF/Ctrl+C）正常清屏并关闭；实际原生窗口 X 以独立私有关闭通知 + 自有查看器退出/EOF 校验确认，异常导航、协议或进程失败不是正常关闭。窗口没有公开 API、场景执行、导出、路径操作或自动持久化凭据。

开发版原生窗口使用独立 source-built Tauri example 和独立本地 assets，无 HTTP/IPC 控制路由；浏览器版在实际 Chromium 里加载固定同款只读静态视图，无网络请求。两者均通过私有有界 stdin/stdout 只接收已验证的安全视图（无路径、对象名、配对码或私有 receipt），控制权保留在可信 owner/终端。Linux 实际 Blender/Chromium 已验证该控制器和结果窗口，隐藏输入以真实 POSIX PTY 验证；Windows 0.1.72 source-native 入口已通过真实 WebView2 + 合成 DCC 验收；本轮独立一键脚本、版本绑定和终端取消/原生 X 的新增 Windows CI 待确认。合成宿主不能代替实际 Windows Blender/Maya，也不是已接入发布 EXE。
