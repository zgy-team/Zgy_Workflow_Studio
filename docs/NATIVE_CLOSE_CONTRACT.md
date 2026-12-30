# 原生关闭屏障：未接入的合同基座

状态：**仅代码合同、可信 Web 状态前置分类和隔离测试**。当前 Tauri 普通启动仍使用 P3，尚未调用 P4 关闭协商，Web 入口
也没有注册关闭接口；不能声称已经保护 Windows CloseRequested、Alt-F4、原生
退出或强制结束。默认 B 是内存手势 FIFO，C 仍是显式本机 Web 试验，原生 C
未开启。没有修改 EXE、Tauri capability、项目启动握手或现有 beforeunload。

## 两个独立合同

- `workflow_studio.authoring.native_close.NativeCloseGate`：每个未来可信 sidecar
  一份 admission gate。所有 authoring/resource 请求必须从 `activity()` 进入并在
  请求处理结束时退出；活动请求非零时，`prepare` 拒绝。空闲时在 admission
  锁内调用私有 `GraphAuthoring.verify_close_checkpoint`，仅接受已知工作区和
  当前准确的 stored/new revision，在 graph 锁下固定读取快照。没有图写入、自动
  日志清理、恢复或重播。成功后原 sidecar 不再接受新请求，只有相同关闭身份
  的只读 status 或精确 cancel 能确认/释放。
- `desktop/web/src/nativeCloseBarrier.js`：纯关闭意图控制器，不读取 DOM、
  不调用窗口销毁、网络或通用 IPC。未来可信页面须提供严格状态
  `{workspace,revision,mode,pending,undurable,active,busy,drafts,unknown,fault}`。
  active、普通 busy、未提交表单/注释/封装、未知或故障先阻止关闭，不能当作
  已保存。安全情形先冻结新输入，再对既有 actor 做有界 drain（空闲时立即完成）。
  C 即便 pending 为零也须等 actor 的最后日志 close 完成；B 所有剩余意图
  都是未持久化。读回同一工作区且 pending/undurable 为零、无阻塞状态，
  才允许调用 sidecar prepare。关闭检查期间不得切换工作区或发新 edit。

关闭身份固定为 `{closeId,workspace,revision}`；closeId 为当前 trusted native
window attempt 生成的唯一 32 位小写 hex，revision 仍为既有精确 CAS token。
回复严格为 `{api:1,closeId,workspace,revision,status}`。每轮只允许一次
prepare；丢回执只读 status，不重发 prepare 或任何图写入。精确 sealed
才表示本 sidecar 已接纳的操作结束、指定 checkpoint 经核对、入场已冻结，
不代表其他窗口/其他进程不能修改同一个工程路径。

取消必须精确命中本轮身份。即使 prepare 还没到达 sidecar，也先退休该
nonce 再回复 released，防止过期 prepare 后来重封工作台。只有精确 released
（或未发任何 prepare）才允许页面恢复编辑；not-sealed 不是安全的取消确认。
未知/超时保留窗口与冻结状态供重新核对，不静默强退、不自动重发写入。已退休
身份上限 128，不自动淘汰使迟到请求复活。纯控制器在 drain 与各网络阶段
分别设有界超时；未来 Native challenge 的整个期限应涵盖这些阶段，并明确
区分“正常完成”、“仍需等待”和“取消未确认”。

## 可信 Web 编辑入场（私有合同）

前端 ordinary 与既有手势 actor 的 drain transport 分离。可信关闭状态读取
真实工作区/修订、队列 pending/未耐久、活动拖动/连线/注释/键盘、普通请求
in-flight、输入草稿、资源后台状态及错误标记。冻结会同步拦截新的普通写入、
读取及手势/UI 操作，但已接纳 actor 继续精确核对自己的提交。普通旧 API
缺失精确每操作收据，失败或坏 ACK 保守记为 unknown；无关 load 不消除该事实，
丢回执保留注释草稿与参数 buffer，不自动重播。资源运行证据不以客户端
请求序号推断服务端受理顺序；只有无其他在途、较晚发起的显式 status
准确报告终态才清旧 running。执行模式暂保守阻止未来关闭，不声称已经读取
真实任务状态。unknown 目前仅用于未接入的关闭分类，不导致正常编辑锁死。

隔离真实浏览器由测试脚本临时 Vite transform 在独立目录暴露该上下文供
B/C 测试；生产 Vue 源码、正常 dist、Tauri capability 不包含此测试入口。
未新增常态提示或 beforeunload 保护范围（仍只针对原手势待确认/异常）。
未来还需实际可信 challenge/sidecar、普通请求精确恢复与用户恢复入口。

## 资源后台任务入场（私有合同）

资源管理器可接收受信宿主注入的 activity context factory，普通启动器默认不配置。
在取得后台任务租约后才启动 worker；租约涵盖真正的检查、下载验证、选择写入、
读回和最终状态结算，不能在 HTTP dispatch 返回时释放。启动线程失败释放租约；
后台意外失败将待选状态标为未验证且不重试。在后台持有期间，相同 gate 的
关闭检查拒绝，真正完成后才允许精确图 checkpoint 核对。关闭检查仅取
admission/graph 锁，不反向获取资源 manager 锁，避免锁顺序反转。
这一 factory 仍未接到生产 sidecar 关闭通道；不存在新的 Web API。待选记录
或普通请求结果未知仍须由未来可信状态分类器明确阻止关闭。

## 私有 HTTP 入场及 owner challenge（仅隔离实际入口）

`server_for(..., native_close_gate=NativeCloseGate)` 只允许受信 native
authoring、无 execution/durable experiment 的 Python 构建路径。默认
普通 browser/旧 native 调用不配置；没有新增 POST 关闭路由或 HTML
能力声明。已通过 Host/Origin/会话核对且请求结构允许的 authoring 和
resource POST 从读取请求正文前直到响应计算完成持有 activity，sealed
期间拒绝新入场。静态资源仍可读取；后台 resource worker 使用同一 gate
的独立租约，不能凭 HTTP 返回即判为空闲。精确 GraphAuthoring revision
仍在 admission lock 下核对，不写图、不回放、不销毁窗口。

`NativeCloseControl` 是未来已认证 owner 的窄控制合同，当前未在 P1/P2/P3
broker 注册。固定 startup attempt nonce、单一 closeId、固定 arm/prepare/
status/cancel 动作及 schema，不接受路径、URL 或通用命令；prepare
至多一次且有界，过期不自动释放，明确定义 exact cancel/退休、
状态查询、旧/错身份失败；128 个退休尝试不自动淘汰。隔离测试使用
真正 `-I -S -B` 子进程、固定私有 stdin/stdout 和实际 localhost
server_for 检查长 ACK、误序取消、丢回执、旧/错误 revision、活动请求
与后台资源、sealed 后拒绝、解除后继续编辑，未执行 native 窗口关闭。
真实 sidecar owner 的协商和可信页面状态/恢复证据仍是后续门禁，当前
仅 HTTP 入场 + owner adapter 前置合同；并非原生退出功能已经上线。

## P4 显式 owner 私有协商（实际隔离进程试验）

新增独立 P4 hello/ready，精确 closeControl:1，只有可信 native owner
显式协议4时 Python sidecar 才配置实际 HTTP gate；默认生产 Rust launcher
保持 P3，原 P1/P2/P3 帧不含新增能力。私有 pipe 单 reader、固定签名
核对和独立有界 owner control worker，reply 写入串行防字节交错。
owner 协议只允许 arm/prepare/status/cancel，固定启动 nonce、当前 closeId、
工作区和 revision，准确回显和 per-action status；一个 owner 操作在途，
绝对截止时间不能被交错验签延长。错误、重复结果或超时不重放；
私有传输异常可终止该测试 sidecar，但不会据此发出窗口销毁命令。

通过真实 Rust → Python -I -S -B 子进程 → HTTP 草稿 CAS → 私有
arm/prepare/status/cancel → 继续读取相同草稿 revision/字节的测试。
真实 Python 签名 manager 交错验证也覆盖后台 admission 阻止 seal、
cancel 后验签继续完成。P4 仍只由独立明确测试入口启用，无公开 HTTP
关闭 route、无 Web capability marker，也未连接 native
WindowEvent::CloseRequested。未来必须结合可信页面的实际 drain/
unknown 状态、独立 native 当前 window/attempt/截止时间与 seal 证据；
不能仅因 P4 status sealed 就允许退出，不能拿陈旧页面的 DOM 声明替代
检查。旧壳/旧页面继续 P3 路径，固定 EXE 不替换。

## 未来完整串联前的门禁

1. 原生 `WindowEvent::CloseRequested` 在可信当前 window attempt 触发、立即
   `prevent_close`，生成独立一次性 challenge；禁止仅依据 DOM 内容或
   JS 自称干净来销毁窗口，不扩大 Tauri remote capability。旧版/不支持协议的
   页面不能冒称支持关闭；未知或失去 sidecar 保留窗口。新鲜 challenge 与
   当前 attempt/期限、同源固定协议严格绑定，不接受任意 URL、命令或路径。
2. 可信页接入控制器且能冻结全部 mutation 入口（包括键盘、节点、普通参数、
   模块、更新、重新读取和工作区切换），不阻断已接受的队列完成；明确追踪
   普通请求丢 ACK 的 unknown 状态。活动手势、未提交文本、wire、annotationDraft、
   compose 草稿不可默认舍弃。失败保留原投影、内存待确认意图以及 C 已耐久日志；
   提供明确取消/恢复导出，只有用户明确知晓并确认未保存范围才设计单独退出分支。
3. 实际 sidecar 受信接口将 admission gate 包围全部请求及实际后台任务；
   resource manager 的后台 `_perform` 不能在 dispatch 返回时自动释放入场计数。
   HTTP 处理/响应计算结束也不代表页面已观察 ACK，仍须页面的准确 drain/unknown
   事实。原生通过受控私有
   challenge 通道核对同一窗口/工作区/epoch 的 sealed status，不允许从
   WebView 本身信任“干净”导航。当前纯合同没有提供这种通道。Native 只有
   得到准确侧边服务证据后才允许受控销毁并停止自己的私有 sidecar；
   超时不杀进程、不误关其他窗口。
4. 真实 Windows WebView2 CI：正常干净关闭、长 ACK、重复 Alt-F4、取消、
   迟到/错误 challenge、当前页与旧签名页切换、后台服务失败与关闭期间新编辑，
   核对实际 graph/history/journal/恢复导出，且不重复提交图。强制杀进程
   或电源中断仍只对真正 durable 的 C 日志意图提供恢复保证。

本轮隔离 HTTP 测试适配器只在测试进程中使用真实 GraphAuthoring 与上述
gate，模拟实际请求入场及并发锁，不注册生产 HTTP 路由，也不启动 Native
EXE。独立 JS 合同同样不是 Windows 窗口实测。后续通过实际入口验收前，
不能将这些结果写为已完成原生关闭功能。

### Windows 原生窗口保留试验（独立 CI 程序，不发布）

`owner-window-fixture` 只在显式 Cargo example + 专用 feature + 隔离归档标记下启动。
它使用真正项目入口的路径/资源/就绪校验，协商真实 P4；生产启动仍明确走 P3。
试验等待真实 WebView2 项目页就绪，然后对同一窗口发出三次原生 close 请求。
窗口回调同步 `prevent_close`；首次请求交给 owner，重复请求不再入队。owner
在 UI 线程以外创建随机 closeId，经私有 OS 管道向 Python 请求 arm 并验证对应回执。
**已 arm 不等于可以关窗**。页面的 freeze/drain/checkpoint 尚未接入原生窗口，
因此第三次请求仍必须保留同一窗口和运行中的 sidecar，不能发送 prepare 或销毁窗口。
CI 同时检查进程退出码与完成标记，以免提前销毁窗口的正常退出被误判通过。
通过后的进程退出是隔离 fixture 清理，不是授权正式窗口关闭。实际 Windows job
结果须在该提交推送后另行记录；本试验不能代替用户桌面、长 ACK 或成功关窗实测。

这个一次性试验不会在拿不到可信 checkpoint 时伪造 workspace/revision 来 cancel。
它只发一次 arm，没有第二个独立关闭尝试；正式工作流需先绑定可取消的当前 checkpoint，
才能处理页面失败、解冻和后续重试。CI 成功标记还要求真实回收自有子进程。

### 隔离第二阶段：当前页实际 actor drain、精确 seal 与释放（仍不关闭正式窗口）

第二种隔离归档标记 `isolated-checkpoint` 才允许运行专用 Vite transform。
从锁定 Kit release 重建正常 Web bundle，并核对它不含测试 hook；另外生成独立
`owner-checkpoint-test-dist`，只在临时归档中替换该次 sidecar 的前端。
生产 App、dist、固定 EXE、HTTP 路由及 Tauri capability 不注册此 hook。

独立 native example 对真实当前 WebView2 的原生 close 事件立即保留窗口，
只投递第一次事件。该试验向当前固定同源首页发出随机一次性 challenge，
exact fixture hook 先检查实际 `trustedCloseContext`（非 DOM 文字），
将固定的 synthetic translate(17,9) 送入现有真实 actor（不是用户拖动），
立即冻结其它入口，核实确有一笔 pending/undurable，然后调用实际 barrier。
只有 drain 结束、当前相同工作区、zero pending/undurable 且无
active/busy/drafts/unknown/fault、得到新 stored revision 才向同窗发送一次精确
checkpoint 导航回执。原生拒绝错误/重复/过期回执，拦截导航，不允许加载任意页；
根页重载失效。该试验只接受已知测试 bundle，不将该通道作为生产可信页身份认证。

native 当前窗/document/总体 deadline 核对后才发私有 arm，并以相同
closeId/workspace/revision 走 prepare/status（精确 sealed），此时再真实请求关窗，
确认仍被保留；然后 cancel/status（released）后才通过固定一次性 test hook 解冻。
没有销毁窗口命令；不能凭页面声明或单条 sealed 回执推出生产退出许可。
CI 检查实际持久图只移动 source (17,9)、单 undo/gesture receipt、布局不变，防重放。
试验失败保留保窗判定；独立测试程序退出失败及回收子进程只是 disposable fixture
清理（不代表普通用户未知状态时允许终止）。当前仍未覆盖正式页面身份、真实
长 ACK/丢 ACK 状态在 Windows、用户可恢复未知关窗与生产成功关闭，正式 P3 不变。
Linux Chromium 测试使用实际相同 fixture bundle、Python P4 与持久图；仅通过
204 响应模拟拦截导航，不宣称 WebView2 实测。Windows native CI 真实窗口结论须
在提交后独立核实。

### 隔离真实错误 challenge / 过期 checkpoint 保窗试验

新增第三个临时归档 `isolated-negative-checkpoint`，复用第二阶段由固定
Kit 产生的**同一测试 bundle**，但 Python 草稿、WebView2 profile 与进程独立。
实际 App 仍真实 enqueue 一笔 synthetic translate、freeze、barrier/receipt/load，
取得真实当前 checkpoint。测试 hook 首先发送错误 challenge 的**真实同源导航**，
仅暂存正确 challenge 对应的同一 checkpoint。native 记录严格解析后的错误
challenge 观察，却不能将它作为 checkpoint 结果，之后真实 close 仍必须保窗。

在独立 10 秒 challenge deadline 到期后，native 才要求测试 hook 发出迟到的
正确 challenge 导航。native 记录迟到观察，验证与此前错误 challenge 的
workspace/revision tuple 一致，但 accepted checkpoint 仍为空。外层 25 秒
测试 liveness deadline 独立、不延长或绕过原 owner 命令 5 秒期限。该负例不发
arm、prepare、cancel/解冻；仅在当前试验中使用外层期限做只读诊断 status，
实际 Python P4 必须返回 blocked（未建立当前 owner arm）；绝不把观察值当作
可信当前 checkpoint。真实 sidecar、原窗口保持存活，再次原生 close 仍被阻止。

CI 成功要求第三种专用 marker、退出码 0、真实自有进程回收、单次持久 graph
变化/undo/receipt 且 layout 不变；退出只属于 disposable fixture 清理，并非
正常关闭。Linux Chromium 使用相同 test-only hook 的真实导航 + 204 保留测试页，
实际 Python private status blocked、仍冻结、原图仅一笔，不冒称 native window
测试。正式原生仍 P3；没有新增正式 remote IPC/HTTP、生产 hook 或关窗命令。
Windows 实际第三阶段结果待推送后核对；旧两阶段必须继续通过。

### 第四种隔离实际关闭：独立二次 checkpoint + 一次性 native permit

新增第四个 disposable archive `isolated-successful-close`，沿用同 commit、固定
Kit 的独立测试 bundle 与单独 WebView2 profile/私有 sidecar/草稿。
前两次 CloseRequested 仍同步阻止；真实固定一笔 actor enqueue、freeze、
barrier/receipt/load 后取得精确当前 stored revision，owner 私有 arm →
prepare → status 确认 sealed，第三次真实 close 仍必须被阻止（仅 sealed 不足）。

原生为同窗、同次 attempt/document 生成新的独立随机 confirmation challenge。
测试 hook 再读实际 App actor/ordinary/resource 状态，要求原工作区、同 revision、
仍 frozen、pending/undurable=0、无 active/busy/drafts/unknown/fault，才发固定同源
双 challenge 的一次回执；它不是授权。owner 再次走私有 exact status，
仍须原 closeId/workspace/revision/启动 nonce、原总体期限的 sealed 回执，
才可为此测试专用 window attempt 发唯一 permit。页面不能调用 permit、任意
命令或关闭接口。所有 root reload 会失效；wrong/expired/unknown 沿用旧保窗门禁。

真实第四次 native window.close() 发 CloseRequested，回调只短 try_lock、
非阻塞检查自有 child 仍活动、当前 attempt/document/confirmation/deadline、
并原子消费一次 permit 才不 prevent_close。不能锁定、过期、失效、重复或
未知均 prevent_close；不使用 destroy() 绕过关闭事件。测试 fixture 专用的
Attempt 由 owner 显式管理退出，正常生产 P3（即使编译所有 feature）仍沿用
旧 Destroyed handler。此第四阶段必须真实收到 Destroyed、窗口从 app 清单
消失、exact 4 次 close 和仅一次 permit 消费，确认自有 child 在该时点仍运行，
之后才在原限期内通过私有 EOF 等到正常进程退出；强制 kill 不计通过。
成功 marker 与退出码、持久图只写一笔 (17,9)、唯一 undo/receipt、layout 不变共核。

Linux Chromium 仅能验证同测试 hook 的二次真实 frozen state + 独立 Python P4
exact status 后页面关闭/EOF/唯一落盘，不冒称 native CloseRequested/Destroyed。
真实 WebView2 第四阶段待 Windows CI 验证，旧三阶段继续运行。此许可仅显式
隔离测试入口，不接生产 closeRequested、正式 UI marker/HTTP/IPC、固定 EXE，
不声称生产可靠关闭（正式可信页身份、真实用户未知恢复、生产策略仍未完成）。

附加 feature-only permit 单元负例：未收到新 confirmation、错误 confirmation/
revision、已消费、grant 后错误 checkpoint/navigation、根页重载与过期均不能允许
下一次 close；Windows CI 在真实第四阶段前运行。这些单位断言与真实窗口事件
分别验收，不能替代真实 WebView2 关闭和子进程清理证据。

### 修正实际 Windows 成功关闭 fixture 的 listener 退役证明

0.1.70-dev Windows job 163504262024 中，原三个保窗 fixture 和两项 permit
单测通过；第四阶段已通过
`permit=1 && Destroyed && manager window absent` 的等待，随后才报
`successful native close proof not exact`。旧汇总失败没有细分布尔，不能仅凭
日志确定具体错误项。独立核定其锁定官方源码（crate 原压缩包 checksum 与
Cargo.lock 一致）：

- tauri 2.13.1，SHA256
  `f32140a0823ba467697848cbe41f0b5dd1f90daf82bcef4ac35f37c59ad220cf`：
  `src/app.rs::on_event_loop_event` 收到 RuntimeWindowEvent::Destroyed 即先执行
  `manager.on_window_close(label)`；`src/manager/window.rs` 也在 Destroyed 交付后清理监听。
- tauri-runtime-wry 2.14.0，SHA256
  `cb55eb3c9eb37c2da7a83e79444c96776cada9fb05e2bd800a17b65f11daf118`：
  `src/lib.rs` 的 `WindowWrapper` 拥有 window_event_listeners，实际
  `Event::WindowEvent` 先将 Destroyed 交给运行时回调及监听者，再从 runtime
  窗口表移除该 wrapper（第 3920–3974 行）。fixture 的第一次 CloseRequested
  通知 sender 由这个窗口 callback closure 所有，因此确认窗口消失时，sender
  可能已随 listener 退役；也可能正处于短暂回调交付与 runtime remove 之间。

旧成功证明把这两种生命周期混为一谈，只允许 recv_timeout 的 Timeout，
错误地排除 Destroyed 后没有待收消息的 Disconnected。修订仅在第四个
成功关闭试验里分别记录 NoMessageWhileConnected、ListenerDisconnected 和
UnexpectedMessage；前两者都表示无额外通知，实际 `Ok(message)` 始终失败
（即便 sender 随后已断开）。前三个保窗试验仍严格要求 Timeout，
因为其窗口及 listener 必须存活。成功条件仍必须独立观察**真实 Destroyed、
window absent、exact 4 close requests、1 permit、已消费、同 document、
自有 child 仍 live、原总 deadline 内**，随后原 EOF 正常回收，缺一均失败。
不更改真实许可发放/消费、侧车协议、普通 P3 或任何正式窗口入口。

第四阶段输出每项布尔、计数及 channel 生命周期（不输出端口、路径、
nonce、closeId、revision、graph 数据），退出/剩余 fixture child 也单独诊断，
下一次 Windows CI 成败均输出该诊断。新增 4 项实际 Rust std sync_channel
确定性回归，覆盖 listener 已掉落、仍连接、排队额外消息（即便已掉落）以及
其他独立证据任一失败仍拒绝。实际 Windows 结果必须后续核实；此修订不以
源码推断冒称已经通过窗口实测。

## 显式开发者源构建入口（非正式产品开关）

现在单独提供 `owner-window-dev` Rust example：真实本地项目页面的用户关窗
路径，**不会替换固定发行 EXE**，无正式 Tag/Release、无已签 Web 资源或
资源管理/执行授权。普通 P3 launcher 与 ordinary dist 不加载此开发 hook。
仅在可信的独立开发 checkout 上运行，开发前先备份该 checkout 的
`config/workflow_studio`；此入口实际保存这个 checkout 的图，不复制或覆盖正式
用户目录。Windows 使用独立开发入口（在该 checkout 根执行；双击默认只检查，
不会下载或启动程序）：

```powershell
.\launchers\windows\StartDevOwner.cmd check
.\launchers\windows\StartDevOwner.cmd build
.\launchers\windows\StartDevOwner.cmd run
```

- **check**：仅本地核对当前 core/Native/Web/snapshot 版本、Kit lock、已构建开发
  EXE 和 bundle 文件摘要、当前实际源码内容摘要、独立 .venv 版本、构建身份。
  尚未 build、任何相关源/资源/EXE 已变或存在上轮未清理的 staging，会明确拒绝。
  不创建 marker、环境、缓存，不请求互联网，不执行旧 EXE 来探测身份。
- **build**：显式同意源码工具链构建，可能从既有锁定来源下载 Kit/npm/Cargo 依赖；
  需要已安装且在 PATH 的实体 Python 3.11+（或本 checkout 兼容 .venv）、Git、Node.js/npm、Rust/Cargo stable Windows x64 MSVC
  toolchain/Build Tools、WebView2 runtime。仅在本 checkout 尚无 .venv 时本地创建
  不装 pip 的 .venv（已有不完整环境报错、不重建）。启动器不会自动安装 Python，
  不调用 py 自动安装器或 WindowsApps 别名，不调用任意外部脚本或接受路径参数。先验证 snapshot 与源生成结果一致，再仅
  准备锁定 Kit/npm 依赖，单独 staged 构建开发 bundle 和独立 DevOwner.exe；
  不重写 ordinary dist、snapshot、固定发行 EXE、用户 config。
- **run**：仅启动已通过 check 的本机 DevOwner.exe，使用此 checkout 独立
  .owner-dev-profile，按真实关窗流程处理；不尝试下载、自更新、重编译或退回固定
  旧 EXE。运行为前台等待，允许窗口正常使用，失败时返回明确原因。
- 需要严格离线：`.\launchers\windows\StartDevOwner.cmd build offline`。
  仅使用已准备的完全匹配 Kit runtime/checkout、本机 npm 缓存及 Cargo 离线锁定依赖；
  缺任何输入即失败，不回退网络。首次无缓存通常需要一次明确在线 build。

构建身份记录 `.p4-owner-dev-build.json` 由实际构建命令从 Rust EXE 的
`--build-identity` 只读输出核对编译时 source SHA/core/feature，再记下独立 PE 与
开发 bundle 的实际字节摘要。在检查时重新读取固定位置相关源码与资源；
这是**本机受信源构建记录，不是签名、发布许可证核验、可重现性或第三方证明**。
原生开发入口还独立要求精确编译版本和当前 core 版本相等，运行必须经已验证的
source launcher；普通 P3 仍维持现有动态项目兼容。

安全恢复：build/run 互斥的 `.p4-owner-dev.lock` 必须由已结束的启动器正常释放。
正常构建使用专用 `owner-dev-dist.stage`/DevOwner.exe.stage，验证后才切换；
可捕获失败恢复之前的开发 bundle/EXE 和身份。若断电/进程强制退出后留下
`.stage`、`.previous` 或 lock，check/run 拒绝，不自动删除。确认没有 DevOwner
和本机服务还在使用该 checkout 后，检查并备份这些**生成的开发资产**；只将
具体残留 staging/previous/lock 文件移出 checkout 再显式 build（必要时保留旧记录
用于分析），不要删除 `config/workflow_studio`、ordinary dist、固定 EXE 或改变
正式资源。开发 bundle、PE、marker、身份/锁均不应提交。旧手动复制 DevOwner
EXE 或先覆盖普通 dist 的方式不属于此受支持入口。

独有 EXE 路径、regular marker 内容、P4 显式 hello/no publisher、固定 alternate
`desktop/web/owner-dev-dist`、版本和开发 bundle identity 同时满足才启动；
普通 sidecar 不接受任意目录、发行者或路径。构建仅把 narrow helper 注入独立
source-built dev bundle，不向普通 App/dist/HTTP/Tauri capability 添加通用桥接。
开发者须信任本地 checkout 和该 source build；并非对任意网页签署授权或正式发行信任链。

真实 close 事件先阻止：当前 App 若 active/busy/drafts/unknown/fault 则明确
拒绝，不冻、不发 owner arm；允许预接受 actor 的 drain/barrier/receipt，
冻结后检查真正当前 workspace/revision、zero pending/undurable、无活动/草稿/
未知/故障。当前受信窗口和私有 P4 的 exact nonce/closeId/workspace/revision
prepare/status sealed 与第二次真正冻结同文档确认，均在原总 deadline 内时才授一
次原生 permit；同 URL 根页 reload 使证据失效，不允许开发窗口跨导航换文档。
回调非阻塞持有一次 permit，退出必须真实 Destroyed、窗口消失、自有 child 活，
EOF 原期限内正常退出。关窗动作不可由浏览器发起任意程序/脚本/路径/网络。

未 arm 的拒绝保持可编辑；未 arm 超时只允许准确页 release。已尝试 arm 后，若无法
成功关窗，仅在原期限且真实 sidecar exact cancel/status released 后解冻，否则保留
窗口与子进程，标题显示“关闭状态未知，请保留此窗口与本机服务”；
不重复保存、强杀或猜测解除冻结。此开发版遇无法确认的页状态则需要人工保留/恢复，
尚非成熟普通用户恢复流程。

Windows CI 专用额外 feature `owner-window-dev-ci` 加独立归档的 `.p4-owner-dev-ci` 双条件仅测试实际 UI：打开真实注释草稿，
先实际填写文字、收到 drafts 拒绝后仍保留同一编辑器/文本，再点击保存，观察编辑器关闭，
再真实 close；落盘验证只有该注释和一条 undo。普通开发运行无此 marker，
没有 synthetic translate、自动编辑或自动关闭。Linux Chromium 仅验证实际
UI 草稿拒绝/保留/保存和真实 Python P4 seal/confirm/status，不是 native 窗口
测试；真实 Windows CI 待推送确认。

若真实窗口已经安全销毁但自有后台未能在原期限内正常退出，保留进程 guard
（不会走强杀 Drop），显示状态窗口等待后台退出；不报告成功或静默退出。
开发 bundle/marker/独立 DevOwner.exe 均由 gitignore 排除，不作为发布资产。
