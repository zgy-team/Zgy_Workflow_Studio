# 连续画布手势与可靠自动保存（设计提案）

状态：A 阶段（0.1.55-dev）原子手势提交/只读收据和 B 阶段（0.1.56-dev）内存 FIFO 与局部投影已经接入；C 阶段（0.1.57-dev）有界持久恢复日志后端与真实崩溃边界已经接入；0.1.58-dev 增加明确实验浏览器入口，将前端持续位置手势接入日志及只读恢复查看/导出。0.1.59-dev 新增实验后端批量追加合同，0.1.60-dev 实验前端按队列即时追加1–16笔；首笔不延迟，整批精确只读核对后才标记持久，逐笔提交与撤销不合并。0.1.61-dev 实验 C 新增只读同一锁定图快照 `journal-proof-state`，返回当前精确原请求收据与完整权威状态；历史或未知无状态，原子图提交及独立 journal-confirm 不变。0.1.62-dev 新 C-only `journal-commit-with-marker` 成功回执携带同一日志锁内完整已持久尝试标记，精确核对才省日志读取；丢 ACK 仍只读回查、不重发、畸形成功 ACK 停队，旧 API 保留。默认 B 不变，原生关闭与恢复的用户确认/操作仍待接入，D 待独立验收。正常连续位置手势不等待上一笔确认、正常保存静默；当前前端未确认意图仍主要在内存，不能承诺原生退出或崩溃零丢失。
目标：拖动、框选、平移和缩放不因后台文件写入而卡住；鼠标松开立即保留画面，
下一次拖动不等待上一笔服务端 ACK；正常保存静默，只在真实异常、待恢复或关闭
可能丢失内容时说明。不重新引入每笔保存按钮或提示。

## 1. 参考与现状

ComfyUI 官方 [Workflow AutoSave](https://github.com/Comfy-Org/ComfyUI_frontend/blob/main/src/platform/workflow/persistence/composables/useWorkflowAutoSave.ts)
在保存期间记录后续保存需求，其
[Persistence V2](https://github.com/Comfy-Org/ComfyUI_frontend/blob/main/src/platform/workflow/persistence/composables/useWorkflowPersistenceV2.ts)
将工作流草稿持久化与正常编辑解耦，采用
[512ms 防抖](https://github.com/Comfy-Org/ComfyUI_frontend/blob/main/src/platform/workflow/persistence/base/draftTypes.ts)。
借鉴调度与体验，不照搬浏览器存储作为 Studio 唯一权威，也不把最终快照覆盖解释为安全的多窗合并。

当前 `desktop/web/src/useCanvasSelection.js` 在 rAF 中绘制位置变化，释放时调用一次
`translate`；`canvasKeyboard.js` 在最后方向键释放时提交；`CanvasAnnotations.vue` 使用独立
`move-note` 布局事务。 `App.vue` 的 `saveOps/saveAnnotation` 用同一个 busy 与 revision，
服务端回执可重置 graph、选区、指针状态、边测量及键盘预览。
`authoringClient.js` 的 HTTP 超时为 12 秒，超时不代表服务器未写入。
`GraphAuthoring.dispatch` 检查 revision 后用 `AuthoringStore.transition` 更新历史，
`GraphStore.save` 在本机文件锁下比对实际存储 SHA 并原子替换。
历史最多 40 步、整封套最多 1 MiB；revision 同时覆盖图、布局与历史；布局不进入执行图。
原生项目窗口销毁后退出，由父进程关闭私有 Python 子进程，故不能依赖异步
unload 请求救回最后一次编辑。

## 2. 分层与手势边界

- **已确认 Checkpoint**：最近成功加载或持久化 ACK 的完整 graph/layout/revision/undo 状态。
- **待处理 Intent FIFO**：每个工作区一条本地、有限、按释放顺序排列的队列。
  每项有唯一随机 gestureId、工作区身份、会话身份、顺序号、固定操作及受影响对象的
  精确手势前/后坐标。入队后内容不可改；仅派发时固定基准 revision。
- **工作画面 Projection**：Checkpoint + FIFO 中尚未确认的意图，仅维护节点位置、
  相邻边路径、分组边框、注释位置的局部变更。结构仍由已确认图提供。
- **当前手势 Preview**：按下时只采集受影响对象初始投影及缩放；移动仅 rAF，
  结束前不进历史、不发 HTTP、不写磁盘。失去捕获、Esc、pointercancel 回到手势前投影，
  不取消之前已释放入队的操作。释放时本地同步采纳位置，再入队一次；
  零位移／相同位置不创建历史。捕获与选择维护独立于持久化状态。

第一切片白名单：节点/选区相对位移（含方向键最后一次键释放）与已有注释位置。
必要时用绝对目标校验每个节点，但不放宽现有坐标、数量及有限数字约束。
布局排列如需异步，后续加入同样前后坐标封套；第一切片仍按结构屏障。
新增/删节点、复制、连线与替换、改参数、复合展开/封装、分组成员与文字、
注释创建/删除、undo/redo、保存复合模块、预检/执行等不进入位置队列。
它们基于已提交结构和 revision，不能通过异步位置队列偷偷放宽授权或历史语义。
切换模板/工作区、更新前端、关闭窗口也必须建立屏障。

## 3. 调度状态机

所有读写只在本机既有授权入口，工作区只能是已知模板 ID。每工作区一个 actor，
一个 inflight（不同工作区互不共享 revision）。不因请求耗时禁用连续位置手势。

| 状态 | 行为和转换 |
| --- | --- |
| clean | FIFO 空，无在途；释放非零手势后立即更新投影并进 queued。 |
| queued | 微小防抖合并**调度时间**，不合并手势历史；首项派发，后续可继续入队。 |
| sending | 一项以最近 checkpoint revision 派发；请求和其 payload hash 固定。其余仍允许拖动、选择。 |
| confirmed | 验证 workspace/epoch/gestureId、payload digest、基准与返回 revision。移除首项，更新 checkpoint，按原顺序投影余项，立即派发下项或 clean。 |
| unknown | 超时、连接断开、坏响应、无法确定是否进入 CAS；停止派发，不回滚此前已接受手势，查询持久化凭证。 |
| conflict | 确定基准不匹配／其它窗口推进了图或历史；停止派发，读取最新权威状态并保留待恢复意图，不自动相对偏移覆盖外部变更。 |
| error | 明确未提交的数据校验、写入失败或存储容量不足；冻结待提交队列，显示精简异常，保留恢复入口。 |
| draining | 用户发起结构屏障/切换/正常关闭；封住新结构事务，立即派发 queued，等 clean 才继续。unknown/conflict/error 终止屏障并保留原工作区。 |

首版可立即派发首项（0–100ms），后续可短待；不必复制 512ms，按实测调整。
FIFO 有明确项目数与序列化字节限额，例如 128 项且 256KiB，达到上限前停止接受更多
待持久化手势并一次性报真实容量异常；不静默删队尾或丢最旧手势。失败后允许平移、缩放、
查看正常内容；暂停接受修改，以防用户继续累积无法保存的图。恢复完成后解除。
同一工作区的延迟响应只能更新该工作区、该请求；旧 epoch 响应不得替换当前画面。

**关键约束**：ACK 不能取消活动指针、抹掉下一次预览或重新挂载节点 DOM。
可在活动手势内更新隐藏 Checkpoint，等手势结束再校对投影；若已确认位置等于预测无视觉差，
只更新内部 revision/history，不替换对象、不测量全图。预测与权威不一致时，安全终止
活动手势并提示；正常路径不得出现跳回。边/组几何以当前位置及当前 pin 计算，
不把临时 edge.revision 延迟误当成连线持久化权限。

## 4. CAS、历史与幂等收据

第一切片仍逐手势一次 CAS，不将两次拖动同一节点合成一个 translate。
每次真实修改保留一个服务器历史步，组移动仍为一个；对净空手势没有历史。保留
40 步 / 1 MiB 限额及旧草稿只读迁移。若后来需要减少 IO，批量 API 可把 N 个有序
手势逐次 transition 后原子写入最终封套，使 undo 逐手势回退；单次批量失败整体不写，
不能调用 edit_graph(N 个操作) 只记录一份旧快照。

现有 edit/layout 回执不能解决提交后 HTTP ACK 丢失的问题。建议下一版新增严格
gesture-commit 与 gesture-receipt 协议（原 edit/layout 保持原语义）。专用 API
仅验证前述白名单，服务端以现有完整图/布局验证器执行；request 包含精确 revision、
gestureId、canonical payload 及 digest，绑定固定 workspace。服务端计算 digest，不信任客户端提供的结果。
同一个 id 与不同基准或内容必须拒绝；不能接收任意图替换、命令、文件名或路径。

持久化收据与原 workspace 封套 **同一原子 CAS**，不另写一个可能与图不同步的 success 文件。
为 schema 4 设计有限的 receipt 记录，保存 id、requestDigest、baseRevision、结果 generation，
必要时保存修改后的规范化位置或可验证摘要。避免存储最终文件 SHA 自引用；返回实时 revision
并同时声明收据属于历史 generation 还是当前 generation。保留容量明确（如 128 项，
且包含在总 1MiB 中）；收据优先保留最近受理操作；被淘汰的 id 只能返回 unknown，
不是未提交。历史 undo/redo 与旧编辑也须保留最近收据，不可静默丢失。严格验证旧 schema
迁移及损坏新记录。无变化请求应有独立明确的幂等处理或在客户端过滤。
读回执需与 workspace snapshot 在同一锁下核验，防止检查中并发写入。

丢 ACK 后：

1. 查询 id + payloadDigest + 基准，返回已持久化收据 → 只确认该项；若当前已被第三方推进，
   停队冲突处理，而不是用外部 revision 自动重播剩余意图。
2. 已有同 id 异内容 → 拒绝并保留用户内容。
3. 无收据但原基准仍为当前，只有在服务器能对同一 immutable request id 的并发重入
   进行同一 CAS 幂等去重时，才允许有界地原样重新发送；不能重新计算 delta、产生新 id
   或换基准。当前 API 不满足这条，故首阶段只显示未知/恢复，不自动重试。
4. 无收据且基准已变、记录淘汰、查询失败 → unknown/conflict，绝不能根据坐标恰好相同
   断言成功，亦不能盲重放。

### A 阶段接口（0.1.55-dev）

当前 API 1 新增 `gesture-commit` 和 `gesture-receipt`；两者字段严格相同：
`api, action, workspace, revision, gestureId, operation`。手势只接受单次非零
`translate` 或现有注释的 `move-note`。gestureId 是32位小写十六进制，revision 是原
`stored:<64hex>` 或 `new:<64hex>`。完整原操作（含旧基准）原样用于查询，不要求客户端
自己计算跨语言摘要；服务器依 canonical JSON 绑定工作区、标识、基础版本和操作。
收据及历史在同一个 schema4 workspace CAS 文件保存；同身份同摘要已接受时直接返回证据，
不新增历史或写文件。当前 generation 相同为 current、旧为 historical；不存在为 unknown，
不表示未提交。同 ID 异请求拒绝，未知旧基准409。容量最多128份，且包含于现有1MiB；
必要时先淘汰旧证据、再修剪最旧历史，必须保住最新收据及真实可撤销一步，否则原子拒绝。
收据只返回固定身份与检查时的当前 revision，不返回路径或实现自动重发。普通旧编辑、
布局、undo/redo 仍延续其既有协议，并保留未淘汰的收据。后续客户端必须在 unknown 停队，
使用同一原操作核对，不能换基准重放。

### B 阶段前端（0.1.56-dev）

`gestureQueue.js` 对工作区单一在途请求，释放位置手势时先固定随机 ID 和不可变操作，
原地更新当前位置及局部边，不因 ACK 替换活动拖动或选区。每笔成功提交后以完全相同
的请求只读核对服务端 canonical 收据，再读取权威状态，要求修订与完整预测图/布局相同；
丢失网络 ACK 时只查询原收据，不再写。畸形回执、未知/历史收据或外部修订变化停止队列，
保留前端待确认投影和精确原始待确认 JSON 导出，不自动换基准重播或写过赢家版本。
每笔最多一次写、一条撤销历史；正常路径为 commit/receipt/load 三次本机请求，后续需要
以实际大图吞吐量确认是否值得合并只读服务响应。

结构预检、历史、切工作区等主动操作等待队列清空且核对触发目标；活动拖动期间不闯入。
连接/节点搜索等依赖临时指针的结构交互不缓存旧事件，仅主动尝试阻塞时说明。没有新增
正常保存提示、轮询或动画。普通浏览器 beforeunload 在未确认/故障时提醒，尚未证明原生
WebView CloseRequested 与强制退出可靠，未持久的内存意图仍可能在崩溃时丢失。

### C 阶段后端（0.1.57-dev）

在既有本机、同源、随机作者会话 HTTP 中新增受限 `journal-list/load/append/dispatch/commit/confirm/close`，
仅接受已知工作区 ID、32 位小写十六进制会话/手势身份、严格序号及最小坐标和操作形状。
独立固定工作区恢复目录每会话 canonical JSON envelope（含内容 SHA256，用于意外破坏检测，
不是当地用户越权防篡改），真实文件锁 + 精确 revision CAS + 原子写、文件 fsync；
POSIX 另外同步父目录。每工作区最多 128 个会话，每会话 128 笔、256 KiB，
旧/损坏/未确认记录不自动淘汰。空会话可见并只允许精确 CAS 显式关闭。

记录步骤：原始不可变操作及受影响对象 before/after 坐标先 append；仅队首可在核对
权威 graph/layout 的 before-image 与当前 revision 后绑定原基准。实际 `journal-commit`
在同一会话锁中先持久写 attempted=true，再调用原子 graph CAS；已尝试记录拒绝任何
再次提交。两文件不是跨文件事务，崩溃于 attempted 后而 CAS 前保守地保持 unknown、
不自动重试；已成功写入而丢 ACK 只能凭相同原身份/操作/旧修订查询收据。
`journal-confirm` 仅凭既有精确持久收据清理队首；historical 收据认定该笔成功但
冻结后续，不换版本或覆盖赢家；current 收据保留精确 continuationRevision，
下一笔必须使用该版本。未知/坏校验/旧 CAS/外部变化保留文件。

真实合成工作区独立进程在 CAS 前后退出、重新启动、同工作区多 session、收据确认
与损坏/容量等合同均验收，详见 [验证记录](VALIDATION.md)。当前正常 UI 仍使用 B 阶段
内存队列；本轮提供后端契约，不自动把未保存手势入队到恢复日志、不在重开时重放，
不宣称原生关闭、断电、强制退出或所有释放操作均得到持久保障。后续须把 append 及
dispatch/commit/confirm 严格接入客户端，显式展示恢复选择，并完成原生可信关闭。

### C 阶段实验浏览器客户端（0.1.58-dev）

仅 `python launch_web_studio.py --authoring --durable-gestures` 明确启用；普通作者、
原生、只读预览、执行模式及已签名资源启动不自动开启这一路径。HTTP 仍是本机、
同源随机会话；journal-* API 限该能力，旧 B 位置手势与执行入口不改变。
实验界面标识清楚，健康拖动照常即时局部投影，不显示正常保存提示。

每个工作区当前窗口分配独立随机 session，每次释放从本地真实投影捕获对象 ID 与
before/after、冻结原操作。客户端依次确认 journal-append / dispatch / commit 的
写入与 attempted，再查原 gesture-receipt，读取一致的权威 checkpoint，并
精确 confirm 清理队首；自己空的会话按准确 CAS close。下一次释放的局部预览不等
前一确认，不替换活动指针。丢失任一步成功 ACK 时仅查 journal-load 精确证明原
session/sequence/内容或原收据，不重复发写请求；不确定、冲突、历史收据、畸形回复
即停队，保留待确认投影/原日志，并可导出原始意图与已知 durable 状态。正在等待
前一 journal token/ACK 时，后来释放的操作可能仍只存在内存，**未收到 append 持久
确认之前不保证崩溃可恢复**，关闭时仍保留保守 beforeunload 警告。

恢复面板仅一次初始/工作区切换读取或用户点击刷新，显示当前工作区已保存的 pending、
invalid、empty 会话，精确 查看/导出 经服务端校验的原日志；不自动重放、不换基准、
不自动确认/删除任何其他窗口的日志。坏记录原字节保留并明确不可读取；空会话也不会
由恢复面板随意删除（可能是别处仍在运行的会话）。后续逐步实现明确用户确认恢复流程、
原生 CloseRequested 与真实持久关闭，尚未宣称默认/强制退出零丢失。

### C 阶段批量追加日志合同（0.1.59-dev）

新增实验后端 `journal-append-batch`；仍只在明确 durable-gestures 能力的同源作者
HTTP 中允许。请求精确字段 `api, action, workspace, sessionId, journalRevision,
entries`；entries 每次 1–16 项，每项恰好 `sequence, gestureId, operation, before, after`。
禁止重复身份、乱序、额外字段、旧 journalRevision、停止会话及超出原总容量
128 项 / 256 KiB；对本批之前实际涉及的对象逐一核对前后位置连续性，节点/注释同名
仍独立；未曾涉及的对象交给后续原图 before-image 检查，不假定图版本。
完整批次在同一锁内验证，最后一次原子日志替换，任何校验/容量错误不写；不写 graph、
不合并手势/撤销，不改变 dispatch→attempted→graph CAS→receipt→confirm。
成功响应与 journal-load 同格式，返回完整 entries/nextSequence/token；丢 ACK
只以原 session、整个批次与之前已知完整 snapshot 只读精确比对，不能重新发批或据
当前坐标猜测成功。故障前后仅能确认整批未写/已持久化，不承诺磁盘未确认写入。
当前 UI 实验 actor 仍逐笔 append，尚未调用新接口；后续接入后需重跑 100 节点/150
边对照测量、完整故障和退出边界再决定默认策略。默认 B 完全不变。

## 5. 崩溃恢复与工作区生命周期

队列与文件需分开承诺：已释放且仍在内存的意图不是已持久化；只有 durable journal
确认过的意图才有崩溃恢复保证。不要以浏览器 localStorage 作为跨原生重启权威：
project-mode 环回端口会变，旧 origin 的 browser storage 未必可达。

建议 launcher-owned/recovery journal，按既有合法 workspace ID + 安全生成的会话 ID
隔离。只存严格有限的手势与基准、前后坐标、序列和完整性信息，不导入任意路径/脚本。
通过受信本机协议写原子 journal，等待成功 ACK 才标为“可恢复”；journal 写与 graph CAS
不假称跨文件原子，恢复时靠 graph 内原子收据对账。发送前必须确保相关 intent 已 durable
（否则网络或关闭导致图/意图不可判定）。删除 journal/项仅在确认 CAS 后，或者用户明确弃用；
配额、写权限、损坏、恢复失败均保留旧内容并明确报错，不自动删业务草稿。
端到端应验证击杀点：释放前、入队但 journal 未确认、journal 已确认未发、CAS 前、
CAS 成功回执前、回执后 journal 未清理、连续手势一半提交。仅释放后 durable 已确认者
需要保证重启可找回；未确认时崩溃只能报告最后保证点，不能承诺零丢失。

重启读取：根据固定项目身份+workspace 载入自己的 journal，不混淆不同工作区或窗口。
先核验每条已受理收据，再显示剩余未决手势。不同图代次/当前 revision 不一致时
不自动套用，给出清晰恢复选择：保留权威并复制／保存独立的恢复意图，或用户确认重新编辑。
恢复不是自动 merge；若下一阶段引入位置专属 rebase，须逐对象精确身份和 before-image
核对、同一 CAS 再提交，仍不得吞外部历史。首版不做。

正常关闭：Web 标签页使用条件性 beforeunload 提醒，仅存在未 durable 或未确认异常时提示；
普通后台保存不显示持续 toast。原生需在实际 CloseRequested（非 Destroyed 后）建立 bounded
drain barrier，在仍活着的 WebView 与 sidecar 中等待可靠清空／恢复日志确认后方关闭。
如未确认且用户明确仍退出，应告知未能保存的范围；不在 unload/退出后自动重放。
浏览器强制杀进程无法保证运行异步清理，以持久化日志为准。
首阶段没有实际 native 生命周期集成时，不允许宣称可靠退出或原生崩溃恢复完成。
0.1.63 的隔离前置合同及后续可信原生接入门禁见 [NATIVE_CLOSE_CONTRACT.md](NATIVE_CLOSE_CONTRACT.md)。

## 6. 交付次序及验收门槛

- A：先独立实现严格服务器 gesture 请求、原子持久化 operation identity/receipt，
  带区分当前/历史代次的只读查询、schema 迁移、旧 API 回归、容量限制。不接入新的
  网络自动重试；unknown 时不可依赖旧 revision 继续操作。通过实际摘要/文件 CAS
  与双窗测试后才对前端开放，原 UI 不必等待整个新方案。
- B：基于 A 抽离工作区 FIFO/投影和 rAF 手势生命周期；仅白名单位置操作。
  未获准确 ACK 即停队，保留内存队列；不放松服务器 CAS。普通拖动无“保存成功”提示，
  内存队列的关闭风险须有明确屏障。未来若允许重试，必须先单独验证同一 immutable
  请求的有界幂等恢复，不在 A/B 默认启用。
- C：可信 launcher 持久化恢复日志和 Native CloseRequested 握手；实现并验证真实重载／退出。
  在 B/C 未达到门槛前，功能不得称作可靠崩溃恢复。
- D：性能数据确有必要才扩展为原子多手势批量与其他位置类操作，保持逐步撤销。

验收以真实 Web 入口并注入 HTTP 延迟（300ms、1s、接近 12s）、重排/丢 ACK 和实际写入错误：

1. 先移动 A、立即同一节点第二次、再拖 B/组、移动注释、键盘连续微移，期间 20–100 次释放；
   下一次无等待，最终位置/边/组准确，严格顺序、每一次非零手势 undo 退一笔、redo 正确；
   在 40 步/1MiB 限额内保持历史；超限不显示可无限撤销，不丢当前图。
2. ACK 恰好发生在 pointerdown、move、pointerup、keydown、注释编辑期间。
   不掉捕获、不回跳、不清选区、不重复提交；Esc/lostpointercapture 仅取消活动手势。
   结构控制可接受单次屏障动作，但不能悄悄失败；无法立即执行时明确排队或提示。
3. 两个实际窗口同一 workspace 同 revision，交叠位置与结构；验证冲突失败方保留意图，
   不自动覆盖，恢复可核对。并行不同 workspace 无交叉响应；切换、刷新、返回、连续关闭，
   不读取或覆盖错误工作区。
4. 在实际原子 CAS 写之前/之后注入失败，ACK 丢失、超时、应用关闭后重启。
   重复请求同 id/摘要只一次历史；同 id 不同内容拒绝；收据淘汰、损坏、磁盘满、
   权限失败、日志 fsync/replace 失败均显式未知/错误，不盲重试。
5. 方向键、快捷键、触屏/鼠标、屏幕阅读器键盘导航可用；正常无 aria-live 噪声及闪灰。
   异常一次可读状态通知（role=alert 或合理 live region），焦点、未保存数据及恢复按钮可达；
   不拦截普通输入框的编辑与快捷键。预检/执行只使用已确认 revision，不能执行未落盘图。
6. 测 100 节点 / 150 边，真实 Chromium/Edge 重复至少三轮，记录实际 pointer-to-paint、
   rAF 帧间隔 p95、Long Task、重测节点/相邻边次数、HTTP 数和 IO 时间；
   逐帧不得序列化整图／创建历史／发送 HTTP。正常拖动 p95 ≤16.7ms 仍为目标，不降低之前门槛；
   与同基线无保存/慢保存的差异量化，未达标如实报告。Windows 原生 WebView2 + Python
   真实退出与重启实测，云端隔离模拟不冒充实机。
