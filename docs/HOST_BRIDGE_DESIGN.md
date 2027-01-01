
# 独立工作台与 DCC 宿主连接设计

> 当前已实现 B0/B1 的只读连接切片：独立 Qt 过渡客户端可配对 Maya / Blender、读取当前场景与选择和时间信息；在线执行、场景写入、完整 Tauri 桌面端仍未实现。现有后台及宿主内当前场景执行保持不变。

## 产品形态

一个独立工作台负责画布、工作流、模块库、设置、队列和运行记录。Maya 与 Blender 中只保留轻量连接器、连接状态及必要的宿主确认界面，不重复建设完整工作台。关闭连接器不影响普通 DCC 使用；DCC 未打开时仍能运行已保存场景的独立后台任务。

主界面与 Python/PySide 分离：后续 Web 桌面前端（例如 Vue + Tauri）使用统一设计系统的 Web 组件；现有 Qt 编辑器是过渡客户端及真实宿主验收工具。UI Kit 不承担任务调度、模块加载或执行权限。

    独立桌面客户端 / Qt 过渡客户端
                   |
         工作流核心（纯数据、类型图、编译与预检）
                   |
          本机受控连接服务 / 后台任务调度
           /                           \
     Maya 轻量连接器                Blender 轻量连接器
       原生主线程操作                  原生主线程操作

## 共享底层和数据

- 工作流继续使用固定 schema 1/2；模块版本和 SHA256 保持不变。子图实例参数投影、端口兼容候选、编译及预检由纯 Python 提供，前端不是第二套解释器。
- 按宿主注册命令与能力（Maya / Blender / Common），不通过用户输入动态加载 Python、Shell 或宿主脚本。
- 当前场景与后台执行明确区分；当前场景使用已连接宿主的精确绑定，不能隐式打开或保存场景。后台使用既有任务/回执路径，不要求宿主 GUI 在线。
- 统一配置负责宿主路径、默认运行策略、输出位置模板、UI 偏好等。连接凭据、运行记录、模块库和草稿分别持久化，禁止把本机凭据或场景私有参数带入分享模板。

## 本机连接协议

初版只允许同一台计算机、同一用户发起的显式连接：优先使用带同用户权限的本地 IPC（Windows 命名管道、macOS/Linux Unix socket），如果使用环回传输则限定本机地址，并使用独立会话认证。连接器由用户主动启用；不监听局域网，不自动暴露 DCC 服务，不扩展为远程脚本执行器。多设备开发不等于允许远程控制其他机器，跨设备连接需独立设计和验证。

握手返回协议版本、宿主类型、DCC 版本、连接会话标识、支持的命令和当前场景上下文。重启或重新连接生成新的会话标识，旧的待执行请求不能误投到新会话。场景上下文包含宿主实例与场景标识、是否已保存/有修改、时间范围、选择摘要；必要时在实际运行前重新核对。具体命令由固定的能力表决定，不发送和执行自由形式 Python 代码。

任务消息为有版本、长度限制和类型校验的结构化数据，使用明确的 request_id、session_id、scene_binding 与 plan_digest。宿主再次验证所请求的命令、场景、输入端口、输出路径、冲突与权限，拒绝超出能力的请求。对于实际修改场景的动作，提供单独的可见确认及宿主支持的撤销事务；不可逆操作不混入普通导出/查询。

网络/IPC 回调只接收与校验消息，不直接调用 Maya/Blender API。连接器将受控操作排入宿主主线程（Maya 受控 deferred 执行，Blender 受控 timer/主线程调度）；避免 GUI 被 I/O、批处理或日志阻塞，读取/写入分别使用明确的并发规则。一场景同一时间仅允许一个修改/导出执行事务。

任务状态明确区分待受理、已受理、运行中、成功、失败、已取消和结果不明；回执绑定请求、宿主会话和计划摘要。重复申请不得重复操作；断线后核对回执，不自动重发未知结果。取消须有明确边界、已完成产物与未知状态保留，任何部分完成仍需报告。安全日志不记录会话凭据和私有场景正文。

## 当前只读协议（v1）

[独立客户端与数据契约](BRIDGE_PROTOCOL.md)。

连接器仅监听 127.0.0.1 的随机端口，生成一次启用期间有效的高熵配对码，由用户主动复制至自己的客户端；不落盘、不在日志中输出。每次连接采用随机挑战和 HMAC-SHA256 对限长 JSON 请求与回执认证，连接地址永远固定本机。基础切片提供 hello、ping 和 scene.snapshot 三种白名单操作；B2 首个 Blender 子能力额外提供固定 scene.report 数量检查和 scene.target-check 精确 FBX / OBJ 对象资格检查，拒绝其他操作、未知字段、错误协议版本、过期会话、重复请求 ID；不会接收工作流执行、文件修改、Shell 或任意代码。配对码需要保密；停止连接或重新启用生成新身份。

握手返回固定 capability 和 host/endpoint/session 身份；同一宿主重新配对会替换旧桌面会话，多宿主分别保持独立连接。快照包括场景 ID、文件路径、模式、是否修改、精确有界选择、当前帧、播放区间和帧率。新建/打开或切换实际场景生成新场景 ID；连接丢失或宿主主线程超时明确报告不可用，不伪装为最新数据。运行中的 Maya 主线程通过 [MTimerMessage 闲置计时回调](https://help.autodesk.com/cloudhelp/2026/JPN/MAYA-API-REF/py_ref/class_open_maya_1_1_m_timer_message.html) 驱动读取队列；Blender 使用 [bpy.app.timers](https://docs.blender.org/api/5.0/bpy.app.timers.html)，网络线程不调用 SDK。停止连接会取消队列、关闭本机监听并清理注册回调。

接口与 transport 无 Qt/DCC 依赖，独立 GUI 当前通过 ConnectionHub 使用同一客户端；未来 Web/Tauri 桥请继续用核心接口，不暴露原始传输认证数据给不可信页面。当前不支持跨设备通信。Blender 的已配对场景数量报告及固定 FBX / OBJ 对象资格检查、Maya 场景 FBX 与 Blender 动画 FBX 的画布帧范围预览是 B2 的有限只读切片，并不执行工作流。Maya 时间预览沿用已有场景快照能力，不增加 Maya 对象检查、报告或导出权限；负帧仅依据现有执行器的静态整数规则，不代表实际 Maya FBX 插件验证。完整执行请求/plan_digest、宿主写入许可、持久回执和事务在 B2 阶段独立实现，不用只读协议冒充。

## 实施顺序与验收

| 阶段 | 交付 | 验收 |
| --- | --- | --- |
| B0 纯核心协议 | 已实现只读握手、能力表、会话/场景绑定、请求与响应；执行回执待 B2 | 版本不兼容、重复 ID、断线重启、非法字段、宿主不匹配、场景切换均拒绝或保留明确状态 |
| B1 只读在线宿主 | 已实现 Maya / Blender 轻量连接器与独立 Qt 连接面板；批处理隔离实机 SDK/桥接验证，交互窗口待用户验收 | 两个 DCC 同时开启且可选择；断开/重连、关闭 DCC、不影响现有场景，不允许任意脚本 |
| B2 当前场景执行 | 首个 Blender 本机只读数量报告已接入；ABC/FBX/OBJ 执行与产物仍待逐步独立授权 | 真实 DCC 合成场景运行、产物回读、场景与已有输出保护、重复/中断回执核对 |
| B3 通用制作命令 | 按宿主追加场景处理和更多基础命令；有明确场景修改确认、撤销和类型化产物后处理 | 每个能力有真实宿主和数据回归；跨节点产物按确切身份传递，不以任意脚本填空 |
| B4 Web 独立客户端 | 统一工作台 UI、可视化节点和查询/执行接口；Python 核心独立运行 | Web 和 Qt 对同一工作流产生相同编译计划，Maya/Blender 无需加载完整 PySide 工作台 |

各阶段均先在隔离临时配置及合成文件中验收，不触碰正式场景。新的命令、版本和公共模块遵守既有模块标准。只读连接通过之前不开放宿主修改；当前场景执行真实回读通过之前不宣称在线桥接可用。


### 可信桌面 owner 隔离验证（尚未接入原生生产启动）

独立桌面工作台下一步需让受信 launcher 自己持有配对凭据、Pipe 和窗口身份，不允许 Web 读取配对码、任意发起网络调用或成为授权方。当前先实现可复用的单窗口 `runtime/bridge/owner.py::HostViewOwner`：**只接受可信宿主已有的私有、串行 transport**，并非浏览器鉴权协议。每个 owner 固定 nonce/window，逐次使用独立请求 ID，精确 schema 白名单 pair/read/report/check/disconnect；配对和绑定仅由 trusted owner 发起。配对码仅显式输入私有通道，不进入日志/argv/env/资源。读取返回 30 秒内有效的私有 receipt，绑定当前连接、endpoint 和精确快照摘要。重新读取、配对、断开、过期、失去会话/错配均不沿用旧 receipt；同一 endpoint 被另一 window 配对后旧会话不能继续读取。场景变化由现有 Blender 主线程前后核对，摘要不代表完整场景修改版本。这里没有新增 DCC 协议能力、写入入口、公共 HTTP 或 renderer RPC。

只有固定投影字段可交给 Web：宿主类型、播放范围/FPS/当前帧、是否保存和修改/选择数量、Blender 数量报告、FBX/OBJ 对象资格序号与固定状态；不投影路径、名称、凭据、owner/window/scene/endpoint ID 或私有 receipt。隔离测试 `tests/bridge_owner_fixture.py` 通过私有 stdin/stdout 和真实配对 Blender 读事件，`tests/bridge_owner_native_web_smoke.py` 中可信测试 driver 仅将真实回执的 view 字段送入无网络/无控制入口的 `tests/bridge_owner_web_view.html` Chromium 结果视图。Web 不能自己授权、枚举或向 owner 请求；不是实际生产 Tauri/WebView2 IPC。Maya 在现有只读快照能力之外依然不具检查资格。

此小切片仅确认实际宿主读回执与最小安全结果视图链路。生产 P3、固定 EXE、普通 Web dist/HTTP 均不接入。后续必须在真实 native owner 授权窗口、受信输入、生命周期和断开保护下验证，才可作为用户正式功能。


### 原生 Windows WebView2 输出窗口隔离试验（下一阶段）

另设 `host-view-fixture` Cargo example（必须显式启用同名 feature），使用独立 `host_view_fixture/tauri.conf.json`，无普通 main 窗口、全局 Tauri 对象或 renderer invoke handler；不改嵌入 Web dist、正常 launcher/P3 或固定 EXE。独立 Windows CI 从一次性归档启动、有专用 marker 与 venv，真实原生 Window / WebView2 的页面仅由同机 synthetic host 提供固定 GET / 静态验证页，其余路径拒绝，没有动态 HTTP 方法、凭据、场景数据或 RPC；CSP 禁网络、新窗口/非白名单导航拒绝。Windows synthetic host 是真实认证环回协议与固定合成数据，不是实际 Blender/Maya SDK；另有前阶段 Linux 真 Blender + Chromium 试验供区分。

Rust parent 持有同一 archive 下固定 host child 和两个独立 Python 私有 owner child 的 stdin/stdout，显式配对数据不出私有 Pipe/memory。严格有界回执、nonce/window/request id、操作→view类型、receipt存在性和错误形状、固定投影字段及目标顺序核对；WebView 调用仅序列化已验证 view，绝不交付原始 reply、配对码、receipt、身份或本机路径/对象名称。窗口仅接受当前 owner 最新回执一次并有绝对有效期，重配时旧会话不再读取；真实 WebView2 DOM 通过 Tauri WebView `eval_with_callback` 检查固定输出文字，仅用于测试观测，不用其申请宿主权限或执行。错窗、旧回执、场景过期及断开明确拒绝；错误回执清空旧 DOM，刷新后必须重新读取。初始精确文档就绪后，后续 reload / 非白名单同源路径导航尝试均令输出窗口退役，不能继续投影。实际三子进程全都从 EOF 正常退出才标记成功（异常只清理自有 child）。这是隔离原生试验，不代表正式 EXE 已具备 host-view 功能；无真正 DCC 执行、路径操作或正式发布。


### 原生 host-view 隔离试验清退回归

0.1.70 的真实 Windows WebView2 隔离例程已编译且类型合同通过，实际运行在子进程 EOF 回收门禁失败；当时通用错误没有指出具体子进程，因此**尚不能认定 Windows 根因**。本机独立复现旧隔离静态页的确定性缺陷：半 HTTP 头连接保持打开，送私有 stdin EOF 后单线程 HTTPServer 阻塞在请求读取，8 秒内 synthetic host 未退出；只关闭该测试连接后退出 0。该现象与 Windows 浏览器预连接下的失败相符。

修复仅限隔离测试页服务：限定并行客户端数量，每连接 1 秒读超时，接受线程退出后显式 shutdown 当前已接受客户端并 join 非 daemon 请求线程；正常 EOF 还核对读 stdin 线程完成。空连接与半请求回归保持 TCP 客户端在整个 8 秒清退门禁内打开，并验证另一静态请求仍可响应、原 synthetic host 实际 exit 0（非强制终止）。真实 Windows CI 的 native fixture 在两个实际 view 保留期间主动加空连接/半请求，保持到 owned host 退出；三种 child 仍分别在原固定 8 秒内正常 EOF 退出。Rust 角色化收尾日志只报告固定角色 owner A / owner B / synthetic host、进程退出和 stdout EOF 状态，不输出任何凭据或回执内容。每个 child 必须既 exit 0、又实际 stdout 干净 EOF、无额外帧且读取线程 join；强制清理仅允许失败路径，不作为通过依据。既有 Python 解释器/venv 启动方式保持，未假定 Windows redirector 是根因。真实 Windows 修复效果待 CI 核验，正常 launcher/P3/固定 EXE/生产 HTTP 无变化。


### 源码开发者主动 host-view companion

隔离证据之后，新增实际 user-opt-in 控制台 owner。可信终端的有限动作连接、读取、报告、FBX/OBJ 目标资格、断开、退出由 `HostViewOwner` 处理，真实交互 TTY 隐藏输入，非TTY及可能 echo 的 fallback 拒绝。当前完整选择的资格核对通过 private owner 固定 `check_selected` 动作从已绑定 snapshot 取得，仅传给原有固定 native DCC 核对协议；截断/空/上限拒绝，无新网络操作。每次查询清旧视图、30s 私有摘要绑定过期由 watcher 清屏，viewer 关闭后 owner 及时撤销配对，控制台等待输入时按回车或 q 结束。

独立输出进程仅收固定 redacted `view`、清空及 EOF；私有 nonce/window 和连续 sequence 绑定同一个输出会话，永不交付原始 receipt/code/path/对象名/owner reply 或任意命令。Windows source-built native companion 使用独立 asset config（无普通 main/global Tauri/invoke），固定 app origin/index、首次就绪后的导航/重载令窗口退役；Chromium developer viewer 使用真实浏览器固定静态文档，禁网络与 renderer 请求。实际 DOM 全安全行逐项核对才 ack，错误或失效清空；正常 EOF 后清屏、独立 viewer 正常 exit0/reader关闭。无生产 P3、固定 EXE 或普通 Web dist 改动。详见[开发者启动操作](WORKFLOW_HOSTS.md#独立宿主只读查看器开发者主动启动)。


### 独立 companion 一键启动及可取消可信终端

Windows 新独立 `StartHostViewCompanion.cmd check|build|run`，默认交互仅检查/说明（非自动构建）；显式 build 使用已安装 MSVC Rust 工具链及 locked/offline Cargo，在固定 example 输出位置通过 Cargo compiler-artifact 记录、PE 头与架构和源码/二进制摘要建立本地 freshness stamp。它不是签名和远端发布校验。check/run 不创建解释器、不下载安装、不替换固定 EXE，build/run 使用固定 Windows 独占锁，避免本项目另一次构建替换运行中的产物。直接 native 控制台入口亦在锁内校验构建；browser 模式保持独立。

原生/Chromium 私有查看器 Hello/Ready 及每个固定 projection 都精确核对当前 core/compiled version、nonce/window 和连续序号，旧无版本或错版本一律拒绝，不改变宿主 Bridge、普通P3或fixture协议。可信终端输入改为可取消 Win32 ConsoleInput 或 POSIX canonical select，隐藏配对输入不 echo、不 fallback，恢复模式/丢弃取消时未完成输入。watcher 撤销 owner 后发停信号，所有终端 prompts 可及时退出，不需要用户额外回车。正常 q/EOF 仍要求 viewer 清屏、退出0、私有 close ack、stdout EOF/reader回收；实际原生 OS CloseRequested 事件只能从自己窗口发独立私有 user-closed notice，匹配 scope/version + exit4 + EOF/reader回收后确认为预期窗口关闭。异常导航、崩溃、错scope/私有协议失败仍报失败，不能把强杀或未确认EOF当成功。Chromium 仅在实际 page-close 且浏览器连接仍在时发物理页面关闭通知，歧义断连按异常处理。Windows 新CI从同一独立 archive 显式离线build/check、拒非TTY run，并真实 WebView2 + synthetic host验证实际 owned HWND 的 X 关闭、配对撤销、输入停信号与子进程退出；真实 DCC/Windows TTY 实机边界分别报告。


### 单窗口可信本机控制面板（可选开发入口）

新增独立 Python/Tk 面板仅消费既有 `HostViewOwner` 白名单与脱敏
`validate_view`，无需前端、Tauri、Pipe 或额外 SDK。明确选择 Maya /
Blender、隐藏输入本机配对码，连接、读取、报告、当前选择 FBX/OBJ 资格、
清空、断开均通过单个私有 owner 工作线程串行执行。UI 仅显示已验证视图；
不会将私有 receipt、原始路径、对象名或配对信息交给结果区。每次新读取/
显式重配先清旧结果，过期/错误须重新读取，清空同时失效私有读取。
关闭时不再接纳操作、不发布未确认结果、清空输入和展示，实际 owner
断开且工作线程结束才关闭；异常未确认状态保留可见窗口。旧控制台/
WebView2 入口、普通 P3/HTTP、正式固定 EXE 不变。此开发面板无在线执行、
路径操作或其他网络能力，不是最终 UI Kit 外观。参见 [源码启动方式](WORKFLOW_HOSTS.md)。
