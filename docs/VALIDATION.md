# 当前框架验证记录

## Unreleased · 模块定义与实例对照（0.1.115-dev）

- 实际旧 .114 只读复合图只能看当前投影和输出/输入/绑定，未提供 formal 的定义默认值与实例实际值对照（真 Chromium 旧界面复现）。不能将旧 Qt open_module_template + compose_graph 当兼容编辑：独立官方 Blender geometry-delivery@1.0.0 实际模型重封装把原输入/输出/formal/binding 1/4/9/10 变为 5/4/8/8，破坏原共享接口。独立只读面板仅在显式展开时计算；逐层校验 API、revision、实际父 graph、path/唯一实例 ID/ref、固定 full SHA、schema2依赖及目标类型/覆盖，不从叶字段猜测 owner，不混入未应用父草稿。显示真正 raw.parameters[].default 和该父层实际实例 params，并列全部绑定目标（formal 与 binding 各16分页，长值按需展开、原生文本复制），原输入输出端口保持；默认收起、不增加普通画布每帧布局查询、不修改图/相机/选区/历史、模块库、文件或执行授权。尚未开放编辑或新版本替换。
- 独立审查真实 Python GraphWorkflow.parse→inspect_composite 官方 Blender targets=[U+FEFF] 原候选因 JS trim 错拒；最终按 Python 字符空白规则拒绝 NEL/C0/全角空白、保留合法 FEFF，真实 Registry 20输出共享参数、fanout、布尔/帧范围、嵌套层与实际官方投影新合同及原 inspect 合同独立通过。真实 Chromium158 最终双 DPR：同模板 A/B 不同值、嵌套上级传值、25 formal/42 bindings（含跨页共享目标与真实聚合 Scene 端口）、空/null/bool/原 Unicode JSON、长值按需完整展开、键盘/原生复制、父未应用值保留、被动切页/返回、真实 held read 退役、SHA/绑定/输入输出或其他实例篡改回执拒绝；零额外读取/写入/执行、磁盘字节不变。
- [30轮普通手势实测](benchmarks/composite-definition-0.1.115.json.gz)：云端重置为新分配后重新使用 Chromium158，在同一实际环境做配对100节点150边20组64注释、液态玻璃DPR1、同视口/初末相机/物理起点与输入。node3+3 P95 66.7→66.7ms/task2436.21→2049.58ms，pan3+3 66.6→66.7/task1311.35→1168.90；zoom初3+3任务时间波动、扩至9+9 P95 100→99.9/task1920.35→1897.63。普通手势未见持续新增开销；新分配机器较旧环境慢，两者不做跨机器时延结论，采样RAF不等于物理呈现。
- 一次性固定 EXE 环境探针独立 research。上一轮真实 NO_LISTENER 不推断具体原因；微软 [WebView2 高完整性宿主安全机制](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/security#for-an-elevated-host-app-use-appropriate-override-flags) 明确高完整性宿主可能忽略用户覆盖参数，需新同类 runner 的真实匿名条件证据，而非反推历史运行。新 workflow 仅两个研究文件相关 push，正常固定 EXE 项目启动、只读自有 PID 树 token integrity 分类、WebView 实际映像文件主版本、固定 PE 与完整资源前后 SHA 核对，正常关闭；不启用 debugger、不变更系统策略/权限、无PID/路径/URL输出，不测真实时延。Linux 仅 apply-check、YAML/静态合同，未执行 PowerShell，实际 Windows 结果待验。条件不满足/异常则 UNKNOWN，不重复原调试；独立源码诊断壳不是固定 EXE。
- [慢环境真实滚动预算专项](benchmarks/wire-budget-qa-0.1.115.json.gz)：原测试在云端重置后的慢分配真实32次兼容读取，达到16条实时预算但最旧距现在超过10秒，未满足测试预留余量（未证生产违规）。仅隔离测试缓存未改变的原生拖放坐标、合并原本多个浏览器状态轮询；仍实际 mouse down/move/dwell/HTTP200、精确高亮、Escape/up、每次磁盘字节及写入次数不变，仍强制16/12秒、真实第17次不发网络、不预览或保存、自然老化恢复。独立 DPR1/2及全量入口重跑通过，生产规则、延时和普通拖库测试不变。
- 官方 UI Kit 1.19.1 七文件构建 JS index-DoU9Uwqg.js SHA256 52ae36e2ba0e95baeb6991d57544d7a3c99dfa3913adf0f77a2709da8a04a6f8，CSS index-CakMGi6X.css SHA256 e468f2fae959dcb971735ec36854d5fecf6112b09963936d19faa94ebb4dd3a7；最终 112/112 Web/Node 入口通过（原画布、原状态保护、真实隔离 Blender4.3.2 队列/FBX/产物），完整 Python759项（749通过、10 Windows 专属跳过，0失败/错误，782.214秒；新云端资源较慢）。固定 EXE 不变，远端常规和独立只读探针待验。

## Unreleased · 批量输出目录（0.1.114-dev）

- Astra 开发、独立 QA 及审查：实际旧 .113 真浏览器选中两个固定输出节点，没有批量编辑入口、磁盘零写；独立旧 core 在 550000 字符源和 schema2 pending 下直接 generic 两目录 params 编辑，candidate.pending 消失且 undo 空，实际无磁盘写。新增只识别当前同宿主固定官方 builtin.context.output@1.0.0（摘要 d43a10a8e6d035bfb27d6e83cb4d939c84d87bde2177e67a9384c145692b1607）的2–64 唯一节点与同一 directory 值，严格历史/pending前后保护，保持 name（文件基名）、其余参数、边、布局、非选区与正常单节点操作。目录字符串不规范化、不裁剪、不查询/创建目录或新增执行权限；空、空格、中文、UNC、相对路径保留，CR/LF/NUL及非字符串拒绝。共用原时间范围批量精确合同，旧 frame 纯合同通过。
- 真 Chromium158 最终双 DPR 通过：混合提示与空值不同，显式清空，真实 navigator.clipboard 写入及可信 Ctrl+V，合法 UNC/中文路径首尾空格原样保存，实际 CRLF/LF/NUL 到达原生 paste 并被拒、原值保留、Apply禁用、Enter零写、纠正后单次提交。实际一次 exact CAS、撤销/重做与同值零写，取消/选区变化/未应用父级参数/只读子图不写；真实409胜者保留、未选 sibling.name 假ACK保守待核对、切页往返的在途真实ACK与读回需重新确认，两个宿主与64/65边界；真实输出不存在、执行请求零、浏览器无错误。独立真实 close-admission 私有 freeze/在途写保护通过。新6项 Python 真实 public API/store 测试、pending/历史容量、两个 host、fresh持久化 undo/redo 均通过。
- [18轮普通手势实测](benchmarks/output-batch-0.1.114.json.gz)：100节点150边20组64注释，液态玻璃 DPR1，3+3 每种，同视口、初末相机、物理起点和输入完全一致。node P95 33.4→33.4ms/task1158.39→1097.32ms，pan33.4→33.4/task776.62→769.60，zoom50→50/task959.40→991.57。普通手势表现相当，采样RAF非物理呈现，不宣称普遍加速。
- 独立固定 EXE 研究增强匿名定位，仅诊断脚本变更。原25秒时限、fixed PE、启动flag/独立profile和自有回环监听器条件未改；缺监听、非回环、错误归属、进程退出、socket/进程树查询异常、端口在用和收尾失败分开，保留首失败而非被 finally 覆盖，隔离 blocked.json 仅安全分类与计数，不输出PID、端口、URL、用户路径、token或原异常字符串。Node/静态验证通过，实际Windows新分类待验。
- 官方 UI Kit 1.19.1 七文件构建 JS index-DSmgsiBT.js SHA256 ab7962dde51e17eeb2b24e40dd64ad67aa6682dcb3ecf86468c3dd5fb56bb05f，CSS index-BTkaHe3Y.css SHA256 0ed66327b453aa0e9c6cc50c3eda7076ca905ded4da0dcdd0f18c878ce7bbc1b；最终 109/109 Web/Node 入口通过（原画布手势、复合节点、真实父级与关闭保护、隔离 Blender 4.3.2 队列及 FBX/产物回归）；完整 Python 759 项（749 通过、10 Windows 专属跳过、0失败/错误，366.420秒）。固定 EXE 不变；[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53129374778)、[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53129374792)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53129374825)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53129374803) 四组常规CI通过。独立研究 [run53129374884](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53129374884) 实际 NO_LISTENER、24次轮询零监听、7自有 WebView2、固定PE未退出、正常收尾；无渲染时延结果。

## Unreleased · 复合节点只读检查（0.1.113-dev）

- 实际旧 0.1.112：持有真实 inspect 请求，切换到更新管理，释放原真实回执后返回时错误进入第1层只读子图，根画布应保持（旧预期0、实际1）。修复精确固定实例、清单摘要、投影模块/参数/布局和路径/版本、图和选择/相机/页面世代；只有仍属原视图且准确响应才进入，迟到错误同样不覆盖新视图。仅在显式只读请求期间订阅范围，普通指针无新增每帧测量。保留父层普通与类型化未应用输入，子层仅显示确认值；父层草稿未处理时禁止在子层切换/重新加载，批量提案和未知写入保持原护栏。原协议与执行权限不变。
- 真实 Chromium158 双 DPR 最终资源通过：实际被动切页往返、选择/相机、更改作用域、实际 busy 边界、嵌套进入/返回、父层无效草稿保留、批量取消、错误/篡改回执和真实409；inspect 零写。纯 exact scope/实例/投影合同通过，实际 Python 三种嵌套模板及四份官方示例共10个投影一致。
- [36轮普通手势实测](benchmarks/composite-inspection-0.1.113.json.gz)：100节点150边20组64注释、液态玻璃DPR1，真实64输入，视口、初末相机、物理起点/输入完全一致。node初3+3 P95波动，补至9+9 P95中位33.4→33.4ms/task1250.28→1235.30ms，pan3+3 P95 66.6→50.1/task894.77→915.76，zoom6+6 58.4→50/task1087.66→1115.15。保留统计波动，不称普遍加速或物理显示延迟。
- 独立固定 EXE 诊断新增研究脚本与路径限定 CI。固定 0.1.51-dev PE 摘要 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366 不变；仅 Windows Actions 隔离合成项目、专属 profile、显式回环调试并核验自有 WebView2 进程、精确资源版本/图/DPR/相机与可见窗口。对照三对原生 WebView2 与 headed Edge，采样可信 CDP 输入至首变化及 RAF/P95/TaskDuration、图提交和撤销/取消；身份或环境不符则明确阻断。Node 语法与 YAML 解析通过，尚无 Windows 实测结果；不调用真实用户电脑、不发布或更新实际 EXE，不称物理鼠标到显示器延迟。
- 官方 UI Kit 1.19.1 七文件构建 JS index-CKOJ8PJs.js SHA256 2735c34101789f9f971d6a959164841ea650a91fb4f5f65a9985f23ce27708fc，CSS index-yLY537sp.css SHA256 997f33a2f5070a3d95cc9090558cabe6b57f2b283616da107fa357edeb6390e8。最终 106/106 Web/Node 入口全通过（包含新双 DPR、原图与手势、关闭保护、实际隔离 Blender 4.3.2 队列/FBX/产物核验）；完整 Python 753 项（743 通过、10 Windows 专属跳过，0 失败/错误，349.081秒）。固定 EXE 保持；[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53123219265)、[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53123219271)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53123219301)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53123219279) 四组常规CI通过。独立研究 [run53123219284](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53123219284) 固定 PE 身份校验通过，但 smoke 在 native owned loopback CDP listener 阶段受阻、无性能数据，不据此推断桌面端时延。

## Unreleased · Alt 移动已有连接目标（0.1.112-dev）

- 真实旧入口只能从已连接 input 改来源或先断再接，现 Alt 可信 primary mouse 加精确 input/old raw tuple/source/目标规格及相机/图/主机/版本作用域，显式独立分支。原线/occupancy（含隐藏边）保持，预览从旧真实 source anchor 开始；仅不同空闲同 artifact 输入，原线、同端、自环、循环、错型、空白、只读、取消/失捕/缩放/旧作用域零写不弹旧菜单。使用现有原子两 operation、无新增后端 API/权限；冻结预期 exact graph/layout/module identity/revision/history回执，旧 CAS 冲突/假 ACK 保守挡重放，权威读回不把旧写当成功，被动切页保持新视图。普通非 Alt 手势无新增逐帧测量。
- 真 Chromium 双 DPR：真实鼠标与旧 source anchor、Alt提前释放仍保持手势、旧 line 保留到迟到 ACK、原生取消及已有隐藏占用/错型/自环/空白/原socket/只读零写；一次 exact CAS+undo/redo、真实竞争409、真写后错误ACK粘滞/明确读取、真实被动切更新页仍留新视图，双DPR通过。纯 exact scope/拒循环/operation/receipt 与旧 edge/visibility合同通过。
- [18 轮真实普通手势对照](benchmarks/wire-target-move-0.1.112.json.gz)：100/150 节点/线、20 组64注释、液态玻璃 DPR1，3+3 每手势、真实64输入、exact 初末相机、视区、物理起点和终点。节点 P95 33.4→33.4ms、task1372.18→1162.58；平移49.9→50、task871.88→798.56；缩放50→50、task1048.66→1029.04；普通手势表现相当，无泛加速声明。
- [独立 C 实验](benchmarks/note-render-c-0.1.112.json.gz)：原生 button style直接预览、真实双DPR三类旧ACK/当前拖动交叠、过期RAF与取消均通过；72轮实际 A/B（5/32/64 注释各3+3，普通节点/平移/缩放各9+9）note32 P95 33.3→16.8、note64 task882.82→671.48，但普通节点P95 33.4→50、task1241.07→1424.76，平移50→50.1、缩放66.7→66.7。C同样不合入，保留原渲染，不能说普通画布提速。
- [拖库滚动预算真实日志](benchmarks/wire-read-budget-0.1.112.json.gz)：.108、.111 Windows Edge旧测试嵌入节点阶段间歇等待不存在的兼容 HTTP 响应超时，同页面此前最少16次真实读取，12秒窗口内第17次按限额不会发出；这与失败吻合但无该次CI时钟证据，不误报确定根因。测试浏览器真实 fetch 时钟计数与实际网络一致，只在下一显式期望读取前等待最老槽位，不改生产16/12秒限制或原断言。真实 DPR1/2 常规过程分别18实际网络、窗口最多12（无等待）；独立故意填满16，额外尝试无HTTP/零写/无高亮，真实时间老化后第17次成功读取，记录一次约3165ms等待。新专项与原测试串行。官方 UI Kit 1.19.1 七文件构建 JS index-D6nnhl3w.js SHA256 c95d2e6baf04c1e668b7ba5bb744b1d1d66bf91a78a899a6f4993efd7c239015，CSS index-1Usi3PDq.css SHA256 b61de524ff6532147e88194449caadcf463ed2de9f3fb8d30be22745d4ad4c1e。最终 103/103 Web/Node 全通过（新 Alt 双 DPR、限流专项、原拖库/连线/取消/历史/关闭保护、真实隔离 Blender 队列与产物），完整 Python 753 项（743 通过、10 Windows 专属跳过、0 失败/错误，402.531 秒）。固定 EXE 保持；[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53116775595)、[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53116775630)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53116775636)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53116775727) 四组 CI 全绿；native 首次三项既有私有进程启动/收尾等待失败，原测试重跑通过，未放宽生产条件。

## Unreleased · 注释窗口变化与取消（0.1.111-dev）

- 真 Chromium 158 原 0.1.110 在拖动中实际 resize 后原生松手，发生 1 次真实 gesture-commit、1 次磁盘改动（预期均 0）；两种独立渲染试验同样复现，故原 actor 缺口，不是新渲染回归。修复仅原生窗口 resize/终点尺寸/DPR、真实精确 pointerId/native button/trusted 事件与点击作用域，保留原 note DOM/ghost、事务原子性和撤销。窗口或失捕获/模糊/取消后仅抑制真正迟到的同按钮鼠标 click，新 primary press清理范围；detail=0 键盘不吞。无每帧布局新增读取。
- 真实 Chromium 双 DPR 小图专项：resize 拖动与仅按下、Esc、真实 lostpointercapture、合成 blur handler 均零写且每项真实事件包含尾随可信 click，未误开编辑；随后新 click、Tab/Enter/Space 均正常；异 pointer/旧目标合成故障注入不称真实 OS 事件。成功真实 move-note 仅1 CAS+undo。三主题×双 DPR 大图（100/150/20 组与5/32/64注释）全部严格通过，含真实 resize 零写、原始纯文本/ARIA、其它DOM几何不变、真实 held ACK 与 409 胜者保留、撤销/重做。
- **不合入两个渲染实验。** 同官方 Kit、100节点150边20组、液态玻璃、DPR1、64个真实物理事件，exact viewport/相机/起终点一致，独占每模式3+3。[A](benchmarks/note-render-a-0.1.111.json.gz) 36轮，另外4个诊断独立构建：64注释拖实时 parent64→0、全行 style 4096→目标64；32/64注释 P95 33.3→16.8ms，但普通 node64 33.4→50.1ms，renderer task1589.03→2090.65。诊断显示普通节点两模式都只有groups64、无note行更新，不把相关性当根因。[B](benchmarks/note-render-b-0.1.111.json.gz) 无额外DOM的稳定注释层，36轮，32/64注释P95 33.3→16.8ms且task935.40→784.07、982.94→783.44；普通node64仍33.4→49.9ms/task1425.90→1693.22，平/缩约相当。两候选均拒绝，不引入组件层、不声称全局加速。
- [仅取消修复的36轮物理对照](benchmarks/note-cancel-0.1.111.json.gz)（各3+3，平移初3+3波动后扩到9+9）：note64 P95 16.8→16.8ms、task727.41→726.49；普通node50→33.4、task1609.77→1273.70；pan50→50.1、task866.27→880.39；zoom50.1→50、task1209.38→1219.78。说明普通手势没有持续明显退化，采样为RAF非显示器实际呈现、不能宣称普遍提速。后续仍需针对手感进一步测量。官方 UI Kit 1.19.1 七文件构建 JS index-Cbo4AkQa.js SHA256 84df448d0dbdb4c0c60401dcf69ce5f0550d9f7b231cf39b7329770b5ce3d70b，CSS index-DsZ3U0Ha.css SHA256 4903cee9011ae252f06078a1b2fe885e85f2b324b7bf42668e29b0842f668f61。最终 99/99 Web/Node 入口通过（新双 DPR 取消和真实大图、既有事务/关闭、真实 Blender 队列/单次运行与产物核对），完整 Python 753 项（743 通过、10 Windows 专属跳过、0 失败/错误，326.616 秒）。固定 EXE 不变；[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53109328252)、[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53109328237)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53109328210)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53109328224) 四组远端 CI 全绿，Windows实际新增注释测试全部通过，旧插线超时在第二次完整复验通过，未放宽生产限流。

## Unreleased · Web 后台独占暂存（0.1.110-dev）

- 实际原非 durable runner 在宿主进程内用 TemporaryDirectory(.zgy-export-*)；真实合成 CLI 子进程强制结束后旧 stage 残留，RunRequest.close() 只负责私有 profile。新路径只 Web Native 明确 opt-in、精确 Blender 单一 FBX / OBJ ref、空 options：父 exclusive mkdir + tokenized marker + 原始 root/stage/marker identity，固定内部 --managed-stage 无任意路径；子仅借用并原子不覆盖发布。root/stage 身份/reparse/marker/唯一预期正规文件及硬链接逐次核对，最多检查本次目录三项，不扫描旧目录、不递归删、不删最终产物。成功先移除 stage hardlink 再保留原 receipt 供原 witness 核对；明确失败/取消且无 final 才清除；未知、未确认退出、异常 spawn、任何归属/清理异常保留并禁止原任务重放，不新增哈希或导出权限。未声明同用户恶意 TOCTOU 防护。
- 实际 31 项新增测试（30 通过，1 Windows junction 仅 Windows 待验）：真实小型 Python CLI 子进程使用实际 runner / receipt，SIGTERM 忽略再 kill、正常成功、非零/零无回执、部分 publish hardlink、marker/目录替换、链接与未知；真实 HTTP 直接/队列成功、取消自动暂停后续、unknown 原队列项重试/移除 409 且重启字节不变。最初 QA 错把显式启动其他 pending 项认作重放，按原契约改测 unknown 原项（不改生产）。原无回执测试加强：明确失败无暂存、无回执未知仅留精确 marker，仍无最终 FBX。旧模式真实退出残留如旧、不扫旧文件。
- 真 Blender4.3.2 直接 FBX及重启后的队列 OBJ（真实 HTTP、真实 CLI、无需重放）验证父预留两个不同 token marker，结果成功时两个原暂存均消失、最终 nlink=1，原 artifact witness/源 SHA 不变；已有 8 项产物专项 7 通过、1 Windows别名跳过。原 run/queue/runtime/profile/batch/capture/video 合计 59 项通过，含真实 FBX 重导入选取对象、旧持久队列与拍屏不变。官方 UI Kit 1.19.1 七文件构建；JS index-EHJGsYQT.js SHA256 3233e31b477c5a52c6d957b4d96dcd4dfe04885b7b67fabf64aca1e6b5240333，CSS index-DsZ3U0Ha.css SHA256 4903cee9011ae252f06078a1b2fe885e85f2b324b7bf42668e29b0842f668f61。最终 94/94 Web/Node 入口全通过（新增真实 Chromium 队列 FBX 和产物校验，原单次运行/关闭/画布回归），完整 Python 753 项（743 通过、10 Windows 专属跳过、0 失败/错误，560.548 秒）。固定 EXE、协议、Kit lock 与适配器保持。[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53101433669)、[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53101433682)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53101433774)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53101433663) 四组CI全绿；Windows 3.8/3.12 和 Ubuntu 两套新真实进程暂存测试通过。

## Unreleased · 独立 Qt 宿主迟到回执（0.1.109-dev）

- 真实旧版 0.1.108 Qt5（认证 TCP、真实 ConnectionHub/QThread、原生 owner 队列）复现：工作流输出目录变化、对象检查请求相同，旧回执仍显示 Body 通过。纯合同另复现同对象帧参数改变与混入非 Blender 节点被静默忽略。
- 共享精确语义包含有效节点 ref/params、完整真实边、固定复合清单；仅忽略顶层坐标与标题、边顺序。同对象但语义改变要求重新核对，拒绝混合 DCC；结果绑定选中配对 ID、宿主、endpoint、DCC 版本、能力、选区世代及原快照，切换 A→B→A 仍使旧回执无效。刷新允许重读忙/断开的原连接，但回执必须仍属同配对且已连接；迟到成功/错误、重新配对及 attach 均保留真实新选区。快照摘要不代表网格内容版本，每次实际查询。无协议、SDK、模块权限或执行改变。
- 32 项纯合同通过；Qt5/Qt6 各 6 项真实测试通过，含新认证合成宿主竞态、原 monitor、MayaReader 合成帧预览，以及 Blender4.3.2 原生对象/报告/帧预览（图及场景不改）。最初复合测试夹具 shallow document 误修改两个对象，校正为独立深拷贝并断言两个 digest 确不同后两 Qt 通过。无真实 Maya 执行。官方 UI Kit 1.19.1 七文件构建，JS index-CoHiymrV.js SHA256 bf6a5b7bd9aaf4856103b8d44f53dbd6f0579dbe3533bb9fa48f1ef400a1ae7d，CSS index-DsZ3U0Ha.css SHA256 4903cee9011ae252f06078a1b2fe885e85f2b324b7bf42668e29b0842f668f61。最终 92/92 Web/Node 入口全通过（含原画布、关闭保护及真 Blender4.3.2 FBX 单次确认、源未变）；Python 722 项（713 通过、9 Windows 专属跳过、0 失败/错误，339.721 秒）。固定 EXE 不变；[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53096772463)、[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53096772455)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53096772454)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53096772495) 四组 CI 全绿；真实 Windows Qt6 job 164420423734 新迟到回执入口通过。

## Unreleased · 全部端口信息（0.1.108-dev）

- 已有「连接一览」默认收起，打开首屏仍是原连接视图；切到「端口」才读取当前定义及原始 graph.edges，包含未连接输入输出。官方内置55模块只在 exact ref/规范端口/固定 pin 对应时提供已知名称中文，所有类型/完整机器 ID/artifact 原样展示；未知名称/类型不猜测。输入必需/可选依据显式 boolean，缺失未标注，输出不强称必需。连接数按 exact direction/name/四元组全图统计，画布筛线不影响；错误节点/重复端口/错线保守拒绝投影。方向独立每16条分页，多选仅当前节点、只读复合当前层，文字原生可选复制，Ctrl+Z/Y 不触发工程历史；原定位/插入/断开逻辑不变，不新增画布 tooltip/端口 DOM 或上游权限。
- 纯合同 55内置 definitions + 150 fanout + 各边界和独立输入输出，geometry/params getter 抛错证明无坐标或属性订阅；真实 fixture 经合法 GraphAuthoring/ModuleLibrary pin 安装 7节点4边和2 manifests，包含 exact 同名输入输出、18/18 分页，真实 Chromium DPR1/2 对照 99 fanout、隐藏不相关线、必需/可选未连、同名端口、readonly 两层、原生 Tab/Enter/复制和实际历史保护、原连接定位/插断与数据不变均通过。实际模块 schema 限定10类 artifact+布尔 required，未知类型/未标注只由纯合同测试，不冒充合法安装。原连接一览、连线筛选、专注模式真实回归通过。
- [9轮实际物理 A/B 样本](benchmarks/port-overview-0.1.108.json.gz)：Chromium158、100节点150边、液态玻璃，同 viewport/原背景/初末相机/真实物理起终点和端点误差，64 drag/64 pan/32 wheel，独占无 trace；baseline3/default folded3/ports on3。默认 P95 med33.4→33.3、50→50、33.4→33.4ms，累计 renderer task2552.92→2509.20ms，表现相当；选择显示端口3轮33.4/66.6/33.4ms task2639.37，平移小样本波动，非普遍加速。三个模式端口结构行/文本 mutation 均0，rect reads0/0/32、相邻 SVG更新次数与原CAS/undo相同。
- 官方 Kit1.19.1 七文件正式 build，JS index-Dpgg020m.js SHA256 87d2dadcd2da73ca58c51f87c4cd898c01ccd420245411912529b25332bc8a29，CSS index-DsZ3U0Ha.css SHA256 4903cee9011ae252f06078a1b2fe885e85f2b324b7bf42668e29b0842f668f61。固定EXE无改动。最终正式资源 92/92 Web/Node 入口全通过（含两纯合同及真实双 DPR 端口核对、原画布及关闭保护、真实隔离 Blender4.3.2 FBX 单次确认和源文件未变）；Python 714 项（705 通过、9 Windows 专属跳过、0 失败/错误，335.941 秒）。[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53092792626)、[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53092792695)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53092792561)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53092792622) 四组远端全绿；Windows Edge 双 DPR 新端口测试首次通过，旧嵌入模块拖线测试首次等待 insert-choices 超时；第二次 164411192313 全部通过，未改测试条件。

## Unreleased · 画布专注模式（0.1.107-dev）

- 会话内显式隐藏/恢复两侧面板，保留 DOM、搜索输入、滚动、选区与真实端口不变；只修改当前视图。默认关闭，标题旁原生按钮可用鼠标/键盘，窄屏图标保留可访问名称。旧 viewport client 尺寸、真实 pan/zoom 算世界中心，刷新 CSS 后 nextTick 核当前 graph/workspace/host/detail/revision/page/root/viewport/cameraEpoch/pan/zoom/mode，基于新尺寸一次计算新 pan，保持缩放与世界中心；若作用域旧不跳到过期相机。进入需空闲、无未确认/草稿/手势/批量提案，恢复在未知/未确认时仍可显示侧栏，不写、不重播或自动读取；实际手势/写入/冻结期间禁缩放视区。保留选中边、Del、现有小地图和连接一览。
- **真实窄屏缺陷**：初次 320px 宽挂载测旧布局 canvas client 128×0（工具条/选区按钮逐行换行占满高度），专注按钮 y803 超出740px高屏，无有效中心，禁止跳转。<=480px 将 canvas-toolbar/selection-tools/compose-bar/footer 改为可横向滚动、不挤满画布高度；未删除任何命令，真实 Tab/焦点可达末尾隐藏命令并滚动，恢复原响应规则。真实 DPR1/2 在1900/1000/740/320 复验侧栏 DOM 引用、搜索、滚动、正负坐标、.25/1/2.5、端点误差<2px、组注/地图/嵌套只读、实际 Del/undo、冻结与未知回执及未知下恢复 UI。QA 原 readiness 用可见侧栏按钮，专注时实际 DOM 隐藏；改为明确 includeHidden:true 核查同一真实按钮已 enabled，原事务/字节/未知证据不放宽。最终标题位置实际 DPR1/2 专项及原历史、未知回执、关闭保护全部复验通过。
- **拒绝默认在底栏放新增控制。** [54 轮物理原始对照](benchmarks/canvas-focus-0.1.107.json.gz) (Chromium158、100节点150边、液态玻璃，同 viewport/camera/背景/物理起终点、实际64 drag/64 pan/32 wheel)。首次底栏27轮 baseline12/off12/on3，默认拖/平/缩 P95 med41.7→33.4、58.35→66.65、33.4→41.65ms、累计 task2856.70→2939.86，缩放及平移小样本退化；改为图标题旁固定控制，避免跟随底栏缩放文本更新重排。最终标题27轮 baseline12/off12/on3，默认切换未开时实际 viewport 1336×811.375 完全相同，P95 med33.4→33.4、50.1→58.35、33.4→33.4ms，累计 task2840.61→2797.08；平移 P95 仍有波动，不能声称等价渲染普遍加速。ON3 实际宽度1878（同高度，+542px、+40.57%），P95 med33.3/50/33.3，但视区、物理起点不同不作为等价加速证据。默认和启用每帧 rect reads 0/0/32，真实提交与撤销、端点核验及原作者请求不变。
- 官方 Kit1.19.1 七文件最终标题构建 JS index-D0aXISwB.js SHA256 137d606488e29a3641d791672451d24e3879d4cb0d01aa02730abf5f5f9954b7 CSS index-DW6OBpJf.css SHA256 109901458be3cc4a372e7145fdea19e60df691d9bc15ff648133e1d21e016018；固定 EXE 保持。正式资源 88/88 Web/Node 全通过（含新增专注合同与两DPR、原关系定位/小地图/连线筛选/原生输入/关闭保护、真实隔离 Blender4.3.2 FBX 单次确认、源不变与产物核验）。完整 Python714（705 通过、9 Windows专属跳过、0失败/错误，338.177秒）；[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53088922498)、[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53088922479)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53088922492)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53088922703) 四组远端 CI 全绿；Windows Edge 164395680960 真浏览器合同与双 DPR 测试均通过。

## Unreleased · 按需显示选区连线（0.1.106-dev）

- 默认全部，筛选 computed/token 不订阅图结构；持久拓扑、端口 occupancy、全部端点几何始终使用原数组。只在用户显式切换且节点选区非空时过滤 keyed SVG，任一端属于选区、确切已选边、正在连接端相关边及插入/替换确认的旧边仍可见；无选区、封装或活动身份未知保守全部。隐藏边无可命中 SVG；原连接选择/插入的实际事件还检查当前可见成员，默认不增加这次筛选。模块库只在启用模式的 pointerdown 核已显示 DOM exact keys 与 scope token，选择/模式变化、旧 read 或跨工作区退役在途操作；隐藏位置最多普通 add，不允许 splice，旧端口替换仍用完整图。原连接一览/小地图/只读复合依然读取全拓扑，不改工作流或历史。
- 真实 Chromium DPR1 首批检测发现 QA 把点击组标题当选组（实际原生弹编辑对话框），改用真实编辑取消并核按钮守门及原选区。水平 SVG g 的外框可零高度，Playwright toBeVisible 返回 hidden，实际替换原连接的 g/path 已存在；测试核原生 hit path 的 d、长度、CSS display/visibility，不以 g 高度代替几何，原绝对无命中/遮挡约束不放宽。修订后 DPR1/2 真实模式测试、真未知断线四回执、原模块库真实拖入、原连线替换/CAS、连接一览与只读图均通过。完整正式版本专项复验通过。
- [27 轮原始物理对照](benchmarks/wire-visibility-0.1.106.json.gz)：实际 Chromium158、100节点150边、液态玻璃、同 viewport/背景/初末相机/物理起点与终点/端点误差，64 drag/64 pan/32 wheel，独占无 trace。前 9 轮三模式, 之后补充 18 轮默认路径，baseline12 与默认 all12，实际都显示150线，拖/平/缩 P95 中位33.4→33.4、83.35→66.7、50→33.4ms，累计 renderer task 3204.81→3001.17ms；不把小样本波动解释为画布等价加速。主动选区3轮实际仅8/150条可见，P95 中位33.4/66.7/33.4ms、累计 task2776.36ms；这是减少视觉绘制，不等价于原150线的加速。拖/平/缩 DOM rect reads 0/0/32 不变，拖动相邻实际 SVG 路径写次数960/0/0 不变；源选择、真实输入、移动提交一次及撤销保留。
- .105 Windows Web 旧12分钟 job cap 到期取消，新增功能真测试均通过；.106 将整个 web-preview job cap 调整为25分钟，保持原每个测试/断言/单项等待机制。官方 Kit1.19.1 七文件正式构建 JS index-D3bbITBU.js SHA256 9e5f14ce9a8be4a18c1af9581709e6357fb931ddd0f7a7efd8ea350ec0b48cff，CSS index-IkxSBvVf.css SHA256 df07754815b3a3383c1898c664eab0ce8aa1ffebe86f73eb0da49c571695914c。固定 EXE 不变。正式资源 85/85 Web/Node 全部通过，包括真实隔离 Blender 4.3.2 FBX 确切单次启动、来源不变/产物核验，既有小地图、连接一览、Del、批帧和原生关闭隔离；完整 Python 714 项（705 通过、9 Windows 专属跳过、0 失败/错误，402.631 秒）；实际 [contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53083051661) 8/8，Windows Edge164377044448 新线筛选两合同与真实 DPR1/2、原 Web 全量通过，25分钟时限补齐 .105 尾项；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53083051663)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53083051635)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53083051671) 全绿。

## Unreleased · 连接一览与直连定位（0.1.105-dev）

- 属性面板「连接一览 · 上下游」默认收起，无结构数据读取/卡片 watcher 或行 DOM；用户明确打开后每方向前三条，单向16条分页，精确对端名称/ID与两端真实端口、完整ID可用原生文字选择复制；长名截断保留完整 title。多选可看当前节点但不可定位，当前只读复合层同样支持。原插线/断开按钮不变。定位是可信按键/点击，捕获 graph/workspace/host/revision/detail/viewport/row 的精确连接四元组和原节点身份，当前仍单选且无未应用参数、批量提案、未确认写入、冻结或拖动/连线等手势，实际 DOM 量测目标外框并保留缩放、更新 cameraEpoch 与明确选择；不写入图、撤销栈、磁盘或作者请求。
- 独立 QA 真实 Chromium 首轮发现 selectable ID 文本 Ctrl+Z/Y 走旧全局历史快捷键（实际既有断开产生 undo 后，ID 聚焦 Ctrl+Z 改写 workspace 原始字节）；限定文本区域快捷键，真实回归及主动按钮撤销均通过，完整原始历史数据仍核对。DPR2 首次物理滚轮 .25→1 实际只达 .5，修订测试按真实达到倍率校准滚轮再输入，断言未放宽；真实 DPR1/2（100节点150边、99 扇出逐7页、负坐标、0.25/1/2.5、原生Tab/Enter、嵌套只读、无导航写）、冻结、真实批量409与剪贴板未知回执通过，默认收起最终正式产物真实复验同样通过。
- **拒绝初始默认展开。** [21 轮可复验原始样本](benchmarks/connections-0.1.105.json.gz)（Chromium158、100节点150边、液态玻璃、同 viewport/camera/物理起点/实际拖动终点、64 drag/64 pan/32 wheel、无 trace、独占）。初始默认展开3+3：拖/平/缩 P95 中位49.9→66.6、66.7→66.6、33.4→50ms，累计 renderer task 3073.01→3149.48ms；虽然卡片结构变更与额外 DOM rect reads 为0，但拖动和缩放退化，不能默认合入。最终 session opt-in：独占额外15轮（baseline6、off6、on3，前9轮交错，后6轮补充默认路径）。baseline→off P95 中位33.3→33.4、58.35→50.0、33.35→33.4ms，累计 task 2560.27→2571.16ms（+0.43%，相当）；开启卡片3轮为33.3/66.53/33.4ms、2342.76ms。相同 viewport/背景/原节点坐标/物理输入/原初末相机与实际端点均相等，结构行 mutation 0，DOM rect reads 0/0/32 不变，原 SVG 路径写次数960/0/0 不变。小样本开启后平移 P95 有波动，不将功能定位视为物理渲染加速，不宣称总体60fps。
- 官方 Kit1.19.1 七文件正式构建 JS index-KdU05LuL.js SHA256 162c113ac5c156eed70294557eec58d07513831c0f069ade73c0bd09acff83c6，CSS index-kB7FmrHU.css SHA256 911aea9a5fdf4c4d057fe6fcb3b76b7b1d7043cdee874f8dbfbd207d5d257c3f。正式资源 81/81 Web/Node 入口通过（含新增 DPR1/2、原真交互、冻结、批帧、剪贴板未知回执、强制 CRLF 和真实隔离 Blender4.3.2 FBX 确切单次启动、来源不变和产物检查）。完整 Python 714 项（705 通过、9 Windows 专属跳过、0 失败/错误，333.880 秒）。远端 [Windows Edge](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53077730735/job/164359979471) 两新合同与实际 DPR1/2 全通过；contracts 其余7/8 job 成功，web-preview 在最后 progress-authoring 步到达旧12分钟 job 时限取消（日志开始 02:45:03.853Z、取消 02:57:03.468Z），并非新增测试失败。其他 native/host/Web 三组成功。下一版扩大整组时限但不放宽单项测试。固定 EXE、UI Kit pin 不变。

## Unreleased · Maya 场景 FBX 只读帧范围（0.1.104-dev）

- 独立 Qt 已明确配对的 Maya 场景 FBX 固定模块，沿同一宿主的唯一 scene source 和真实时间 wire、复合 flatten 路径核对帧范围；未接 timeline 或值为空使用当前宿主播放区间。含首尾帧数、FPS 和播放时长，不是实际导出耗时；区间超出提示而不裁剪，整数/上下界/逆序/分数严格拒绝；Maya 负帧仅依据现有执行器整数规则，Blender 负起始帧仍拒绝。只支持确切场景 FBX，selection-FBX/Hair、混合 DCC、错来源、顺序复合均非本轮能力。
- 连接 record 的 ID/host/endpoint/capabilities/paired、fresh snapshot 完整读回与规范图语义共同绑定预览；顶层坐标/名称不改变时间语义，节点、连线、参数或复合定义变化不能显示旧结果。独立 QA 进一步实测发现迟到读取会重新选择旧宿主（真实 Qt5 assertion late read reset the newer host selection 失败）；先核对当前选中连接，保留新选择并要求重新读回；复验不丢选择或显示旧结果。无新 RPC、场景写入或导出能力，原 Blender 对象检查权限不变。
- 真实本地 Qt 5.15.15 / PySide2 5.15.16 及 Qt 6.8.3 / PySide6 6.8.3 各三入口通过：独立 StudioWindow 实际菜单→BridgeMonitor / QThread / 本机认证 TCP，合成只读 MayaReader SDK-shaped 查询与真实线程检测；切换/重配/陈旧图、场景/选择/时间变化、断开及负帧，原多宿主监控和真实隔离 Blender 4.3.2 帧范围读取（graph/scene 不变）。纯时间合同 18 项全部通过。真实 Maya SDK/插件或 Maya FBX 产物未测试，Web/固定 EXE 暂无此入口。同步新增 Windows Qt6 与跨平台纯合同 CI。全 Python discover 714 项（705 通过、9 Windows 专属跳过、0 失败/错误，350.568 秒）；官方 Kit 1.19.1 七文件构建 JS `index-SKdfZOzE.js` SHA256 `f6b79c6af87a8fdacb27f3610d6f44b748ffca3a9003078dcd4d10dbf776ca82`，CSS 同 .103。正式构建六项 Web/Node 入口（小地图合同、真实 DPR1/LF 和 DPR2/CRLF、预览、私有关闭、相机）全部通过。固定 EXE 未变。0.1.104-dev [contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53072559179) 8/8，实际 Windows Qt6 新专项目164343214049 与跨平台纯合同通过；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53072559188)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53072559257)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53072559226) 全绿。

## Unreleased · Windows 小地图审计测试（0.1.103-dev）

- 0.1.102-dev [远端 Windows Edge](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53069269790/job/164332701148) 的小地图合同通过；真实 authoring 测试经过点击定位、缩放、取消、捕获丢失、连线、复合只读与零小地图写入，并取得粘贴 HTTP 200 后，严格原始字符串断言读到 `maya-fbx\r\n` 而期望 `maya-fbx\n`。这是 Python 文本日志的 Windows 原生换行差异，不是已证实的小地图业务故障；测试当时未继续到撤销。
- 测试专用审计生产明确采用 LF，可显式注入 CRLF；读取严格检查恰好一条粘贴、两条含撤销的工作区 ID 并校验完整原始换行，不放宽额外写入、原图及布局恢复、受保护交互或 CAS。CI 新增 DPR2 强制 CRLF 的真实 Edge 入口。Linux Chromium158 使用 .102 正式资源通过 DPR1/2 × LF/CRLF 四种真实组合及小地图合同；正式 0.1.103-dev 官方 Kit 1.19.1 七文件构建，JS `index-DfDYpHys.js` SHA256 `8d4787de804eccc3770818e2fdf4f808dfbe7694769db5712c3a7b444cf75b71`、CSS 与 .102 逐字节相同。正式资源再验证小地图合同 + 四种真实组合、剪贴板、相机、库拖线、私有关闭冻结、普通预览，共 10 个 Web/Node 入口；固定 EXE 合同、Web 资源发行与资源版本测试共 11 项全部通过。.102 其余三组远端 CI 成功、contracts 仅此 Windows 换行失败；.103 [contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53070559177) 8/8，真实 Windows Edge [164336819816](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53070559177/job/164336819816) 小地图合同/LF/DPR2 CRLF 全通过、private close 成功；[原生](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53070559145)、[宿主](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53070559106)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53070559109) 全绿。固定 EXE 与业务源码保持不变。


## Unreleased · 可折叠小地图与相机导航（0.1.102-dev）

- .101 actual main `2c0b14b` 四组远端 CI 全绿：[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53063443065) 8/8，实际 Windows Edge164313710774 snap 两合同及真实 authoring 成功，private close164313711007 成功；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53063443080)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53063443058)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53063443079) 成功。
- 当前层小地图默认收起、底栏按钮不增原 viewport 高度；展开才在既有投影采集实际节点宽高，固定 world bounds+48，静态合并 SVG path 与 O(1) 相机 marker，摄像机不推大模型边界，不随相机重新遍历节点。仅可信主按键短点击（4px以内）或明确键盘 Enter/空格居中改变 pan 与 cameraEpoch，不改变 zoom/节点及连线选区/草稿/历史；Esc、缩小窗口、切换工作区或图层自动收起，当前复合只读图可独立展开，极远视野明确提示。无拖动地图及逐指针 rect 测量，letterbox/outside 拒绝；地图遮挡区禁止放置节点，不能污染内部剪贴板锚点；不把 wheel/dblclick/rightclick 传播到画布。未成熟的官方 Kit 组件动态 bounds 鼠标反馈方案未接入。
- 初次实际 Chromium 的 marker 测试用了含小数的外部 rect 宽度，现有相机与地图使用真实 clientWidth/Height 整数内尺寸，出现0.68世界单位差；修正实际测量口径，未放宽断言。另真实捕获取消发现 pending capture 在触发 gotpointercapture 之前 release，浏览器不发 lostpointercapture，1px真实物理释放仍错误导航（诊断实际相机 x 2618→2584.61）；产品补 pointermove/pointerup 确认仍持有 capture，退役无捕获意图，未改其他手势。DPR2 真实 wheel 缩放从 .25 首次只达 .5，测试用实到比例校准下一次 wheel，仍实际达 .25/1/2.5，未伪造相机。实际两 DPR、零地图写入/选区保护、物理CTM点、letterbox、外部/释放/拖动/捕获丢失、wheel/right/dblclick隔离、边选区、键盘/只读/窄屏、节点库遮挡及内部剪贴板锚点回归全部通过。真实 private close、原 library-wire-drop/clipboard/camera 回归通过。查看真实面板截图确认尺寸与内容可读。
- [真实 9 轮性能对照原始数据](benchmarks/minimap-0.1.102.json.gz)：Chromium158、100节点150边、液态玻璃、同一 viewport/camera、物理起点、实际64 drag/64 pan/32 wheel，三组背景/终点一致。baseline→default off P95中位 drag50→50、pan66.7→66.8、zoom50→33.4ms，累计 renderer task中位2958.92→2544.97ms，无地图DOM/静态或marker更新；不宣称整体提速。off→on P95中位 drag50→33.4、pan66.8→66.7、zoom33.4→33.4，累计 task2544.97→2711.77ms（+6.55%），pan/zoom task934.76→1224.49/607.54→708.95，开启地图有可见 CPU 成本但本样本帧间隔未明显恶化。drag/pan DOM reads0、zoom32一致，pan/zoom静态 path/viewBox更新0、marker128/128次每轮，关态均0；不是总体60fps保证。仅保留默认收起的明确 opt-in，不自动展开。
- 正式官方 Kit1.19.1 七文件 build，JS `index-CI5YGA0W.js` SHA256 `0ae2bc9e27a2884e0fe80ceabb74bcc28948375fe7b3bec51a5608840151a06a`，CSS `index-BKVmyRM9.css` SHA256 `a656bf9891c4728e7e7afc044e00be57b1f5a8753b76a9f49389524c162e2700`。正式 76 个 Web/Node 入口全部通过，包括 minimap 合同和真实双 DPR、原 73 项基线、真实隔离 Blender4.3.2 FBX 单次确认执行、源文件不变和产物校验；Linux 完整 Python 702 项（693 pass、9 Windows 专属 skip、0 fail/error，348.392秒，实际隔离 Blender4.3.2）；Windows远端CI待复验。固定EXE不变，无Tag/Release。

## Unreleased · 可选坐标吸附与世界网格研究（0.1.101-dev）

- .100 actual main `1c3834c` 四组 CI 全绿：[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53057434041) 8/8，Windows Edge job 164293985698 LF/强制 CRLF 两项及 batch contract 成功，private close 164293985614 成功；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53057434048)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53057434149)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53057434074) 成功。
- 默认关闭的会话级「坐标吸附」只在真实节点/多选/组标题按下时冻结；用被按节点或组成员左上坐标一次捕获基准与成员边界，20 世界单位最近倍数、半格向正无穷、未移动轴及回原点精确零、不反方向跳动。所有成员共用一个 delta、保持相对距离，边界越界整笔恢复。不改默认拖动公式、键盘微移、注释、库放置、相机/连线或普通手势，沿原真实 pointerup、FIFO、一次撤销及取消保护，无新增逐帧 DOM 读取。初版测试真实 CDP mouseMoved button:none 触发 lostpointercapture，不是产品拖动失败；改持有左键时传 button:left，并以原始日志核对真实 pointerdown/capture/move/up，未改业务以通过。真实 DPR1/2 负坐标、0.25/1/2.5 倍率、真实末次释放、反向原点/无移动、Esc/捕获取消、FIFO 前 ACK 延迟、组相对位置及单 CAS/undo/redo、旧默认路径、库摆放与 freeze 均通过。
- **拒绝动态世界网格渲染。** [33 轮实际原始样本及候选源码](benchmarks/coordinate-snap-research-0.1.101.json.gz)，真实 Chromium158 100/150 图、液态玻璃同相机/viewport/拖动原点，64实际drag move、64 pan move、32 wheel，测试独占、无 trace。原正式 baseline→初版默认 off 三轮对照，拖/平/缩 P95 中位33.4→33.3、66.6→50.1、33.4→33.4ms；累计 renderer task 中位2780.85→2772.30ms，背景19px、坐标/路径及实际事件完全同，不宣称全面更快。原启用动态网格的相机中位 P95 pan100/zoom66.7 vs off50.1/33.4。独立 3+3 direct paint vs 同原图层：pan P95 83.4→100、renderer task989.48→1561.05ms，拒绝。SVG tile vs 原图层 3+3：pan P95 83.4→83.3、task1566.57→877.82，但未改善帧间隔；不透明 SVG vs 透明 SVG 3+3 pan P95 83.4→150/task942.59→1106.46，再拒绝。原背景仍是固定屏幕点阵，并非世界网格；最终选用纯坐标吸附、不新增动态背景层或视觉开销。
- 最终纯坐标模式候选独占 off/on 3+3：两模式背景/相机/viewport/物理起点一致，拖/平/缩 P95 中位33.4→16.8、50.1→50、33.4→33.3ms，camera renderer task 844.22→851.41、652.62→659.12ms 基本一致；drag task1033.22→229.97ms 是量化导致实际 SVG 路径更新960→144 的代价差，不能解释为一般渲染性能提升。drag/pan DOM reads 均0、zoom 均32；64/64/32真实输入、一次真实移动及 undo、独立相机终值、真实端点均核对。中位数仍不能保证每帧16.7ms，未宣称达到总体60fps。
- 正式官方 Kit1.19.1 七文件 build，JS `index-C_yqzjfO.js` SHA256 `a5d5d7443421c7faa54b36614e5d61d5acc89869d1276c77ba5c9f9b5b00cdfc`，CSS `index-DavxPiAk.css` SHA256 `05c25ed6ec1d59fe6c842f0fbea1ec14c06a7ba07be09a47cf49f74d71358e39`。正式 73 个 Web/Node 入口全部通过（含 2 snap 合同、双 DPR、坐标吸附开启的真实节点库放置、强制 CRLF 批量帧、原67入口及真实隔离 Blender4.3.2 FBX 单次确认执行、源文件不变和产物校验）；Linux 完整 Python 702 项（693 pass、9 Windows 专属 skip、0 fail/error，439.653秒，真实隔离 Blender4.3.2）；Windows 远端 CI 待复验。固定EXE不变，无Tag/Release。

## Unreleased · Windows 批量时间范围审计测试（0.1.100-dev）

- .99 远端 [contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53056131288) 7/8 jobs 成功；实际 Windows Edge job164289766225 的 `frame-batch-authoring.mjs` 在第 26 行第 235 列的真实写入审计计数出现 0≠1。该行之前已断言实际 HTTP200 与一次 edit 请求；该项未完成最终图/历史断言，不将其报告为 Windows 业务通过。审计 Python 文本文件默认 Windows CRLF，旧 JS `.split('\n')` 后按严格 id 比较会保留 CR（实验旧计数 0、新计数 1）。修正仅测试生产者固定 LF（显式测试可强制 CRLF）、消费者同时识别 LF/CRLF，保持原有精确请求数、原子写次数和完整磁盘/回执/撤销断言，Windows CI 添加强制 CRLF 真实用例，业务源不变。
- 实际云端 Chromium158 真实 Python 审计强制 CRLF、启用隔离 Blender4.3.2 运行面板的批量完整用例 1/1；默认 LF DPR2 1/1，三主题、真实 409/已写伪回执、一次 CAS/undo、旧图保护均通过；frame-batch Node 合同和 private close-admission B/C 真实冻结回归通过。10 项 targeted Python（frame batch、topology move、edge disconnect history）全部通过（5.244秒）。此前 .99 全量 67 Web /702 Python 已通过；此修订仅测试、文档、版本和对应 Web 构建快照，不重复声称新版本全量实测。实际 Windows 再验待 CI。
- 官方 Kit1.19.1 七运行文件构建，JS `index-YBt7qZmg.js` SHA256 `dbee9d1f0c48207cee33dc8fb61e9de91a81d1cb27a78b1c2c2e7015c7103e17`，CSS `index-BSLJ77HT.css` SHA256 `8195d2cec17338c68b5515d106de5aae0f7091cc11bf11650f645cfdb3357e3e`（CSS 与 .99 完全相同）；固定 EXE 不变，无 Tag/Release。

## Unreleased · 固定内置时间范围批量编辑（0.1.99-dev）

- .98 actual main `3b5af69` 四组远端 CI 全绿：[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53050846668) 8/8，实际 Windows Edge 164272595121 topology/readback 三步通过、私有 close 164272595502 通过；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53050846717)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53050846693)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53050846684) 成功。
- 固定两个宿主内置时间范围模块（同精确 ref、固定 snapshot pin、rootSpecs 权威字段，非复合）、2–64 个显式选中唯一节点。混合值无默认覆盖，单值亦需明确选择；仅真实点击应用，Enter/失焦/切选区/Esc 取消或不提交；全相等零写。已有单节点自动保存不改。独立提案阻止旧图预检/导出/新后台任务及普通结构编辑，既有队列读状态/管理不变。
- 精确批次 2–64 个唯一 params ops，同内置 ref/宿主/frames 字段/合法一致值，包含已相等的选中节点；服务器若存在 pending 草稿或 legacy 容量不能保留新 undo 则在原子保存前拒绝；旧单节点和普通 params 行为不改。完整图/布局/模块/host/revision/undo 回执 immutable，真实冻结或被动切页时已受理成功不误报。未知原工作区独立记录意图，Esc 不清、不重播；同 workspace/host/scope 权威只读 shape 校验联合原 frame/topology guards，读回仅报告当前匹配计数，不将其当作历史某次提交已成功的证明。
- 真实 Chromium 初版实际 DPR1/2、隔离 opt-in 运行面板、2/64节点、mixed 无默认/单CAS/undo/redo、all equal/普通无效输入/拓扑未知/合成事件拒绝、真实 409/已入盘伪成功/wrong-host 或 shape 不解锁、真实读回、passive ACK/旧单帧自动保存均通过；private 冻结与帧/拓扑原回归通过，7 项 targeted Python（四项 batch 三项 topology）通过。正式版新增主题token交互样式，真实批量控件三主题双 DPR 外框/取消检查通过，未新增全局动画。
- 正式官方 Kit1.19.1 七文件构建，JS `index-Cwx45IiT.js` SHA256 `15e4107ed63581ea3359ac6557e05fe95c84f8410554509a9413329f1892d933`，CSS `index-BSLJ77HT.css` SHA256 `8195d2cec17338c68b5515d106de5aae0f7091cc11bf11650f645cfdb3357e3e`。正式 67 个 Web/Node 入口全部通过，包括批量合同、真实运行面板和双 DPR 三主题、原63入口及实际隔离 Blender4.3.2 FBX（仅一次启动、源文件不变、产物验证）；Linux 完整 Python 702 项（693 pass、9 Windows 专属 skip、0 fail/error，343.576秒，实际隔离 Blender4.3.2），Windows 远端 CI 待复验。固定 EXE 不变，无 Tag/Release。

## Unreleased · 选区拓扑排列与权威读回（0.1.98-dev）

- .97 actual main `0e8c09b` 四组远端 CI 全绿：[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53046580292) 8/8，实际 Windows Edge 164258585997 的 frames 合同和 authoring 通过，私有 close 164258586455 通过；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53046580455)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53046580344)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53046580364) 均通过。
- 显式 2–64 个选中节点且存在内部有向边时，使用稳定 Kahn 最长路径层级，去重平行端点，弱组件分区。实际节点外框与固定障碍（非选节点、便签、未受影响分组标题）两次命令级测量必须一致；外框变更、循环、碰撞、过期均拒绝，不自动换位置重试。保留当前相机、非选坐标、连线、参数、注释与分组记录；受影响分组外框随成员派生，不宣称线或受影响组标题避障。重复无变化不写，原六种外框对齐/等距保持。
- 1–64 个唯一坐标 move 单 edit CAS，完整图/布局/模块/宿主/新修订、undo/redo 回执明确；已入场有效 ACK 不依赖 live freeze 或被动切页。未知仅阻原工作区再次拓扑排列，显式同工作区/宿主完整读回形状及内部一致性通过后才采用，不自动重播。与帧范围双阻断共享同一真实读回且各自核对、不清未确认字段。读回形状不能替代后端完整模块语义或签名校验。后端若实际纯 move 变更无法保留新撤销记录，整笔原子拒绝；旧非 move 历史策略不改。
- 首次真实 Chromium 测试固定便签位置覆盖了源节点标题，无法物理点选；仅修合成测试便签纵坐标，仍实际压住目标外框而不遮原标题，生产不改。真实正常构建 DPR1/2 全过：2/64 节点、分叉汇合/弱组件、尺寸实际变化二次测拒绝、固定障碍、循环、零写重复、单事务 undo/redo、真实 409 和已入盘伪成功，错宿主/坏形状读回不解锁，正确读回恢复。真实帧草稿与未知拓扑交错：无效帧不清，真实 409 后同一合法读回保留待确认帧，修改后一次保存可撤销；被动更新页延迟准确 ACK 不误报。隔离真实 close admission B/C、原六对齐及帧范围回归通过；后端轻量 6 项通过（legacy 2/3 历史容量、普通 batch、64 上限；旧断线三项）。
- 正式官方 Kit1.19.1 七文件构建，JS `index-DXcfxfXB.js` SHA256 `f11e05bd1c65809d474a19aadde5a9986414d49196643d41b1f823ec712159ca`，CSS `index-b41NPTcO.css` SHA256 `2c3f2b93fff0c50552dae385ce866c881159788916542f6648e8cebd31f14aa9`。正式构建 63 个 Web/Node 入口全部通过（含两个新合同、真实拓扑 DPR1/2、帧范围与私有冻结交错、原六种排列、原 59 项基线及实际隔离 Blender4.3.2 FBX 源文件不变与产物验证）；Linux 完整 Python 698 项（689 pass、9 Windows 专属 skip、0 fail/error，339.596秒，实际隔离 Blender4.3.2）；Windows 远端 CI 待推后验证，无Tag/Release，固定旧 EXE 不变。

## Unreleased · 类型化时间范围与输出保护（0.1.97-dev）

- .96 actual main `cf79ec5` 四组远端 CI 全绿：[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53036860208) 8/8，实际 Windows Edge job 164226524387 三个 chain selection/limit/contract 通过，私有 close-admission job 164226524281 通过；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53036860256)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53036860336)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53036860295) 全通过。
- Web 仅 frames 类型化，中文场景来源（null，源场景运行时解析）/自定义；空值不生成默认，±1000000 整数、负帧/零/单帧、含起止帧数，既有逆序值可显示修正。复合控件内部真实焦点不保存，离开或回车一个精确 params CAS，Esc 仅恢复本字段；普通参数输入及只读复合节点保持。现有结构、历史及工作区替换不会丢弃未确认帧输入，位置手势、被动更新管理、选择不增加一般提示。独立测试初版真实夹具缺少固定复合模块，补测试 manifest 后通过；不改生产图验证。
- 帧回执 immutable 核确切 graph/layout/模块元数据/修订/宿主，已受理成功不因迟到、冻结、被动切页误报。真实 409 外部竞争、服务器已写入但 ACK 丢失不自动重发；显式重新读取保留未确认及其他同身份输入，确实一致的字段清除，需再次修改才保存。出于数据准确性，增加最窄输出护栏：无效/未提交或未知帧（包括未知后 Esc 丢弃本地文本）拒绝预检、导出旧 JSON 及新后台 prepare/start/enqueue；被动更新管理和已有任务状态/队列、取消旧任务入口不改。
- 正式构建固定官方 UI Kit 1.19.1 七文件，JS `index-Ci1bTbkm.js` SHA256 `555b312b3cf98588a22e9235bbc4e087d5fd82597390ba2f2f0a0c857864204a`，CSS `index-D8QESb_p.css` SHA256 `5563c3a4bc7fed8a6c681d2c56e71a9113f6feb80a4f59808f331c31f654b83e`。首次运行真实三主题双 DPR、明确启用隔离运行面板通过，云端重启中断剩余回归；重新从实际 .96 Git 主分支恢复补丁并独立构建，输出两文件 SHA 均与中断前完全相同。最终恢复后实际 59 个 Web/Node 入口全部通过（包括真实 Chromium158 三主题双 DPR 帧与选区回归、真实隔离运行面板不能误预检/导出未确认帧、private B/C 关闭冻结在途 ACK、原五项守门、真实 Blender4.3.2 后台 FBX：确认执行一次、源文件不变、产物核验通过）。云端第二次重启后按同一构建 SHA 与不变测试代码从持久 PASS 记录续验，最终每入口均有完成记录，并非把未结束的入口算作成功。 Linux 完整 Python unittest discover 695 项（686 pass、9 Windows 专属 skip、0失败/错误，363.896秒），实际隔离 Blender4.3.2。Windows 远端 CI 待推送后复验，固定 EXE0.1.51 不变，无 Tag/Release。

## Unreleased · 选择上下游链及大图性能研究（0.1.96-dev）

- .95 actual main `07a3fd9` 四组远端 CI 全绿：[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53030934857) 8/8；实际 Windows Edge job 164206912480 的 group-title-drag-contract、group-title-drag-authoring 通过，私有 close-admission job 164206913006 通过；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53030934693)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53030934823)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53030934676) 全部通过。
- 右键节点新增上下游链选择：当前层 128节点/1024边有界迭代遍历，种子/边顺序稳定、分叉/汇合/环去重、含当前选区，多种子取并集；不递归复合内容。无新增节点或不合法结构禁用。激活核对 graph identity/workspace/revision/ordered ids/anchor focus 并重新计算，沿原 canArrange/只读/冻结/手势/在途 guard，仅原 selection.set 并保留节点焦点，关闭菜单后视口焦点不滚动，无写、无历史、无隐式相机移动。轻量有界/循环/稀疏非法/多种子/真实 selection actor 合同与静态审查通过。 正式 production dist 三主题×DPR1/2 使用真实鼠标及 Tab/Shift+F10/Arrow/Enter 验证单多选、分支/汇合/无关节点、原焦点、禁用跳过、Esc、三个工作区/DCC隔离及只读边界；选区动作0网络/0原子写、相机/scroll/图字节不变，F仅用户显式定位，Del真实一次事务删除实际闭包与关联边/分组裁剪、未选节点保留、undo准确恢复。首轮禁用按钮物理点击后菜单因原有native focusout关闭，修正测试为确保真实 elementFromPoint 命中 disabled row、选区及字节不变，允许原生dismiss，不改业务。 另真实128节点、127合法 Scene typed edge 长链：尾部选择上游完整128、下游禁用、原 inspector focus/相机/卷动/文件零写，Del一次 max remove-many CAS/原子替换清节点与关联边/分组，保留独立注释，一次undo准确恢复128/127及布局。
- 正式官方 Kit1.19.1 七文件构建通过，JS `index-BaGwRGjS.js` SHA256 `c50b3812b6e3037abedc8bafeb59fea8e2a4e1a3634c119c3d035b58562ad722`，CSS `index-Ds2zuiIP.css` SHA256 `2033caea52301d288896dcde7a99337245f0f92c2f2bbf63a519f37ed7622fbd`。最终46项真实Web/Node入口全过，另两DPR真实链选、真实128最大闭包（49入口合计），不将研究bundle作为正式资源。 Linux Python完整695项（686 pass、9 Windows 专属skip，0失败/错误，406.828秒，真实隔离Blender4.3.2）。Windows CI待推送复验，固定EXE0.1.51不变，无Tag/Release。
- 滚轮研究：实际100/150真实 ordinary/并发 CDP burst，首轮4案例与重复4/8见 [初测](benchmarks/wheel-first-0.1.96.json.gz) / [重复与旧截断失败](benchmarks/wheel-repeat-partial-0.1.96.json.gz)。burst16旧采样边界最终相机表面不等；独立 tail 同一事件序号、handler/applied及四检查点实际5轮，sample-end 均等自身独立oracle，样本后真实迟到2/5正增量（+48/+108），逐事件链连续，全部实际归位 .25，非产品缩放错误。接受 [原始5轮证据](benchmarks/wheel-tail-0.1.96.json.gz)，原旧断言保留失败记录不删。改正纯研究采样：负正绝对delta分别满足、分阶段真实输入+真实处理链稳定双RAF及tail无后续；原真实锚点/几何/路径/卷动/选择/零写合同不变。最终实际24轮全过（[原始证据](benchmarks/wheel-phase-0.1.96.json.gz)），ordinary roundtrip 三轮64/64有效帧，0同帧多有效；burst4实到48、同帧多个有效13/15/14，burst8实到38/40/40、多6/7/6，burst16实到34/34/36、多均4；clamp皆2有效且0同帧多有效。CDP发出数不等真实到达数、符号分段不冒充自然滚轮、不同实际输入的耗时不作为性能A/B。**不合入延迟画布transform合帧**：普通输入无多事件，人工burst有限收益且延迟真实DOM会让下一物理指针命中与逻辑相机不一致。保留即时滚轮。
- 独立定位微实验：锁定Kit1.19.1源及runtime确认内部x/y只形成2D transform但外部translate3d覆盖；实际100/150单拖/跨组真实各3+3同bundle，几何、真实native stroke/port、translate/CAS/undo均相等，三对节点pixel hash差异未能排除波动；single P95 median66.7→66.7ms、累计task1765.17→1674.25ms但script47.65→52.90；跨组 P95 66.6→83.3、task1468.72→1837.62、task/frame14.26→20.88ms。**拒绝去掉x/y生产候选**，保留原道具。 [真实十二轮](benchmarks/node-transform-rejected-0.1.96.json.gz)。仅研究脚本扩展，不进入正式资源。另一内部连线刚性平移也拒绝：两原生path绝对d几何必须保持；.94两批共24轮原100/150负载 single9、cross16受影响边均单端，内部同移0，理论收益0，不能为此破坏既有绝对路径/命中合同。

## Unreleased · 直接拖动分组标题（0.1.95-dev）

- .94 actual main `53901ce`，四组远端 CI 全绿：[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53027605987) 8/8，实际 Windows Edge job 164195891385 visual-group-geometry-contract 与 visual-groups-authoring 成功；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53027606011)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53027605998)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53027605973) 成功。分组标题的真实主鼠标按下后3px阈值开始，单击/小抖动/Enter保留原编辑。复用 useCanvasSelection 原 pending/motion、snapshot/position/RAF 和 saveOps translate 事务；真实分组、精确成员及视图身份锁定，重叠组共享节点只移动一次，其他组独有节点与注释不随动。拖后单次 click 抑制绑定实际 button/group/pointer，fresh press 清除；画布重新取得焦点并保留原键盘。取消只清当前组预览，不撤销前一笔已接纳事务；Esc 即使 Tab 至输入框仍 group-only 捕获，异指针只取消现组不吞第二动作，graph/workspace变化不恢复旧选区；原 ACK 仅 revision 更新不终止新的有效手势。实际 controller 单测含 copy/selection/motion/shared edges/cancel/freeze/scope/lateACK，通过静态审查及修正。
- 初次实际 Chromium 新真实功能测试的 zoom case 出现 `real title pointer occluded`：第二次诊断确认 viewport left263px、标题实际center x61 落入模板栏。测试自身 Playwright 在 zoom 后自动 scrollIntoView 右侧 c 节点，使 viewport额外水平滚动；修正为实际缩放前选好c、以组标题物理点锚定并核对真实 viewport scroll 不变，不放宽 title 实际命中/坐标验证。未改业务处理该测试问题。修正后真实三主题DPR1初验全部通过，真实前一 CAS 已入盘仅 hold ACK、新组drag preview时释放实际旧回执并继续，实际两笔 CAS、两次undo、重叠成员累计正确、结构切换和只读保护。最终正式 production dist 三主题×DPR1/2 真实功能全部通过：原生点击/1px小抖动/Enter、真实组标题拖动及跨视口释放、取消/Esc(含输入焦点)/真实capturelost/失捕后外释放/显式window blur listener、Ctrl/Shift不拖、Space平移、非1缩放、实际前一ACK竞争及两次真实事务撤销、只读/切页；保持共享节点仅一次位移、外组独有节点和独立注释不变、实际SVG端点误差<1.5CSSpx。私有 close fixture memory/durable 两模式真实组标题拖动冻结取消、恢复之前选择并零额外请求、冻结标题不可用，连同原 close actor drain/unknown保护皆过。最终标题提示点击编辑/拖动移动，editable cursor grab/active grabbing，无额外弹窗或状态提示。
- 官方固定 Kit1.19.1 七运行时文件验证及正式构建通过：JS `index-T46p4PTC.js` SHA256 `878b2be12d4dd9747f448b38afee1f6dbac514954ff5ec17b83f9ef58614cdf5`、CSS `index-BRtyeKSP.css` SHA256 `b808b8dbb24aabc45bdcbd7b678f6954b56c2c5e22c49d5368e07641c2a0255c`。完整43项真实 Web/Node 回归全部通过，另正式组标题两DPR测试（45入口合计）。 Linux Python 完整695项（686 pass、9 Windows 专属 skip，0失败/错误，346.028秒，真实隔离 Blender4.3.2）。Windows CI 待推送复验，固定 EXE0.1.51 不变，不Tag/Release。

## Unreleased · 多分组边框局部更新（0.1.94-dev）

- .93 actual main `f70eacca`；已实查 [Windows contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53023874008) 新真实 Edge job 164183468836 中 selection-marquee-contract、marquee-selection-authoring、insert-choices-cancel-contract 与此前未启动的 library-read-cancel-authoring 均成功，private close-admission job 164183469112 也成功。远端四组最终均成功，contracts 8/8，[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53023874017)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53023873961)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53023874029)；原 .92 CI依赖顺序错误的专项已在 .93 实际复验。原 CanvasAnnotations 的同一 computed 读取每组所有成员坐标及高度，拖动一个相关成员会重新计算所有组，连注释 render 也重复。新结构由稳定 graph id→reactive node Map/成员行及 CanvasVisualGroup 分组子组件计算原相同边框，组不变时保留 row/style identity；原 DOM、标签、注释和所有编辑/事务不变。真实 Vue 与既有 canvasMotion 的轻量合同：64次移动只有受影响组计算/渲染，父和无关成员不再更新；同值高度、真实回滚、structural graph replacement 同ID新对象、缺失或修改成员、删组等精确匹配旧公式。
- 真实同一 test-only bundle 100节点150边、20组各5节点、5注释，单节点与跨两组节点两种实际64物理指针轨迹；每种3+3交错、另一次反向顺序3+3独立复测，共24轮。每对 camera、origin/warm/endpoint、选区、原始/拖前/拖后/提交视觉几何、非成员截图 clip SHA、端点误差、真实 translate及两次原子替换（一次拖动一次undo）完全相等。单组每轮原 geometry1280次→64；跨组1280→128；原 parent CanvasAnnotations64次→0，原各注释64次→0，受影响子组各64次；其余组0。原 SVG d 变化1152/2048 保持，精确 group style 写入次数不变。两次测试分别单拖 RAF P95 中位50→50ms，跨组50→50及66.7→66.7ms；累计 renderer task 单拖1275.65→1061.34与1732.63→1635.30ms、跨组1317.36→1215.76与1771.39→1573.46ms，均降低。两批累计时窗分别不同，合并观测单拖 P95 50→50、跨组58.35→66.7，input→sampled RAF中位单拖1.50→0.85、跨组1.45→1.05；task/采样帧合并中位12.68→11.35与13.03→13.24，个别对退化。保留这个结构性、资源开销改良，不宣称全局帧率上升，仍远离16.7ms。实际原始记录：[首轮](benchmarks/group-render-0.1.94-first.json.gz) / [独立重复](benchmarks/group-render-0.1.94-repeat.json.gz)。研究脚本 `desktop/web/tests/research-groups-render-ab.mjs` 只生成隔离测试bundle，不进正式资源。
- 正式 production dist 三主题×DPR1/2 真浏览器各一次：组标签打开原 ID 与取消0写，组重命名一次事务并undo；单组/跨组成员移动边框实时准确、无关组/注释稳定、真正 UA capture loss 恢复并零写；实际端口末端误差<1.5 CSS px、边框旧公式<0.1逻辑px；一次 translate/CAS/读回及undo/redo，删最后成员自动移除空组、共享组正确裁剪且保留注释、undo恢复；实际第二客户端同ID重建不同成员，显式reload后跟踪新成员而非旧对象。三主题实际测得节点高度均97、97、97、145px，不伪称主题高度差。
- 官方固定 Kit1.19.1 七运行时文件验证及正式构建通过。JS `index-wWKRncqT.js` SHA256 `f7144a26c4c106296c40574d4bfa2a94d910982bba0e700b0973808553db5b7c`、CSS `index-B4Hh0h9S.css` SHA256 `121060700f93dc750aaad58a463f0a4a921f4211c91f340af8fb1e5a16a455f7`。最终40个真实 Web/Node 全部通过，另真分组双DPR各三主题（42入口合计）；Linux Python完整695项（686通过、9 Windows 专属 skip、0失败/错误，374.816秒，真实隔离 Blender4.3.2）。实际 Windows CI 待推送复验，固定 EXE0.1.51 未换，无Tag/Release。

## Unreleased · Shift 框选局部预览（0.1.93-dev）

- .92 actual main `75438cf`：[Windows contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53019649259) 7/8；四个 Windows/Linux Python 合同 job 与原生固定项目、隔离关闭、Qt modal 都通过。 [native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53019649360)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53019649304)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53019649306) 均通过。新 web-preview job 164169405675 step44 专用取消 Node 合同通过，step45 real library-read-cancel-authoring **尚未启动**，在 Vite 导入时因 `.ui-kit-web-cache` 缺失而失败；实际 runner 日志明示 git rev-parse 失败，CI 该步骤安排在官方 Kit prepare-only 之前。修复工作流顺序，将新隔离构建真实浏览器专项放到原有官方依赖准备后；不绕过 Kit 验证，不更改取消业务。仍需下一远端 CI 真实 Edge 复验。
- 原 Shift 框选矩形每次变化由 ZThemeProvider 默认插槽直接解包、`selection.active()` 同时读取同矩形；现在稳定 markRaw 状态盒只给 SelectionMarquee 子组件，独立 boxActive 首尾，保留真实 selection actor、位置、原 DOM/CSS、实际碰撞，普通左键平移未改变。实际 Controller/Vue 64 次子更新，稳定阶段 shell 无再执行；反向、包含边界、错pointer、cancel、lostcapture等轻量合同通过。 新实际关闭冻结专项暴露此前未退休的本地已开始框选，冻结后20秒仍 active；仅冻结时同步取消局部 box，不取消 node motion/pending 或已接纳的持久化事务；新 controller 专项验证独立 cancelBox 保留 nodeDown。
- 实际 Chromium158 同一隔离研究 bundle，实际100节点/150连线、1组/1注释，真实Shift 64次指针输入，3+3交错。三对 camera、几何、起点/终点、ghost矩形和样式、逐次发布序列、释放的真实选区并集、普通左键平移完全相等；无 API、图字节或历史写。原 Provider slot 每轮64次、StudioAction576次 → 新均0，局部 SelectionMarquee64次；App/Graph/Edge/Annotation均0。采样 RAF P95 中位100→83.4ms（三对116.8→83.4、100→100、83.4→83.2）；累计 renderer task 中位1430.02→1094.36ms（-23.5%，两降一升），task/采样帧14.44→12.87ms、Script27.53→17.26ms、input到采样RAF P95中位6.6→1.9ms（三对均改善）。累计任务受时窗影响、采样非真实呈现，仍远离16.7ms，不宣称全画布60 FPS。 [原始六轮实测](benchmarks/marquee-render-0.1.93-same-bundle.json.gz)，研究 `desktop/web/tests/research-marquee-render-ab.mjs` 仅生成隔离输出，不进入正式dist。
- 正式 production dist 真实 Chromium158 三主题×DPR1/2，四向框选、空框、真实屏幕矩形求交/选区并集、Ctrl/Shift、Esc、真实 UA capture loss、显式 window blur listener（不冒充操作系统失焦实测）、原左/中键和 Space 平移、只读子复合图保护全部通过；准确一次 Del CAS/原子替换、一步撤销恢复图/边/分组/注释；独立实际 private close fixture memory/durable 两模式冻结退役 box、不丢之前选区、不接受新框选、零额外请求，保留原已接纳 actor drain 与不确认保护。最终官方固定 Kit1.19.1 七文件重新验证，JS `index-8hGrE4Nv.js` SHA256 `d7bab8d96591760051237b9f32324a59d029fd9979b75876b2c191fc1b64547a`、CSS `index-B4Hh0h9S.css` SHA256 `121060700f93dc750aaad58a463f0a4a921f4211c91f340af8fb1e5a16a455f7`。最终39个实际 Web/Node 回归入口全部通过（含框选两DPR、真实兼容取消、原库拖线两DPR、原连线与各种操作、关闭）。 Linux Python 完整695项（686 pass、9 Windows 专属 skip，0失败/错误，348.674s，明确启用隔离真实 Blender4.3.2）。Windows CI 待推送复验，固定 EXE0.1.51、无Tag/Release。

## Unreleased · 拖线兼容读取退役（0.1.92-dev）

- .91 实际 main `83c3ed0`，四组远端 CI 全绿：[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53014801464) 8/8（真实 Windows Edge job 164153226457 的库拖线、预览依赖隔离、连线选择及精确断线新增专项均通过）、[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53014801444)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53014801354)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53014801401)。
- 单变量兼容卡片顶层命中快路径研究：实际 100/150 同一隔离 bundle、空白／真实唯一原生线各 3+3 交错、每轮物理64次移动。六对 camera、起点/位移、ghost前后文本/样式/矩形、发布序列全等；候选空白 full stack 64→0、原生线额外增加64次顶层查询。功能双 DPR 三主题试验通过，但实际采样 RAF P95 空白16.8→33.3ms、原生线16.8→33.3ms；renderer累计 task 空白1043.22→1214.25ms、原生线1227.24→1441.90ms；task/采样帧中位7.73→8.77ms与7.39→10.08ms。累计任务受时窗影响，不是物理呈现延迟。**不合入、不改变 .91 命中实现**。 [真实十二轮原始记录](benchmarks/library-hit-0.1.92-rejected.json.gz)。
- 专用可取消 `insert-choices` 只读通道：真实取消旧客户端读取，不取消 preview、编辑、原子保存或收据；当前手势和请求行严格匹配，旧 finally 不清新，真实发起每手势 8 次、每页面滚动12秒 16 次。每个 GraphAuthoring 服务实例两项实际计算（非跨进程全局），饱和明确429，不自动回退普通添加；native gate 仍等实际请求活动结束。前端首轮真实 Chromium 在 A 已取消、B 已 ready 后释放旧 Python A，观察到旧服务两次响应调用（2≠1）；针对仅已解析的兼容读取响应发送阶段处理真实断连，不二次回包。独立真实本地 HTTP/TCP RST 单测验证两旧计算仍占槽、第三/第四429、不影响 load 和 appearance 写入、新计算恢复、旧 response 未退出仍阻止关闭封印、释放后恢复、旧响应实际 send 各失败只尝试一次、无未捕获 server error、400/409/503及草稿不变。
- 实际 Chromium158 三主题×DPR1/2 共6轮，独立真实 Python HTTP delayed handler（非浏览器 mock）。每轮24个实际兼容读取、21个浏览器 ERR_ABORTED、26次受控请求回复均仅一次；新 B 在旧 A 仍占真实后端活动时获得 ready，旧 A 迟结果不影响 B；B checking 时旧 A 结束也不改 B；检查中释放／Esc／冻结零写；连续两手势各8次、第9/17次拒绝、自然而非测试重置窗口后成功；Esc 不取消已发预览及 CAS，一次真实插入、一次撤销恢复图/布局、无重复写或页面错误。[*实际六轮原始结果*](benchmarks/library-read-cancel-0.1.92.json.gz)。这证明切目标不再被旧客户端 lane 阻塞，不声称旧 Python 立即停止或整体画布60 FPS。固定 EXE0.1.51 不变，当前不创建 Tag/Release。
- 官方固定 Kit1.19.1 七运行时文件复核及正式构建通过，JS `index-DHr6xbLO.js` SHA256 `a3a189ce5d8c03a66f4fe6461b7029c0b6e98fd4ca0b59211158cd95be314cbb`、CSS `index-CI0u8Pt7.css` SHA256 `32f80779f92f41b166172c2938710bfd91521b1fdfe83b8c2c175ecf30e7b0ad`；正常 dist 无测试探针。正式34项实际 Web/Node 入口全部通过（再加一轮库拖线DPR2 =35），以及独立真实取消六轮；隔离 Linux Python 完整695项（686通过、9项 Windows 专属跳过、0失败或错误，356.704秒，真实 Blender4.3.2）。新增 Windows Edge 专项待远端 CI 复验。

## Unreleased · 从模块库直接拖入连线（0.1.91-dev）

- .90 真实 main `76ff039`，原 [Windows contracts run](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/53001825065) 中新插线专项与旧插线均通过，旧 edge-selection-authoring job 164109669451 step70 报错：预期「断线结果未确认」，实际「草稿已保存」；其它7 jobs通过，Web资源、native壳和隔离host-view均成功。旧测试动态安装/卸载注入路由未记录实际命中。相同旧测试在实际 Linux Chromium158 候选复现；追加诊断再现 old-revision 模式 `hits=0`（前三种实际命中）。这是测试拦截器未生效的实证，不声称已确定 Windows 首次具体模式。修复仅测试：首次导航前常驻路由，每种错误必须命中一次，真实 CAS、工作区/基准版本/四元组、浏览器实际收到完整伪造状态和JSON都要匹配，保留未知、原图、禁止重发、精确读回及撤销等全部断言。实际 .90 原业务 DPR2 一轮、.91 三轮（DPR1/2）共16种受控异常回执全部拒绝；原动态路由失败记录及四轮原始观察见 [诊断](benchmarks/edge-receipt-route-diagnostic-0.1.90.json)。原 .90 同一 CI 重跑结果已全绿（实际 Windows web-preview job 164114185430 steps 27/28/69/70 成功）；不以旧测试重跑通过替代新的命中诊断，新合同由 .91 后续远端 CI 验证。
- 拖动真实本地模块卡片到单条未被遮挡的 Kit 原生 SVG hit stroke。拖开始建立当前 graph/edges/workspace/revision/camera 与真实路径索引，不近似猜边；120ms 停留后只读真实兼容候选，严格固定来源/ref/SHA与唯一端口对；交叉、遮挡、歧义、截断或过期响应拒绝。只有明确 ready 的当前一条边高亮并显示「释放插入」，释放重新核对实际命中及当前预览矩形/渲染障碍，再经 .90 精确预览和一次四步 CAS、一步撤销；迟到/取消/只读/未知不写入、不自动改普通添加。普通真实空白放置与加号/双击原入口保留。固定内置 55 个 pin 摘要由 snapshot exporter 从真实 registry 生成，不改清单或模块身份。
- 真实 Chromium158 三主题、DPR1和2均通过，含内置、已安装、草稿嵌入来源、兼容候选最大一次/边/拖、正常空白、实际重叠、100节点150连线、实际晚回执、不可兼容、截断/多端口、脏字段、画布相机、精确持久化、撤销/重做/异常回执后明确重读。合成夹具真实 100/150 与 3/2、4/2/2（嵌入复合）后端建立通过。真实100/150稳定ready后 held move 探针新增节点/端口rect和全图查询均0，无 per-frame 重建全图。普通缓存catalog常态O(1)，目录引用变化核验一次。旧兼容在途请求不主动取消，新拖动可能等待最长原12秒超时；新ghost高度沿用原估算，不承诺所有任意卡片高度或整体60 FPS。真实截图人工检查显示一条明确高亮及无命中遮挡的ghost。
- 官方固定 Kit1.19.1 七个运行时文件核验及正式构建通过，JS `index-BRJcOG6J.js` SHA256 `13e8e9d601c8a35240cefb7bb8528be8faec3a3cfb5555ae10342dd44d59ca63`、CSS `index-DBD_xvdT.css` SHA256 `f30c62f1056bb5da489ea4ceac4046495463a999e0ebd63cd22fde3859603f`。当时33个实际 Chromium/Node 回归入口通过（首8含新拖线双DPR，余25含修复后的精确断线与其它原行为）；独立常驻代理的额外三轮与旧动态代理诊断另计。初始候选100/150 普通模块库拖动的实际独占基线/候选3+3交错：P95中位33.3→33.4ms，累计 renderer main-thread task 中位996.37→1535.95ms（+54.2%，三对均退化），节点高度读取0和SVG路径写入0均不变。[实际原始记录](benchmarks/library-wire-drag-0.1.91-initial.json)。初始候选不作为最终性能验收。先仅将输入/输出无共同 artifact（逻辑必不可能接同一原边）的模块恢复单一顶层 hit、不构建边索引/不启动兼容读取控制器，严格只有真实 viewport 背景允许普通放置，兼容路径保持完整原生栈。实际优化后第一组3+3 P95中位33.4→33.4ms、累计 renderer task1217.52→1341.14ms（+10.2%，三对混合，[记录](benchmarks/library-wire-drag-0.1.91-plain-fast-path.json)）；仍有机器波动，不能声称普遍提速。实际DPR1三主题复验通过，新增普通不可插卡实际拖动原生栈枚举与边索引扫描均0。第二次独占3+3 P95中位33.4→33.4ms，累计 task1067.10→1505.47ms（+41.1%，三对中两慢一快；帧数同样变化），[独立重复记录](benchmarks/library-wire-drag-0.1.91-plain-fast-path-repeat.json)。这两版均未通过性能门禁，未推送。累计任务受输入完成时窗及帧数影响，不能直接视为单帧耗时。


- 同一个隔离 test-only Vite bundle，实际 100/150 图与相同真实 64 次指针输入，定位到 `libraryPreview` 由 `ZThemeProvider` 默认插槽订阅（不是 App 的更新计数）：原每轮 Provider slot 更新64次、StudioAction 更新576次，CanvasGraphItems/CanvasEdgeItem 更新0。仅将 ghost preview 局部响应从父插槽隔离后，两种真实轨迹分别3+3交错对照，六对的 start/delta、ghost 每次发布序列、前后文本/样式/矩形完全相等，Provider/Action稳态更新降为0，仅ghost=64；真实无写、不增path/height/全图扫描。空白目标轨迹 P95中位33.3→16.8ms、累计 task936.38→893.56ms；原轨迹P95中位33.3→16.8ms、累计 task953.01→818.64ms。每对存在波动（原轨迹个别退化），不宣称每帧或物理呈现提速。原始测量 [空白轨迹](benchmarks/library-ghost-ab-0.1.91-blank.json.gz) / [原轨迹](benchmarks/library-ghost-ab-0.1.91-original.json.gz)。
- 生产实现稳定 markRaw/shallowRef 状态盒、独立 LibraryDragPreview 组件、单独高亮 key 与拖动 active 首尾状态，权限仍使用 controller 的真实状态，不在父级解包每帧位置。实际最终源 test-only 重现旧父级 vs **真实** LibraryDragPreview 单对：Provider/Action64/576→0，ghost64，发布序列以及前后视觉状态一致，task875.07→779.28ms，P95 33.2→33.3ms（单对，不推断分布）。[最终源复现](benchmarks/library-ghost-ab-0.1.91-final-source.json.gz)，执行脚本 `desktop/web/tests/research-library-render-ab.mjs` 仅生成隔离 `/tmp/studio-library-ab-*` 测试bundle，不含于正式资源。
- 最终官方生产 bundle 对实际 .90 同一旧 100/150 普通库拖动基准，3+3交错：P95中位33.3→16.8ms，累计 renderer task980.38→797.78ms（-18.6%），task/采样 frame中位9.43→8.22ms（-12.8%）；两对 task下降、一对上升，P95均未恶化；64个物理输入、64次rect、0 height/SVG path、0图写。相比此前退化，此次有实际机制与产品测量支持，仍未达成全手势 ≤16.7ms、不保证Windows设备效果。详见[生产实测](benchmarks/library-wire-drag-0.1.91-ghost-production.json)。最终官方 Kit1.19.1 七运行时文件，JS `index-ClGw_TjI.js` SHA256 `926d6ef3d062aa1ca32ef2027d7be7f6d4d7615b5c979ce9a50c4622b5982a4b`、CSS `index-DLw1DKJ_.css` SHA256 `322346b4c30ae0cdfa835159f7c710c9eae969a6102860d74961fee51ac604ea`。新增 Vue dependency/active lifecycle contract 以及真实删除按钮禁用恢复回归；最终34个实际 Chromium158/Node 回归入口全部通过（双DPR三主题真实库拖线、真实删除按钮禁用/恢复、精确断线与插线、原普通添加、剪贴板、手势、几何、主题、原生关闭合同等）；Linux Python 3.12.16 共694项（685 pass、9 Windows专属 skip、0 failure/error，371.862s，明确启用隔离真实 Blender4.3.2）。远端 Windows CI 待推送复验，固定 EXE0.1.51 不变、不创建Tag/Release。

## Unreleased · 精确插入连线与检查器断线（0.1.90-dev）

- .89 实际 main `97c78f4`；四组远端 CI 全过：[contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52993190969) 8/8，其中真实 Windows Edge job 164080713878 steps 68/69 的连线选择合同和编排均成功；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52993190975)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52993190860)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52993190936) 成功。
- 确认旧的连线插入普通回执仅检查形状，旧图/旧修订号亦可能被认为保存成功；检查器断线和画布 Del 验证不一致。现连线插入使用同一真实服务端规范化的只读 `insert-preview`，基于同一 workspace/revision、四步 disconnect/add/connect/connect、固定来源/ref/SHA，预览不写草稿/历史/模块库。再发一次原编辑 CAS；完整图、有序旧节点/边、新节点默认参数、复合依赖闭包、布局、模块元数据、DCC、真实已存修订号及可撤销状态均与预览一致才采用。旧核心不降级盲写；切页/关闭冻结/失效基准/未应用参数或注释对预览前后均拒绝。检查器断线复用 Del 期望，不自动重发未知事务，明确重新读取后核对。
- 独立开发、测试、审查：真实 Python→Node builtin/installed child/nested parent 两版本/embedded 共五类；修正复合 raw port `targets/source` 与展示投影字段不一致。确认旧 core 资源版本门禁仍精确；老替换路径仍用通用回执，未宣称所有连线修改均已精确验证。
- 新增隔离合成 Python 四项，builtin/nested exact preview/commit、未改磁盘、非法来源/摘要/操作、竞争 CAS、旧 Qt 未应用持久参数保护、原一步撤销重做。真实 Chromium 候选首轮识别端口投影错误，修正后实际专项通过；最终版本 29 个实际 Chromium/Node 入口全过，包括 10 种坏预览零编辑、12 种实际写入后异常回执不重复、不假成功、明确读取后一步撤销、实际竞争、迟到预览切页、未应用输入、Inspector 和 Del、三主题 100/150 DPR2 连线专项及旧编排回归。Linux Python 3.12.16 完整 694 项（685 pass、9 Windows 专属 skip，0 failure/error，445.075s，明确启用隔离真实 Blender4.3.2）。Windows CI 待推送复验，固定 EXE0.1.51 不变，不创建 Tag/Release。官方固定 Kit1.19.1 七运行时文件验证与正式构建通过，JS `index-BUidPA-b.js` SHA256 `198a9fd9230c928e3b65a175910ff81dbc7b8939786571ed814121c381720467`、CSS `index-BwvyTh_j.css` SHA256 `0fbe1b1d1a70e5666cee3844456fbdb473f18354dcd03feceb647a18cbfa8a00`。

## Unreleased · 选中连线与 Del 断开（0.1.89-dev）

- .88 实际 main 32b24de，26 个实际 Web/Node 入口与 687 项 Python（678 pass、9 Windows 专属 skip）通过；实际远端源码树和 Web ZIP 完整验证。[Windows contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52990016765) 8/8，真实 Edge 164069963334 的 geometry-consistency-authoring 通过；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52990016884)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52990016810)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52990016766) 全部成功。
- 原生 Kit1.19.1 的实际 SVG 命中及 selected 样式，单条连线选择与节点选区互斥。画布焦点时 Del 断开确切源/输出/目标/输入四元组，一笔 CAS；Esc 清除选择，不读和不写草稿。保留原双击及右键插边、端口手势、Space、文本/IME、只读/冻结、在途手势；不新增逐帧节点/端口扫描或额外工具栏。
- 新键盘断线在当前真实 authority/gesture barrier 后构造完整预期结果：只有这条边从有序边集移除，其余图、布局、精确模块元数据、DCC 均保持，合法变化 revision 与 undo/redo 必须确认。实际请求仍走旧 edit 协议；异常回执不应用假图，不自动重发，不回滚服务端。已知结果未确认的工作区中断线/替换/插线事务统一拒绝，明确重新读取后可恢复该入口；普通关闭未知证据不随重读消失。既有属性面板单独断线仍走其既有通用回执合同，不冒称所有入口均升级为精确结果验证。
- 服务端保留本次撤销记录：真实旧 schema2/3、1 MiB 合法容量夹具（实际 transition 裁掉所有 undo），直接断线、replace=true 及 disconnect+connect 共六组拒绝且旧草稿字节/revision 不变；正常六组可一次撤销/重做，no-op 和普通 move 原策略不变。新增 Python 3 项实际纯合同通过。
- 独立静态审核三项 P1（错误形状合法回执、未知结果入口旁路、容量裁掉 undo）已逐项修复。实际 Chromium158 真实 DPR2（读取 devicePixelRatio 断言），单/多节点后单线、正/反向原生 SVG hit/高亮、Esc/Del、长按与延迟真实 ACK 单 CAS、一次 undo/redo、相机/其它边、四类真实提交后伪回执（HTTP400、旧图200、错图200、旧revision200）、直接Del/Inspector/插入确认阻止再次提交、明确重读后 undo 恢复、三主题/100节点150边/真实 zoom/二层只读。实际选线 0 次节点/端口矩形读取；合成 IME guard 非真实系统 IME 验收。
- 官方固定 Kit1.19.1 七运行时文件验证与正式构建通过，JS `index-BNpJumIY.js` SHA256 `dc26b3b726cc4f33c95b2bdfa33e20430b255bc74defcc36cb88bb6bac9d4a8c`、CSS `index-Cg5J5UZn.css` SHA256 `0d00e971ccadc0f965ca86bb0db399b354eff0514aaeed1662e64acb50c6f8be`。最终 28 项实际 Web/Node 回归全部通过，包括实际 DPR1（读取 devicePixelRatio 断言）连线选择/精确断线、.88 的结构几何和原有连线、插入、撤销、连续画面、剪贴板、快捷键、关闭保护等回归。Linux Python 3.12 完整 690 项（681 pass、9 Windows 专属 skip，0 failure/error，403.550s，隔离真实 Blender 4.3.2）。Windows CI 待推送复验，固定 EXE 0.1.51 不变，不创建 Tag/Release。


## Unreleased · 结构编辑后连线几何一致性（0.1.88-dev）

- .87 实际 main 5647032，687 项 Python（678 pass、9 Windows skip）和 18 个真实 Web/Node 回归通过；[Windows contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52981820997) 8/8，实际 Edge 查找合同与编排回归全部通过；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52981820993)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52981820985)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52981821006) 均成功。
- 发现结构编辑/撤销的真实响应已返回、节点已更新而旧 SVG 路径仍存在的瞬时状态。进一步用实际 Chromium158 与真实 Python 临时草稿，隔离 test-only 调度门仅延迟目标连线测量 RAF，不干预其它 RAF：旧版本在插入/撤销/重做后快速拖动剩余节点时，旧线测量因手势进行直接跳过，拖动完成仍残留两条指向已经移除节点的连线，并缺少应恢复的一条连线，直到后续重测。实际右键旧线不会发送插入请求，草稿数据正确。**这是受控调度复现，不等于设备实屏必现或频率证据。**
- 修复仅以 graph 与 workspace identity（非深监听坐标）控制结构投影，结构 DOM 和相机变换就绪后在 Vue 微任务一次性重建，并取消被取代的测量任务；不新增普通拖动/平移/缩放逐帧测量，不灰化工具栏或重放操作。隐藏恢复、未完整节点 DOM 和缺失端口安全降级，保留有效当前连线及可编辑节点。相同受控测试：真实拖动的一次 CAS/精确回执/持久化坐标一致，候选结构直接测量 1 次、拖动期间 0 次；撤销后及保存后均为预期两条真实 SVG，独立端口中心误差 0，双路径及原生 hit 正确。两组各 7 次真实原子写、真实 undo/redo 均通过。[受控实际原始记录](benchmarks/canvas-structure-0.1.87-geometry-race-actual.json.gz)。
- 官方固定 Kit1.19.1 七运行时文件校验和正式构建通过，JS `index-D1rRjEX-.js` SHA256 `9dde6b1e604ebcf0a015f83a931a9bbaa60cc784889cca3e32b95e3d0685ec62`、CSS `index-Ly1nWsxB.css` SHA256 `925f2cce3e64c232b724be2fb8bdc03b3a38daa21e74f0ee4e0193a4370213e7`；26 项最终 Web/Node 回归均通过（新增真实几何一致性、插线/撤销、连线显示、实际连续拖动截图、帧合并、延迟放置、展开及原有 18 项回归）。 Linux Python 3.12 完整 687 项（678 pass、9 Windows 专属 skip，0 failure/error，410.159s，明确启用隔离真实 Blender 4.3.2）；Windows CI 待推送复验。固定 EXE 0.1.51 不变，不创建 Tag/Release。
- 独立源码审查未发现本轮新增 P0/P1；后续可对长期缺失端口的空闲重试预算、不同图旧高度清理及既有原生 ready 回调卸载保护继续加固。正常已验证图的拖动仍为零额外测量。
- 性能研究保留隔离而非默认启用：P-edge 首个完整视觉对照在 drag-saved 8px（最大通道差 1）和 wire-connected 338px（最大 3）未过严格门。基线自身独立重复 52 个 PNG 对照中，drag-saved 的两张重复截图也有相同位置 8px 差；同一基线 wire-connected 原生路径端点 Y 在不同运行相差约 0.00001715 逻辑像素。说明参考严格字节/逐像素稳定性不能假定，不代表候选已证等价；[基线自身实际对照摘要](benchmarks/canvas-0.1.86-edge-visual-baseline-self.json)。
- 语义低缩放简化实际首对 100/150 fit liquid/minimal：严格布局/端点/可访问性、阈值切换、真实连线/撤销通过；P95 drag/pan/zoom 33.3/83.3/50→50/83.4/33.4ms，CPU task 1396/2012/1400→2378/2509/1178ms，单对混合且拖动退化，保持隔离。[实际原始记录](benchmarks/large-canvas-0.1.86-semantic-lod-first-pair.json.gz)。
- 只读取已连接端口矩形的独立首对 100/150 fit liquid/minimal：真实 load/fit/resize/undo/redo/页返回及连线、全边独立几何和 5 原子写通过；P95 drag/pan/zoom 33.4/83.2/33.4→50/66.7/50.1ms，CPU task 1676/1808/939→2170/844/1170ms。阶段耗时包含完整独立几何检查且是观察上界，并非内部测量耗时或物理呈现；首对混合，**不合入**。[实际原始记录](benchmarks/large-canvas-0.1.87-connected-port-measure-first-pair.json.gz)。

## Unreleased · 当前画布节点查找（0.1.87-dev）

- .86 实际 main cb5810b，687 Python（678 pass/9 Windows skip）与 17 个真实 Web/Node 回归通过；[Windows contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52976525922) 8/8，实际 Edge 164025037803 验证菜单、剪贴板、工具栏；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52976525866)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52976525900)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52976525864) 全部成功。
- 查找仅真实画布/本层节点焦点的 Ctrl/Meta+F 进入，不抢普通输入，浮层自己的重复快捷键选中查询；近似大小写/NFKC、多词名称/ID/分类/分组排名只读本地metadata，冻结当前层scope，切图/切页/关闭自动取消。仅复用真实选区和相机定位，不发 authoring 请求、不保存草稿/历史，不访问节点参数/路径或网络。不抢进行中的Space/nudge/drag/端口、冻结或未应用文本。
- 纯 Node metadata/排序/快照和1000节点扩展合同通过（产品实际图上限128，不将合成1000称支持1000节点）。真实 Chromium158 100节点150线专项通过：真实查询计数与重名ID/NFKC/多词/分组、零节点/端口测量 per query、实际选区和目标居中、原图字节/history和0请求/0原子写；键盘/鼠标/IME guard、重复查找、原节点焦点返回、真实中键/Space/nudge/连线、未应用字段、三主题窄屏滚轮、冻结/resize/切图、只读子图返回父图原相机与选区、无authoring preview。系统原生IME/Windows实机仍不以合成guard作证明。
- **P-edge** 实际相同构建 100/150 正常 DOM default/watch 两视图各3+3、12轮普通测量，另 2 轮独立探针。每轮真实64drag/64pan/32wheel、全部150双路径绝对Kit公式/端点/可见与hit严格对照、一次拖动CAS、typed wire/undo、真实hover/leave、取消/capture loss、right insert和enabled scene双击插入四ops+undo。独立probe实际CanvasEdgeItem/ZGraphEdge各480更新→0，project480，SVG d写960（hit480+line480）不变，node更新/rect不变；fit 3轮median P95 drag49.9/pan66.6/zoom33.3→33.4/50/33.4ms，CPU task1496/1627/865→1544/1227/895；focus 50/66.7/33.4→50/66.8/33.4ms，CPU1646/2292/1290→1746/1755/1337。fit有改善但focus没有明显帧收益，拖动CPU略升，仍远离16.7ms，真实视觉/快速后续操作和生命周期门未闭合，**先不合入正式**。[原始实际记录](benchmarks/large-canvas-0.1.86-edge-projection-actual.json.gz)。
- 官方固定 Kit1.19.1 七运行时文件验证和最终构建通过，JS `index-DdIyXE7a.js` SHA256 `b79e0630cdadc2d21a3e2e522d2bb3a93afbb00c8dcdc2ca937f470a6799f37c`、CSS `index-DMV-Ryfb.css` SHA256 `033606003568c135eb24804e6f1e30bceac83cdd1b3a0f83ca00a70051d93dde`；18 项实际 Chromium/Node 最终回归入口通过（查找/剪贴板/菜单/工具栏、Space/外观、预览/编排、键盘/Del/连接/分组/注释/相机/模块拖放及真实关闭保护）；Linux Python 3.12 完整 687 项（678 pass、9 Windows 专属 skip，0 failure/error，516.734s，隔离实际 Blender 4.3.2）；Windows CI 待推送复验，保留原默认 DOM 和固定 EXE 0.1.51，不创建 Tag/Release。

## Unreleased · 节点菜单复制与克隆分离（0.1.86-dev）

- .85 实际 main 5782b6d，687 Python（678 pass、9 Windows skip）、17 Web/Node 回归通过；[Windows contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52968475731) 8/8，真实 Edge 163998332181 剪贴板、外观及 Space 专项全部通过；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52968475689)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52968475748)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52968475720) 均成功。
- 右键实际节点菜单区分复制快照（Ctrl+C，0图写入）与立即克隆选区（Ctrl+D，单事务）；原空白搜索、端口、连线、删除、分组、复合节点和键盘操作保持。复用原剪贴板 token、exact receipt、同 DCC、未提交参数与未知写入保护。菜单内仅真实无冲突键盘快捷，重复键拦截，不新增粘贴入口或外部剪贴板。真实 Chromium158 专项通过：未选右键变单选、已选右键保留多选、实际 Space/Enter/持有 Ctrl+C/D 单次作用、复制 1 READ 0 WRITE、克隆不覆盖原 token、禁用点击/菜单内快捷无写、原未应用字段不丢、迟到回执切换工作区、实际粘贴/单次撤销和 400 后未知保护；原生输入/只读/冻结路径全部通过。
- **P-pan** 真正冻结同源 100节点150边，fit/focus 各3次 baseline和3次 watch、12次非探针实际比较，每次真实64drag/64pan/32wheel、单次拖动画布CAS、端点/可见集合严格对照及真实连线/undo/palette取消等。同一探针单独实测模板相机样式求值65→0、WireInteraction组件更新64→0，原clear64与workspace style64保持，未冒称整体组件或实际GPU渲染计数。非探针 fit median P95 drag/pan/zoom33.4/66.7/33.4→33.4/66.6/33.4ms；focus50/66.7/33.4→66.7/83.3/33.4ms。虽然 focus pan累计renderer task2035→1103ms，但实际frame P95回退；保留正式DOM并拒绝默认合并。[原始实际记录](benchmarks/large-canvas-0.1.85-pan-projection-actual.json.gz)。
- **P-drag** 同独立真实100/150与同bundle baseline/watch，每视图各3轮，12轮完整严格world/端点/hit/真实拖动单CAS及多选、z-order、nudge、真实注释及分组移动/undo、取消后立即连线、late palette等额外真实断言通过。独立probe实际Kit ZGraphNode更新61→1、CanvasNodeItem60→0，60次直接投影、120 anchor style写、SVG d960/edge480未减少。非probe fit median drag P95 50→33.4ms，但drag累计renderer task1490→1643ms、pan P95 66.6→83.3ms；focus drag83.2→50ms，但drag task1722→2397ms、pan task1753→2264ms（有单轮166.7ms)。改善与回退并存，不满足稳定整体手感/CPU目标，保持隔离，不默认推广。[实际原始记录](benchmarks/large-canvas-0.1.85-drag-projection-actual.json.gz)。
- 正式默认 DOM、现有可选画质、固定 EXE 0.1.51 不变；官方固定 Kit1.19.1 七运行时文件验证和最终构建通过，JS `index-86-CwTGU.js` SHA256 `d17e7a4a35257ca2d0b8ddd54181b02cfdaa590d8ed20f2c08caf1bb13f25aab`、CSS `index-lT_iWFs5.css` SHA256 `4c30c4bf9736d29ca591fd739eb08cd3636d99e1d6319ef3375845d0c17a0ca3`；17 项实际 Chromium/Node 最终回归入口全部通过（菜单/剪贴板/工具栏、Space/外观、预览/编排、键盘/Del/连线/分组/注释/相机/模块拖放与真实关闭保护）；Linux Python 3.12 完整 687 项（678 pass、9 Windows 专属 skip，0 failure/error，531.463s，隔离实际 Blender 4.3.2）；Windows CI 待推送复验，不创建 Tag/Release。

## Unreleased · 工作流节点剪贴板（0.1.85-dev）

- .84 实际 main a76c535，Linux 678 项（669 pass/9 Windows skip）与 16 项实际 Web/Node 回归通过；固定 Kit1.19.1 重新构建后字节一致，[Windows contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52965302942) 8/8，真实 Edge 163987817800 包含 prepare-only、外观和 Space 专项全部成功；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52965302920) 与 [Web package](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52965303060) 成功，[独立 host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52965302905) 也成功，四套 CI 全绿。
- 应用内短期服务实例剪贴板：已确认源 revision 的节点/内部边/参数和递归嵌入模块快照；随机 256-bit token、30 分钟绝对 TTL、16 条 LRU 和 4 MiB 总容量、单条 1 MiB，重启或不同服务失效。不同工作流必须同 DCC，不把配置、外部连线、已有授权、分组注释、执行记录或系统剪贴板带入；禁止自动安装、网络和执行。目标 CAS、唯一新 ID、同 ref 同 SHA 合并、异 SHA/未应用参数/不可新增模块/容量失效全拒绝，保留一次撤销。
- 真实 100/150 DOM 单轮性能研究（非性能验收）：仅流畅优先模式独立减小节点阴影 A / 视口 paint containment B，fit 液态玻璃 baseline P95 拖动/平移/缩放 33.3/33.4/33.3ms，A 33.4/33.4/33.3ms，B 66.7/49.9/33.3ms；flat 黛青 focus A 50/66.6/33.4 vs baseline 50/66.7/50.1ms，累计 renderer task 混合且拖动/平移无收益。每轮实际 64 拖、64 平移、32 缩放，真实拖一笔 CAS、独立连线/撤销与端点/可见集合对照通过；初次 focus 因 Chromium DOMMatrix 精度舍入拒绝，按预先量化的 1e-5 scale 容差重测（屏幕位移和 reference exact 不放宽）。单轮候选不合并、不改变画质默认值，不声称普遍优化；[真实原始数据](benchmarks/large-canvas-0.1.84-dom-material-exploratory.json.gz)。
- 实际独立 Python 8 项+真实 HTTP 1 项全部通过（源快照与删除、跨工作流、深层 pin、损坏安装库、未知与过期、LRU、容量、另服务 token、竞争 CAS、目标 pending、不可新增模块）；现有 session/Origin/关闭门未放宽，读取不创建草稿目录。
- 实际 Chromium158 专项：复制时源快照、迟到 copy ACK、跨 Maya 工作流、拒绝异 DCC、在鼠标世界坐标/视口中心粘贴，不跳相机、重复生成独立 ID、单次 undo/redo、原生输入和只读/冻结保护。未应用的参数文本保持；实际服务器已保存但被隔离代理替换成 HTTP 400 的回执按未知处理，明确重新读取前不重放。Node 剪贴板及原关闭合同通过。官方固定 Kit1.19.1 七运行时文件校验、最终生产构建通过，JS `index-Djdk3gSd.js` SHA256 `87c443ff653866932ea199214548739a2b369f2833640f0f2e6485d78f5864bc`、CSS `index-BZwSGCG5.css` SHA256 `21aacd7276a0e233198fb70da269bed0eba548221b6c26429ce5554e37e9ccec`；17 项最终 Web/Node 真实回归入口通过（剪贴板、外观、Space、中键和 Del、现有 authoring/菜单/连线/键盘/分组注释/相机/模块库拖拽/展开及真实关闭合同）；Linux Python 3.12 完整 687 项（678 pass、9 Windows 专属 skip，0 failure/error，413.411s，隔离实际 Blender 4.3.2）；Windows CI 待推送复验。固定 EXE 0.1.51 不变，不创建 Tag/Release。

## Unreleased · 临时画布平移与 Worker 研究门（0.1.84-dev）

- .83 实际主分支 afaf803，Windows [contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52960816064) 7/8，实际 Edge job 163972933954 的 Delete/菜单及其它已执行用例通过；新增外观专项在启动 Vite 前因未准备固定 UI Kit cache 失败，未执行其行为断言。补充官方 release prepare-only 步骤，不关闭身份校验，不跳过测试。[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52960816140)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52960816094)、[Web package](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52960816129) 均通过。
- Space + 左键仅在真实画布焦点和无冲突交互时接入既有相机；先点击画布或节点，保留原生 article / 输入 / IME / 修饰键、中键、原图选择、连线、注释及历史。键先释放仍维持当前拖动；取消、关闭冻结、捕获丢失不写图。实际 Chromium158 专项通过六种主题/画质及 900×480 窄屏、节点/端口/精确连线/可见分组/注释/空白、中途松键、双击复合节点不打开、Esc、真实丢捕获、正常节点拖动严格一次 CAS 与磁盘核对。blur/visibility 为事件合同模拟，不冒称 Windows 实机系统失焦；中键仍可用于部分异步忙状态，Space 不抢占这些操作。
- 真实历史 P1 100/150 fit Worker 研究：直接 Canvas 对照完成一笔 CAS；strict 与 bounded-display 500ms 初始化保护均回退；独立仅初次无输入的1500ms诊断预算保留手势500ms/65ms准入，两个仍拖动饥饿回退，未完成CAS。W1 去双 RAF 后 strict 单轮完成一笔 CAS，主线程 task 2943.71→1629.88ms，但因果追帧 P95 146.8→227ms、最长无 blit 215→308.5ms、释放稳定时间 539→820ms 均回归；B 仍回退。实际小图端口/空白/捕获/迟到工作区/主题保护通过，但两个返回更新页后均25s ready timeout。全部隔离，**不采用为默认渲染器**，不放松保护阈值。[实际研究原始数据](benchmarks/large-canvas-0.1.81-worker-actual.json.gz)。
- 正式默认 DOM 结构和 .83 可选画质保持不变；官方 Kit 1.19.1 七运行时文件校验及最终生产构建通过，JS `index-C7UMReTv.js` SHA256 `b8ead4d3431411323ca1327c8490c9ed656c08705c408f262363465fb1e146cd`、CSS `index-nB9gi976.css` SHA256 `162b883bccf2b5bbe675fbc7f1a35ac9863dfc955ec379b655b44a7007ad3f97`。独立新云环境重新构建后字节一致。16 项最终 Web/Node 回归实际通过（Space、外观、预览、authoring、键盘、Del、菜单、连线、分组、注释、相机、模块拖放、手势工具栏及实际关闭合同）；Linux Python 3.12 完整 678 项（669 pass、9 Windows 专属 skip，0 failure/error，411.415s，隔离实际 Blender 4.3.2）；Windows CI 待推送复验。固定 EXE 0.1.51 不变，不创建 Tag/Release。

## Unreleased · 外观与可选流畅画质（0.1.83-dev）

- .82 实际 main d9fc064，Windows [contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52954428725) 8/8，实际 Edge job163951727932 的节点右键菜单、Delete、连线、键盘步骤成功；[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52954428758)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52954428738)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52954428721) 全部成功。
- 真实 .82 DOM 串行对照，仅使用固定官方 Kit1.19.1 ThemeProvider quality full/minimal（不改节点材质、业务或画布结构），100节点150连线、1600×1000 fit及2240×1280 1x局部30节点，各模式各3轮、共12轮，真实64/64/32物理输入、拖动中零写、释放一次权威事务/收据/读回与连线端点正确。三轮中位P95 full→minimal：fit drag50→33.4ms、pan83.3→50.1ms、zoom33.4ms持平；1x局部83.4→66.6、133.3→99.9、49.9→50.0ms。累计 renderer task 仍混合（fit平移1389→1674ms，focus缩放1073→1323ms）；不声称普遍性能或60fps，保留完整效果默认值，让用户自行选择流畅优先，节点颜色、几何、端口和业务不改变。[12轮原始记录](benchmarks/large-canvas-0.1.82-quality-mode-actual.json.gz)。
- 主题三种、画质两档的本机项目偏好使用同一固定 preferences/appearance.json 严格1KiB schema、单字段写、跨进程锁、原子替换和锁内读回。无配置GET与默认重复值不写；坏格式、越界值、写入或回执失败不覆盖/不切换。HTTP现有 session/origin/Host与native close admission不放宽，普通手势及图事务/历史不修改。实际后端6项通过（跨端口/跨进程锁、损坏与失败、真实已写入未返回阻断close seal、sealed拒绝、图字节不变）。
- 单Canvas研究：V3真实三主题双DPR小图严格phase-on视觉全部通过，分组/注释native AX、Tab/Enter/Space、真CAS及held ACK guard通过；phase-off仍复现原2个小icon失败。实际旧冻结100/150 P2静态图层、P3safe严格cache、整数相位sprite P4、Bitmap P5、光学降级P8、P7 CSS camera及world memo等单轮探索未全面达到基线及交互门，P7仅局部pan任务减少、zoom回归，全部保持隔离；不能以小图视觉或单轮结果宣称新画布流畅。[真实研究记录](benchmarks/large-canvas-0.1.82-cache-research.json.gz)。正式默认 DOM 继续使用。
- 实际 Chromium158 外观专项通过：六个主题/画质组合、不同 sidecar 端口重启、真实持久化与历史字节不变、窄屏键盘、关闭冻结、真实写入但回执异常的显式重读、损坏配置不覆盖、离线预览本地持久化。失败提示固定在状态栏，浏览器验证画布坐标/尺寸不变；跨端口持久化指重新读取/重启，不承诺多窗口实时同步。正式固定 Kit1.19.1 完整构建通过（7 个运行时文件），JS `index-BU2MrrST.js` SHA256 `bd5d7583b5af829c202ee847922831ce06d65e8765790ba2fa8f17abfcdfcd10`，CSS `index-Dd6_GCOT.css` SHA256 `7e7a088639741b65fae0e0c302cb7dccb51cd5ecccdd04e0a1fad0e283679d07`；最终 17 项实际 Chromium/Node 回归入口全部通过（含外观专项、节点右键、Del、连线、图库、键盘、相机、拖拽、注释、分组、展开、插线、搜索）；Linux Python 3.12 完整 678 项（669 pass、9 Windows 专属 skip，0 failure/error，404.966s，隔离真实 Blender4.3.2）。最终 Windows CI 待推送复验。固定 EXE 0.1.51 不变，不创建 Tag/Release。

## Unreleased · 节点快捷菜单与真实画布渲染研究（0.1.82-dev）

- .81 固定提交 57ad542 的实际 Windows CI: [contracts](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52943324621) 8/8（真实 Edge 含 Delete/收藏）、[native](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52943324814)、[host](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52943324695)、[Web](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52943324739) 全部成功。
- 选区节点右键菜单只复用已有图编辑、聚焦、复制、分组、删除及复合节点控制器；菜单是临时视图，保存前核对工作区、修订号、选区及当前真实入场状态；单/多选覆盖，输入框、端口、连线和空白搜索行为独立。独立审查发现窄窗滚轮会关闭菜单并缩放画布、焦点项滚动不可见，最终增加菜单内原生滚轮隔离、键盘焦点揭示；原生 Kit article 的 Shift+F10 以实际焦点节点为准，Esc 恢复触发焦点；窗口缩放、页面隐藏与失焦清理。
- 真实 Chromium158：初版及最终精修菜单专项均通过；最终实际 Shift+F10、原生 Tab 至另一 article、方向/Home/End/Enter/Esc、窗口窄至 900px 后溢出菜单的滚轮/焦点显现、三个主题、聚焦中心 2 CSS px、创建分组一次 layout 与 undo、复制/Delete 一次 edit 与 undo、复合节点进入/只读返回、端口/精确连线命中/空白右键、输入框与取消无写入均通过。合成 window blur 仅监听合同烟测，不冒称 Windows 实际窗口切换。原 13 项 Web/Node 回归（Delete、键盘、连接、插入、分组、注释、相机、模块拖拽/收藏、搜索、编排、preview）全部通过；最终固定 Kit 1.19.1 七文件官方构建 JS `index-DAxi_vwp.js`、CSS `index-BShv5o83.css`，固定 EXE 0.1.51 不变。Linux Python 3.12 完整 672 项，663 pass、9 Windows skip、0 failure/error（401.749s，隔离真实 Blender 4.3.2）；Windows 新 CI 待复验。
- 性能专项（**研究不入产品**）：2240×1280 zoom1，100节点150边、30可见，O/A2/B2 独占9轮全部通过真实15次图替换及4次 undo/redo，平移 P95 100→116.6/116.7ms，缩放50.1→66.6/66.7ms，拖动83.4ms持平。候选不采用，[原始记录](benchmarks/large-canvas-0.1.81-envelope-cull-rejected.json.gz)。
- 独立单 Canvas 原型与真实 DOM 共18轮（两尺寸、O/C/S各3）：1600×1000 fit，单Canvas静态拖动版本 P95 drag 49.9→16.8、pan66.7→16.8、zoom33.4→16.8ms；2240×1280 1x 局部 drag83.3→16.8、pan116.7→33.4、zoom50→16.8ms。但局部renderer任务累计反而增加，且原型无真实编辑事务/完整材质/键盘无障碍，不是产品性能；[原始记录](benchmarks/large-canvas-0.1.81-single-canvas-exploratory.json.gz)。
- 随后接入真实 App 的隔离单Canvas候选，同一 100/150 数据和真实 Python CAS 的拖动/平移/缩放，单轮探索 fit P95 drag33.4→183.3、pan66.6→233.4、zoom49.9→183.4ms，1x 局部66.7→266.7/133.3→400/50.1→183.4ms，**完整材质实际性能显著退化，不替换现有画布**。精确同材质、同缩放有界 sprite LRU 的第一次 fit 研究缓解到66.6/66.6/50ms（15938 hits，115 builds，643144 pixels仅理论表面，不是显存测量），拖动仍差于基线。真实单次释放、权威收据核对及线端点均通过；该单对比不能证明一般性能，未覆盖注释/分组/无障碍和 Windows；视觉一致与缓存方案继续独立验证。[原始记录](benchmarks/large-canvas-0.1.81-integrated-canvas-experiment.json.gz)。不启用新渲染器、不改变实际发布面，正式帧率仍未达目标。

## Unreleased · 选区删除与画布性能诊断（0.1.81-dev）

- 对照 [ComfyUI 官方快捷键](https://docs.comfy.org/zh/interface/shortcuts)，旧 Web 仅方向键与 F，删除需检查器按钮；新增实际画布焦点无修饰 Delete、选区工具栏操作（快捷键标记），单/多选走严格 remove-many 一项，1–128唯一且存在节点，现有 edit CAS 与历史不放宽64项批次限制；关联连线和空组清理、剩余组成员/注释/未选节点/固定模块清单保留，不自动绕接产物流。若不能保留本次撤销快照则拒绝原子写入。输入焦点、搜索、对话框、只读、空选、重复按键、正在拖动/保存或冻结不响应。
- 后端新增 4 项（最大128一次、原64项仍拒绝、真实重启/历史、旧修订和非法请求不改字节、历史容量拒绝）；独立实际 Chromium158 与根再次通过：100节点150边真实删除/undo/redo/工具栏逐笔真实原子工作区替换仅一次，小图单多选、组/注释、原生输入删除、只读子图、真实held节点位移/中键平移、按住重复无误删。原键盘、编组、拖放、定位、连接、搜索、authoring、preview等回归通过。
- .80 实际 Windows contracts [52940789530](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52940789530) 首次7/8；真实 Edge job163906196820 首次 library-authoring 收藏旧固定版本的展示5秒超时且按钮仍disabled；不能断言为业务根因。其余7项（含 Windows 3.8/3.12、新drag、close fixture所在job）通过。独立 Linux 复验直接等待真实favorite-set响应200、返回精确 pin 后断言展示，仍保持应用12秒超时/鉴权/数据检查不变；不伪造成功或静默跳过。已单独重跑此 Edge job 163910095331，原失败 library-authoring 步实际成功，整 job 最终成功，.80 四个 workflow 全部通过（contracts 8/8；其余 Native/Host/Web 成功）。
- 冻结最终 .81 Linux Python3.12 672 项，663 pass、9 Windows skip、0 failure/error（620.579s，隔离真实 Blender4.3.2）。11 个原 Web/Node 入口与独立 Delete/收藏真实入口均通过（13 个共计），Delete 独立 QA 再次通过。官方固定 Kit1.19.1 完整根构建 JS `index-BbakIjga.js`、CSS `index-CrlrnakB.css`，固定 EXE 0.1.51 不变；当前 .81 Windows 新 CI 待验证，不创建 tag/release。
- 性能专项真实 Chromium158 2240×1280 zoom 1，100/150、初始30节点可见，单次独立 CDP LayerTree诊断基线、节点远域退役、连线保守Bezier凸包裁剪均通过功能、15次原子替换与4 undo/redo。节点候选实际平移卡片合成层100→75、draws 100→57、面积4,228,192→2,313,018（非显存）；但该诊断平移P95 100.1→133.3/133.4ms，六类累计renderer task 11235→9545/9192ms，不能据累计值或单次带诊断结果宣称操作改善，两个候选均**未纳入产品**。原始指标与LayerTree分类汇总见[诊断记录](benchmarks/large-canvas-0.1.80-cull-diagnostic.json)。后续独立覆盖包络预热与空闲退役，正式3+3独占无trace、fit/局部视区、真实可见/穿屏/HIT与操作保真均达标方合并。对照 [ComfyUI 源码](https://github.com/Comfy-Org/ComfyUI_frontend/blob/main/src/lib/litegraph/src/LGraphCanvas.ts) 可见域、分层dirty绘制与连线保守边界设计，只借鉴理念，不承诺复制其帧率。

## Unreleased · 模块库拖拽直接定位（0.1.80-dev）

- .79 最终实际 CI contracts [52935692357](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52935692357) 8/8（真实 Edge163889233010 含三个 library-placement 新入口），Native [52935692394](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52935692394) 3/3、Host [52935692322](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52935692322) 1/1、Web [52935692345](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52935692345) 通过。
- 真实 .79 1680×980 Chromium158 侧栏卡片鼠标 (103,858.77) 拖到画布 (1044.2,674.65) 前后4节点、0 edit。对照 [ComfyUI 官方画布](https://docs.comfy.org/get_started/first_generation)，.80 新增鼠标卡片拖放：5px 阈值、本地固定身份/版本/摘要、真实 pointer capture、每帧至多一个轻量轮廓；当前变换下取整左上坐标，合法范围 ±100000；既有节点、注释、分组标签、编辑控件、端口和命中线拒绝重叠；仅释放一次真实 CAS add 或 add-installed，保持相机，无自动接线、重排和入组，原加号/双击继续自动找空位。预览高度保守估计，不承诺与最终每种卡片高度完全一致。
- 预览使用起始逻辑障碍矩形，释放重新实测一次 DOM；无每帧逐节点测高。Escape、外部释放、失捕获、失焦、切换工作区、轮缩放、视窗变化或冻结均清空，不写图；非鼠标/合成 pointerup 不完成提交，普通点击/双击/收藏按钮保留，拖回卡片不误加。仅 Web authoring 显示 grab，不将只读预览冒充可编辑。
- 独立 QA 实际 Chromium158 三轮全过，最终严格 wheel 实际改变缩放且取消；真实 builtin、已安装旧版 digest 与新版共存、嵌套 composite、精确坐标、一次编辑及撤销/重做、节点/注释/分组标签/矩形冲突、外部释放和切图、原加号/双击。最终严格测试在根和最终独立构建再次通过。原 close-admission test-only bundle B/C 新增真实拖拽 pending 判定、冻结取消与松手零写，无生产 IPC 改变。新增两个永久 CI 入口；触摸未实现，不冒称 Windows WebView2 或真实 DCC 实机。
- Linux Python3.12 实际668项、659 pass、9 Windows skip、0 failure/error（606.010s，隔离真实 Blender4.3.2）；14个 Web/Node 回归加真实 drag 专项通过；最终 cursor 样式调整后实际 drag/preview 与 close fixture 同样过。正式 pinned Kit1.19.1 完整根构建逐字节等于独立最终测试资源：JS index-6h5v0OKz.js、CSS index-R6Gf47BF.css。固定 EXE 0.1.51 不变，不创建 tag/release；最终 Windows 新 CI 待验。
- 大图 Chromium158 1600×1000 100节点150连线独占真实烟测：64次鼠标移动有效预览后取消，测得 viewport Rect 64、节点高度读取0、SVG改写0、图持久写0，预览P95 50.0ms，仍明显未达目标；本轮普通手势亦完整验证3次原子图替换、端点<0.00004px，P95 drag 50.0ms、pan 83.4ms、zoom 33.4ms、wire 16.8ms、groupDrag 49.9ms。这是单轮功能诊断非 A/B，不声称帧率改善；[原始数据](benchmarks/large-canvas-0.1.80-library-drag-smoke.json)。后续专项只做有独立真实证据的可见域、合成/栅格和连线优化。

## Unreleased · 画布模块库添加与相机连续性（0.1.79-dev）

- 实际 .78 最终 Windows contracts [52854760085](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52854760085) 8/8；Windows 3.8/3.12 各 353 项、335 pass、18 skip，真实 Edge 产物场景通过；native [52854760062](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52854760062) 3/3、host [52854760102](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52854760102) 1/1、Web [52854760059](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52854760059) 成功。
- 对照 [ComfyUI 官方画布编辑](https://docs.comfy.org/get_started/first_generation)；真实 Chromium158 1680×980 同一模板，中键平移并滚轮后相机 (250.079,286.98,1.29046)，旧 .78 侧栏添加“输出位置”后 (32.5,192.297,0.883193)，根因是无条件 fit。最终候选同样操作后 (250.079,317.968,1.29046)，仅约31px揭示，原缩放不变、一次真实 add 事务。
- 仅模块库加号/双击：近可视中心的整数合法空位，覆盖现有节点实际 DOM 高度和注释、坐标限制 ±100000。区间搜索替代初版笛卡尔积 O(N³)，独立 6200 随机/小网格穷举合法、无碰撞；128 节点合成算法约 3–5ms（Node、未含 DOM，非浏览器帧性能）。只在用户添加时测量，不增加平移/缩放逐帧 DOM 读取。密集区域最小移动揭示、非常大或极端缩放的卡片保留缩放，必要时居中；不宣称全部卡片可见。
- 独立真实延迟回执测试先复现旧候选中键捕获被 ACK 中断、隐藏更新页造成跳动；最终保持同图 add ACK 中的真实中键捕获，继续拖动+60/+40 CSS px 正确，主动缩放/平移/切页前后不覆盖相机；不改变 CAS、重复添加拦截、原有编辑/执行安全边界。未分组真实高480px节点避让、极端坐标及多高度、注释边界验证。新增 3 个永久测试入口和 Windows Edge CI。
- Linux 云实际 Python 3.12 共 668 项（659 pass、9 Windows skip、0 failure/error，482.343s，隔离真实 Blender4.3.2）；本机 Chromium158 / Node 13 定向入口全部通过：placement pure/真实添加/延迟 ACK（最终有界等待版再次通过）、camera motion/真实相机、connection、group、keyboard、search、authoring、library、preview、kit identity。最终官方固定 Kit 1.19.1 完整根构建，与独立测试目录 dist 所有文件逐字节一致；JS `index-Dgf18TGY.js`、CSS `index-BFSVHqGD.css`。固定 EXE 0.1.51 不替换。此次修复交互正确性，未宣称 100/150 画布普遍达到帧率目标；新 Windows CI 待推送复验。

- 独占真实Chromium158 同一 100节点/150边普通 SVG 画布单对功能烟测（先候选后基线，同 .79 core）：两轮实际 3 次图原子替换、拖动/连线/撤销与端点误差 <0.00004px 均通过。P95基线→候选：drag 33.4→33.4ms；pan 66.6→66.7ms；zoom 33.4→33.4ms；wire 16.8→16.8ms；groupDrag 33.4→66.6ms；两者严格帧门槛均未达。仅一对，不能推断性能回归/提速，[原始数据](benchmarks/large-canvas-0.1.79-smoke.json)。

## Unreleased · Windows 私有证据目录规范化（0.1.78-dev）

- .77 实际 contracts [52851881455](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52851881455) 5/8：Windows3.8 job163611298380 与 Windows3.12 job163611298395 均349项、3失败18skip、无直接身份异常；原 Windows 3.12 直接两项异常已消失，新增真实原生文件身份专项通过。Edge163611298052 新固定响应验证明确400 missing-witness，原导出仍成功。
- 只含测试诊断的分支提交 [4ed8580](https://github.com/zgy-team/Zgy_Workflow_Studio/commit/4ed8580bc233f2c45d978bd9178f5fa4add5b930) 实际 CI [52852849500](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52852849500)，Windows Edge163614588168、Windows3.12 163614588511 和 Windows3.8 163614588268 **分别明确** capture/receipt 和 seal/journal 两处 path-not-canonical、absolute=true canonical=false linkSafe=true sameNativeID=yes，FBX 和 OBJ ledger=succeeded、seal=missing。诊断只输出固定阶段和布尔值，不泄露私有路径、令牌或原始回执。并非原生文件ID问题残留或浏览器超时。
- .78 仅私有已存在可信目录固定 receipt/web/ledger/seal 四文件：原始及严格规范路径祖先检查、Win32 同目录卷ID/文件ID；原/规范普通文件身份一致且独立单链接，首次 native 身份绑定 digest 实际打开句柄、规范目录身份及完成后原/规范路径回读。Seal仍独占新建，Windows记录实际写句柄卷/文件ID，再关柄后核最终字节与身份；不覆写旧证明。用户产物 strict路径与原始回执内容/任务绑定不放宽、未改GraphAuthoring/Native runner历史/队列路径、不迁移旧记录。POSIX不走新原生规范化分支。
- 新增 3 项实际 Windows 直接 alias/strict output/目录替换检查和一项真实 HTTP 私有大小写别名 FBX、OBJ、队列重启/历史重启和不重复执行测试；保留旧 raw TEMP 入口与原 3/6s 预算。Linux和 Windows 复验结果分开记录。

- .77 其余实际 CI [52851881465](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52851881465) Native、[52851881366](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52851881366) Host-view、[52851881330](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52851881330) Web package 均成功。
- 修复预验分支 [22eda6d](https://github.com/zgy-team/Zgy_Workflow_Studio/commit/22eda6d10d6554c9399894950da646dfac4f96ba) 与 .78 的两个生产文件及两个测试文件逐字节相同，仍基于 .77 其余源码和旧 dist，无主分支改动。实际 [52853829268](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52853829268) Windows 3.12 job163617899571、3.8 job163617899616 均完整合同通过；两者 authoring 353 项、335 pass、18 skip、0 failure/error。原有三项错误和新增四项 Windows 专属均通过；真实 Edge163617899394 已通过实际 artifact-integrity-authoring 浏览器步骤，完整 Web job 后续步骤待收尾。此为同修复源码预验，不是最终版本所有 Windows CI。
- 冻结 .78 根集成 Linux Python 全量668项、659 pass、9 Windows 专项 skip、0 failure/error（352.417s，隔离真实 Blender4.3.2）；实际 Web/Node 五项全部通过：Kit identity、preview、合成产物实际Chromium、真实Blender FBX/OBJ 当前和历史校验及篡改拒绝、native-project sidecar edit/restart。真实官方 Kit1.19.1，普通6文件 ZIP132711B SHA256 `f6c4c6284a5b466470559bd4f7111e3060dcf08d2214a580d13718fdf356e409`，固定 EXE 不改，不创建 tag/release。

## Unreleased · Windows 产物原生文件身份核对（0.1.77-dev）

- .76 实际 Windows 3.12 合同 job163604193459 (346项、3失败2异常18skip) 的直接证据：普通 seal/ledger 文件在 `artifact_binding.py:93` 比较路径 stat 与打开描述符 fstat 时 `_same_open` 误拒。Windows3.8 job163604193385 346项3失败18skip（直接测试未失败），三个真实HTTP检查均无可用证明；具体3.8失败阶段尚待新CI，不猜是哪一字段。Edge job163604193378 在实际产物校验按钮后12秒未出现结果，后端无可核对证明，不是简单延长等待。Linux真实Blender与 Chromium原结果通过。用户已告知 Windows 暂不使用此校验按钮。
- Windows 路径及真实打开描述符均统一用 Win32 GetFileInformationByHandleEx：FileIdInfo 128位文件ID与卷编号、FileBasicInfo创建/写入/变更时间、FileStandardInfo大小/链接数/非目录/未待删除、FileAttributeTagInfo属性/重解析标记和GetFileType磁盘类型。同种原生身份在前、打开句柄和后核对；路径取证以FILE_READ_ATTRIBUTES的独立no-reparse句柄完成，不能忽略inode、链接、ctime或SHA。所有证据路径仅已知本地驱动器、未知/reparse/硬链拒，原POSIX身份及边界不变。Windows .76旧五字段证明不被重新解释为新六字段；即使相同尺寸/时间/内容替换仍需真实身份匹配。仅封存记录固定失败阶段，非用户路径/secret/异常原文；UI继续保留安全错误。同步 IO 软预算原样。微软官方API说明及CPython 3.12 stat变化已核对，具体CI未列哪个字段，不声称已确定 st_ino 或 st_ctime 为唯一根因。
- 独立新增真实Windows普通文件 path/descriptor 六字段一致、同字节替换拒、硬链接拒三项（Linux明确skip），实际Chromium测试检查每次真实固定runId/nodeIndex HTTP响应和DOM，错误时立即给出安全固定诊断类别，不打印文件路径/凭据或降低12s门槛。初版候选 Linux直接+真实Blender HTTP11/11、独立合成真实Chromium通过，最终候选直接4/4及Win专属3skip；完整整合及真实Windows待验证。

- .76 实际 Windows native [52849773671](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52849773671) 3/3、host-view [52849773938](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52849773938) 1/1、普通 Web [52849773650](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52849773650) 通过；contracts [52849773609](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52849773609) 5/8 通过，前三项失败见上。不能将这些结果称为 .77 Windows 验收。
- .77 冻结根集成 Linux Python 全量 664 项运行、659 pass、5 Windows 专项 skip、0 failure/error（363.980s，真实隔离 Blender 4.3.2），五项实际 Web/Node 定向回归全部通过：Kit 身份、真实预览交互、合成产物浏览器、实际 Blender FBX/OBJ 当前与历史校验及篡改拒绝、实际 native-project sidecar 编辑重启恢复。普通 6 文件 Web ZIP 132712B，SHA256 `a7f5ee658ec1df0cce45ca5666757458ff6bb84bc13f59e699c5ee554e068a4c`；官方 Kit 1.19.1，固定 EXE 无改动，不创建 tag/release。实际 Windows 3.8/3.12 及 Edge 的专项复验待新提交触发。

## Unreleased · 受控产物证据与骨骼 Action 覆盖（0.1.76-dev）

- .75 remote 五组实际 CI 全绿：native panel proof52844398818 job163585887974 真 Windows Tk 控件、掩码清空、重配/过期与在途自身 WM_CLOSE（合成宿主）实际通过；旧 host-view52844398921 与 DevOwner52844398805（实际用户注释唯一保存、完整退出），contracts52844398753 8/8、Web52844398720成功。固定 EXE 未替换。
- P2 产物路线 A 首个可用切片：显式授权 Web 后台运行/队列成功后，当前与历史具体 Blender 基础 FBX / 指定帧 OBJ 主输出可点「校验产物」。仅在原子成功 child receipt 仍在且真实执行器确切核对输出后，记录固定两 producer manifest/module hash/output port/type、运行/workspace/修订/授权输出根与文件身份、原始 child token/receipt SHA 与内容 SHA；整次运行成功才封存 schema 1 本地证明，严格 journal/ledger 原始身份与摘要重复核对。现有 schema1 只证明路径/成功，不被误当作内容摘要；旧记录无凭据、未知/取消/错误、文件缺损/更换、链接/重解析/硬链、超预算或不合身份拒绝。真实本地目录身份预先绑定，Windows UNC/远程映射/未知盘拒绝；按块读取软预算（3秒见证、6秒校验，非可强制中断的系统 I/O 硬超时），文件≤32MiB、每run≤8、总≤64MiB、receipt≤64KiB、单份metadata≤1MiB。只允许原鉴权 API runId 和数字 nodeIndex，不接用户路径，不解析模型、重跑、写入/覆盖、不改变队列；不提供任意命令或 Common postprocess。独立校验锁、用户显式点击、过期响应不污染当前详情。证明是本机记录完整性校验，不是签名或同用户恶意重写全历史的防护，亦非模型质量。
- 独立真实 HTTP 7/7，实际 Blender4.3.2 FBX direct 与 OBJ queue/重启，大小/摘要/原输出不变；无/坏/错 child receipt、坏/交换seal、改ledger后恢复原字节仍拒、同尺寸+mtime变化、硬链、超预算、错root/selector/无授权、删文件拒绝，无重放。最终真实Chromium + Blender 当前/历史按钮（实际本机HTTP、无拦截）、独立对象选择/旧文件篡改清空旧结果而当前OBJ不受影响，3次固定请求、无自动校验/重新导出或写入。合成 producer 的真实Web控件与执行链也通过；不是实际 Windows DCC。CI新增真实Edge用户控件的合成fixture。尚不发布新Common节点、跨节点FileSet、组合ZIP、Maya 或跨DCC产物；路线A仅首个实际用户可用的结果阅读切片。
- P2 新 `builtin.blender.inspect.armature-action@1.0.0` manifest SHA256 `4d8ea7e3aecd4cadfd711ea889e102264e12fbcf8c8c89ede2047ee4382c8642`、索引根 `31b42754469760e485b13c16b0671d7ce0d7985f143b73204036a545e27805a3`，51基础+4复合，旧54 manifest逐一原始字节相同、旧50索引原序值不变。实际仅 Blender4.3 非分层活动 legacy Action；4.4+/slot-aware 不适用，先拒绝不准确的API再读曲线。逐对象骨骼 RNA 转义准确匹配、共享Action不同骨架、使用五类基础变换通道与 use_deform 全/变形骨骼区分，统计存储关键帧/采样/静音/空/非法索引/其他路径，不读取 key time/value/插值、NLA/driver/constraint仅数量且不求值，不能推断动画质量、越界或烘焙。无Action/空Action及不适用区分。限定骨骼/约束/NLA/driver/curve/point数量及256KiB报告。真实 Blender4.3.2 current/saved 4/4（含引号反斜杠骨骼、未保存键值区别、sourceSHA/场景状态不变、不覆写，以及真实小阈值累计边界，不宣称实际最大数量压力）；HTTP+真实Blender2/2，真实Chromium20项概要/历史/凭据与篡改拒绝/未重放，旧 skin-coverage真实验收通过，Qt6.8.3 gallery精确DCC/分类/双击实测。新版slot-aware纯合同拒绝，不冒称新版DCC实测；README明确支持范围。
- 固定Kit1.19.1 官方七runtime重验证，普通 build JS index-CCiWkKpT.js SHA256 `bae38b0eb88c1bbc667580cf213847e8090658998aecb572d386dd725a979e75`、CSS index-BypRFr46.css SHA256 `93bbae6e36ce92c996ecbd936b724e2134a96bf30d725f575d24c98fc186efce`、snapshot `3cf7ddded4e23534cf00a3fcbc2e525eed549dff2542322d3693a876e75be693`；普通ZIP132711B/6文件 SHA256 `b54d7dbd868063960a30b1f4a8278a04ac0e7da872fdc4e942455f9020970f43`。固定 PE0.1.51 SHA256 `dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366` 未变，无 Tag / Release / 正式签名。冻结整合真实 Python3.12 全量661项运行659通过2 Windows专项skip0失败（652.939s）；实际 Chromium158/Node52入口全部通过（含六项真实 Blender 报告以及真实 Blender FBX/OBJ 产物完整性用户入口；另合成实际浏览器入口），Qt6.8.3 gallery、全部旧54清单验证及独立审查通过。新 Windows 实际 CI 待验证。

## Unreleased · 单窗口本机宿主控制、蒙皮覆盖与跨节点产物路线（0.1.75-dev）

- .74 remote 基线四组真实CI已全绿：Host52839380037 actual Windows WebView2合成宿主/真实wrapper离线build/check、非TTY拒绝、owned Q/X/正常EOF；Contracts52839379843 8/8，原两 Windows3.8/3.12各324测试15skip0失败，端口证明修复；Native52839380063 3/3及Web52839379926 success，未更换固定PE。
- P0/B2 新显式源码开发入口 `StartHostViewCompanion.cmd panel`（亦可用已安装 Python Tk 直接运行）。单个本机 Tk/ttk 窗口选择 Maya/Blender，掩码用户输入、提交清空、重新配对先撤销旧连接/读取，连接/读取、Blender数量报告与当前选集资格检查、清空/断开；不导出、不自动重连、不读写剪贴板、不记录秘密、不启动浏览器/普通Web、不引入任意路径或脚本。结果仅既有严格脱敏字段。单 non-daemon owner 工作线程串行，过期/错误清旧；按X冻结新操作、清秘密/结果，等待在途操作真实结束、owner.close与线程完成才退出，未确认保窗，不强杀。原终端使用的 check/build/run 和原生 P3/固定 EXE 不变；缺 Tk 或显示直接说明并拒绝、不安装。仅开发版原生控制，不冒称最终 UI Kit 或正式部署。
- Panel 独立真实本机 bridge 两套合同7/7：Maya仅快照、Blender真实查询、无/无效重新配对撤销、过期、在途关闭/迟到结果丢弃、关闭前排队码不保留、已完成未消费结果撤销；实际 Blender4.3.2 `HOST_VIEW_NATIVE_PANEL_REAL_BLENDER_CONTROLLER_PASS`，原场景指纹不变；原配对/只读 companion 真实 Blender→Chromium 路径也通过。整合真实源码 `panel` 在无 DISPLAY 环境明确错误退出2；本机 GUI 隔离环境不能创建 Unix X socket，未冒称实际Tk widget已验。新增 Windows 真 Tk 实机合成宿主 CI，掩码字段/即清、按钮、过长及失败重配、过期投影即时清除与操作禁用（只注入测试局部时钟、不减生产期限）、实际自身 HWND WM_CLOSE 在途读取/EOF、独立源入口退出。实际 Windows 新 CI 尚待验；不是 Windows 真 Maya/Blender。
- P2 `builtin.blender.inspect.skin-coverage@1.0.0` manifest SHA256 `0d3f7e845734e5634e6fa3b937c64d90df52610280785f236a0f9e641ec4dd8c`，索引根 `91755dd9290919e244497a631316fa8747691b932a452dbd718684fc69013044`。50基础+4复合，旧53 manifest与旧49条索引逐项精确保持。固定 Blender Object Mode、明确单一可用 ARMATURE 变形修改器/骨架、顶点组模式且无包络/掩码；实际 use_deform 骨骼名匹配对象自身组索引，按对象而非去重处理共享基础 Mesh。统计零正权重、正权重和偏离1（0.001）、多于4影响骨骼均为参考，不宣称最终变形、FBX或绑定合格；不适用分组明确原因无计数。限制累计顶点100万、modifier4096/group4096/bones32768/权重条目400万/JSON256KiB，独占发布、严格回读和数学边界重算。真实 Blender4.3.2 当前及保存场景：共享Mesh对象不同骨架权重映射、9对象含7种不适用、权重未保存差异、源SHA/场景状态不动，1m顶点/4096组cap、用真实低阈值夹具证明累计22权重条目边界拒绝，不冒称实际400万压力；实际HTTP授权路径、Chromium14项概要/历史/原收据删除或修改/过量拒绝、只启动一次；旧材质检查回归通过，实际Qt6.8.3 gallery新增分类DCC精确筛选/双击加入通过。报告仅基础数据现状、未求值。
- P2 新 [ARTIFACT_DATAFLOW](ARTIFACT_DATAFLOW.md) 规划路径：现有 FileSet/独立 Common 后处理未接执行链，计划从已验证上游产物/运行身份/收据/有界只读检查入手，再独立后处理；不将旧规划模块标记可用，不接受任意路径/命令或未验证上游自动重跑。
- 整合普通 Web固定Kit1.19.1官方七运行文件，JS `index-D9K2AyAm.js` SHA256 `3ca6cd9517d340cbd903e3c4500c3d399e22730eedcf8c5931e2fd1bdad1ed10`、CSS `index-DA0FLGqU.css` SHA256 `27b62e021233de43b1d2a4f6d6f886c69905bb3f2736f4382e73aea559e6ecd3`、snapshot `742753c421306f3490fcfcbd147b7e702beac0a3ee894301a2932a8c66f5c6ac` 重新生成逐字节一致，普通ZIP131712B/6文件 SHA256 `5c319940fe8b769de9f8102dbb6bbb8558eae42f96aafc4d0c2c76de8ea87fa9`。固定 PE0.1.51 SHA256 `dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366` 未变，不发布Tag/Release、不生成正式签名。最终实际 Python3.12 整合全量 644项运行642通过2 Windows专项skip0失败（586.438s）；真实 Chromium158/Node 完整48入口全部通过（含transform/mesh-budget/topology/material/skin-coverage 五项真实 Blender 报告，真实工作流确认和回执）。另原生开发 panel 7合同、真实 Blender controller、原 companion、真实 Qt gallery 如上；未冒称本地实际Tk GUI。

## Unreleased · Windows 宿主查看器终端输出编码兼容（0.1.74-dev）

- .73 实际 Windows 3.8/3.12 合同 job 163552812589、163552812484：`test_explicit_build_is_locked_offline_and_requires_exact_artifact` 在 tools/host_view_companion_launcher.py 中文状态 `print` 遇 CP1252 strict `UnicodeEncodeError`；默认 check 合同因捕获错误返回 2。实际独立原生 host-view job163552811716 在用户 wrapper 离线 build 步骤只打印泛化转义错误、尚未完成新合成宿主验收。根因以相同 CP1252 strict Python unittest 命令复现 1失败1异常，独立双 TextIOWrapper 确认 build 在启动 Cargo 之前失败；不将原 native 泛化错误的具体原因视为已证实，仍需新 Windows 原生验收。
- 仅改人类可见宿主启动器/controller输出，UTF8中文保留，不可编码时使用可读英文及必要转义明确真实原因，Cargo诊断保留，不改变私有 stdout frame、配对秘密、终端信任门槛、全局编码、离线构建或固定EXE。实际 CP1252 strict 双stream 成功/拒绝/具体失败/Unicode Cargo诊断/帮助命令；旧相同测试1fail1error → 4pass、1 Windows锁专项skip，正常UTF8 6 companion合同通过。独立审查也验证 check0/run委托一次、非TTY拒绝/未创建viewer、帮助exit0、受控Cargo失败保留实际诊断；未冒称 Windows 真实终端或 Cargo 已实机通过。
- .73 实际 native52834653340 三个 job全绿：新 DevOwner 163552811763 源码实际构建、有效 check、篡改拒绝恢复、`OWNER_DEV_USER_WORKFLOW_CLOSED`、`Developer actual UI note persisted exactly once` 及退出后校验；普通签名隔离和许可证据均通过。Web52834653290 success，Contracts52834653314 除两个 Windows 编码失败外，其余6个（两Linux、native-fixed、Qt、Web、close admission）全通过。固定EXE未替换。
- 重建后的首次整合630项实际测试出现唯一非产品编码相关错误：owner-loss测试对退出中的旧HTTP GET得到 IncompleteRead（0/722），同一测试独立5/5通过。测试证据本身应直接核对旧固定回环端口，而非通过HTTP返回或任意OSError猜测是否停止。只改测试，原8秒不变，必须实际新TCP ConnectionRefusedError；连接成功/timeout不能通过，其他错误保持失败。真实局部监听器0/722截断→实际接受新探测→关闭→明确拒绝与持续打开不通过两回归；开发关键场景各10轮共30/30，独立审核真实新用例三轮6/6，生产服务未改。最终冻结后真实 Python3.12 全量632项运行630通过2 Windows专项skip0失败（375.160s），未降低验收标准。
- 恢复后根实际 Chromium158/Node 4项定向检查（Kit、preview五次发布记录、native-project sidecar持久化、真实authoring）均通过，独立 real Blender4.3.2→private controller→Chromium 浏览器入口通过。固定Kit1.19.1官方锁七运行文件，普通 JS `index-B4TzApbL.js` SHA256 `965283856685064a6350e5f14eba9493dbc61b25aeae9187928ce15bb7576329`，CSS `index-YcJpkVa2.css` SHA256 `aa4f12c90d1fde00b7e6b9f8a1dc79a87fd2f42b7afed3fc7089aa2bdadaf360`、snapshot SHA256 `5d8395f97e83e6339bfd4156d8f92e0ddf8ffc36a701329dccaa11c2cae350a4`；普通ZIP131511B/6文件 SHA256 `f53c7152783a17041230d944da72ad766a50f985091409742fe7d418a1737550`。原49基础+4复合全部53 manifest与索引逐字节保持不变，固定PE 0.1.51 SHA256 `dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366` 未变；不发布Tag/Release、未配置生产签名。新实际 Windows CI待验证。

## Unreleased · 独立开发入口、更新状态与 Blender 材质分配（0.1.73-dev）

- P0 新 `StartDevOwner.cmd`：默认 check，显式 build（可指定 offline）与 run。源码/core/native/Web/Kit 版本、源码摘要、实际独立 PE/资源及编译身份精确核对，旧版本或篡改拒绝；正常 P3 和固定 EXE 不变。独立 staged 构建保留旧可用资产并在错误回滚，旧 config/普通 dist 与 snapshot 不写。实际 Linux 明确离线依赖准备与六文件带许可证开发 Vite bundle 成功；另独立开发者曾确认空 npm 缓存失败无联网回退。整合后 .73 独立 archive 普通八文件（固定 PE、snapshot、六 dist）逐字节一致，真实 Chromium 用户输入未保存草稿阻止关闭、保存一次、P4 两次确认证据、浏览器页面正常关闭通过，非 Windows 原生本次实测。7 launcher 合同覆盖只读、版本/资源/PE/marker、互斥、首次失败、回滚与固定路径运行；新的 Windows CI 使用真实 wrapper 未构建检查、显式 build/check、篡改拒绝恢复、实际 WebView2 保存与关闭；待远端运行。
- P0 `StartHostViewCompanion.cmd`：同样默认 check，显式离线 build 与 run；本地固定工具链、源码/生成 PE 与本版本身份、Windows OS 持锁。私有 viewer 协议双端精确版本；POSIX 与 Windows 原生终端输入在窗口退役时可取消，秘密不回显、终端模式恢复。普通关闭通知、退出码、stdout EOF/reader 与错误退出分开；未授权网页无配对材料/通用 RPC。整合实际 Linux Blender4.3.2 → 私有控制器 → Chromium158 通过；独立 final archive 的真实 POSIX PTY 用户终端完整配对、读取、统计、检查、断开及 q 正常退出（未回显秘密、私有子进程 EOF、场景不变）通过，6 合同含真实 POSIX PTY 部分秘密取消恢复；启动器 3 合同通过，Windows 锁 1 特有项待 Windows。实际 Windows 原生 CI 将用同隔离源码目录离线构建/检查、非 TTY 拒绝和真实 WebView2 合成宿主 q/X 路径，非 Windows 真实 Blender 验收；普通 P3 与固定 PE 未接入。
- P0 更新管理显示实际构建 Kit 与本次最多 30 条上游记录中找到的同主版本较高正式版，数值排序而非发行时间；初次失败/上次结果过时/同版本/无正式记录区分，不把选择组件库版本误报为安装。实际 Chromium 测试真实页面五次请求（首次503、乱序与预发行过滤、刷新503保留并标注旧结果、同版本恢复、只有预发行的空列表），版本始终不变、没有安装/切换按钮；未增加网络目标或改变签名资源门禁。
- P2 新 `builtin.blender.inspect.mesh-material@1.0.0` manifest SHA256 `894b609175e72b1e3be97c2dfe227cf73b5ca9c65e680a92fe448d7e646ab299`，索引根 `0b99847d7055c1d29a2d2b9356067ad4582ba875988978222f1c21ade076450b`。49 基础与4复合；旧52个manifest逐字节不变，旧48条索引顺序及值未变，新项追加。精确基础 Mesh polygon/对象有效材质槽，含不同对象共享Mesh DATA/OBJECT覆盖、有效/空/无槽/越界/未使用槽，合法无材质作为统计而非错误，明确不求值；有界面及槽数，独占JSON、回执和严格重算；未改变选择/帧/场景/源文件。真实 Blender4.3.2 当前及后台，授权HTTP/Chromium 10项摘要及历史回读、缺失/篡改/空/超量拒绝与原文件SHA不变；Qt真实gallery exact 分类/宿主筛选、双击加入节点通过。实际场景/修改器求值或材质渲染效果不在此报告范围。
- 普通 Web 固定 Kit1.19.1 官方七运行文件锁，实际构建 `index-DMQ5bgcB.js` SHA256 `770969d8e0a4326fb8b2adbbdf35c81112acf99f6d2d2919559f93dcb64108e3`、`index-YcJpkVa2.css` SHA256 `aa4f12c90d1fde00b7e6b9f8a1dc79a87fd2f42b7afed3fc7089aa2bdadaf360`，snapshot 精确重生成，普通ZIP131510B/6文件 SHA256 `6729a5760c91bec393c6b6f32277bde97bd37a48442f8e6b0dcba4f9bde75b04`。实际 Chromium158/Node 46项普通入口/四真实 Blender报告全部通过；Rust locked protocol15项通过、3显式ignored、feature check、三个真实 P2/P3/P4 子进程管道均通过。固定 EXE 0.1.51 SHA256 `dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366` 未变。无 Tag/Release/正式签名。
- 整合冻结后实际 Python3.12 全量 629 项运行、627 通过、2 Windows 专项跳过、0 失败（302.218s）。预整合616项曾因版本已升而 CHANGELOG 尚未同步出现唯一失败；补齐版本与报告文案、合并两个独立启动器后最终完整复测全绿，未降低任何断言。

## Unreleased · Blender 基础拓扑检查与独立开发入口（0.1.72-dev）

- P2 固定新增 builtin.blender.inspect.mesh-topology@1.0.0（manifest SHA220caa06234c787be7401cdd214f9a5b860e6147eac14b120103d732097ee6e3，index trust root 6e5ea8965dc4e17215165dcdd8ed2f74c7f293810e95b8d23202f14765db9ade），48基础+4组合；独立核对旧47基础及4组合全部逐字节相同，旧index原序原值，仅新增。真实 Blender Object Mode 当前view layer精确1–128网格对象、共享datablock去重；只读base网格边-面角引用0/1/2/≥3与孤立点（总顶点+2*边+loops≤1,000,000，256KiB有界，独占文件/既有可信输出根）而非完整manifold、求值后拓扑、导出质量或错误判据。显式无options/frames、不validate/求值/triangulate、不修改场景/时间/选择/原文件，strict schema/共享一致性/有限计数/总计重算/receipt，拒绝空/篡改/超量/已有输出。开发者3direct+2actualHTTP、真实Blender4.3.2：三个共边三角、未使用边、孤立点、共享Mesh两对象+独立闭合Cube，当前未保存新增顶点反映孤立2而已存1；真实大网格1000001顶点预检拒绝，源SHA不变。根实际 current/saved Blender smoke 同样pass；真实Chromium开发版两报告入口、Qt6.8.3 gallery (制作enabled11/disabled4、旧9输出、Maya过滤与Blender真实双击新增)与旧metadata/profile7项均过；根实际Qt gallery也pass，CI固定5 report steps各自cwd/Edge。真实Web为已有受限HTTP授权执行与readback，不冒称正式EXE/Maya现场。
- P0 新真实开发版独立 Windows source example DevOwner.exe / owner-window-dev feature，固定本机显式 marker + 私有 P4/no publisher + 独立 owner-dev-dist（ordinary App/资源、P3、协议核心与固定EXE不变）。真实用户当前页面/工作区 actual pending/drafts/busy/unknown 检查，草稿未存不关闭且保留实际输入；无未决再冻结/actor drain/readback→exact owner arm/prepare/status→第二当前文档随机确认与独立 sealed status→一次permit，窗口销毁/self child EOF 才可退出。错文档、超期、未知不得猜测/重放，准确 cancel/status released 后方解除冻结；无法确认保窗显示状态，不强杀。真实 Linux Chromium158 + actual Python P4开发2轮/root整合实际 UI 草稿拒绝/原文字保留/用户实际保存/单个注释和undo/真实封存、browser page close 正常EOF通过（非Windows窗口事件），独立锁定url状态parser3/3与新显式flag/marker负例；Windows新增真实用户草稿与native CloseRequested 阶段待CI。使用命令/独立checkout备份及局限见 NATIVE_CLOSE_CONTRACT.md。
- B2 新实际可用 source developer companion（Windows独立example build，Linux安装Playwright可见浏览器模式）；可信真实TTY menu仅固定连接/读取/报告/当前完整选择或精确对象资格/断开/退出，getpass无echo fallback、配对仅私有HostViewOwner、固定typed redacted projection，Web输出无用户输入/API/privatecode/receipt/原对象名/路径；当前窗口/sequence/scope、过期30s watcher清屏、每query先clear，错误/窗口retire取消所有权、正常q/EOF实际进程退出；无持续主动探测、无公开目的地/脚本/执行。开发者实际完整终端PTY输入真实Blender4.3.2任务 + Chromium158执行（隔离headless fixture）成功并证实配对码不在PTY transcript，复验真实controller/browser数据/报告/当前selection及精确name状态、真实场景变化清屏/重读/断开、无泄露/原指纹不变。整合root初次遗漏显式fixture headless环境未就绪，补测试必要环境、不改产品/时限后原真正Blender与Chromium入口通过。4新增合同含真实POSIX隐藏getpass+旧owner4、独立审查strict schema/TTL/retire；正常用户可见模式未实测用户机器，Windows source-built native companion真实WebView2+synthetic DCC CI待验证。固定EXE与普通P3保持。
- 整合最终冻结 Python3.12 实际全量611运行610pass1 Windows专项skip0失败（376.815s，真实 Blender4.3.2隔离合成场景），真实 Chromium158/Node 普通30+实际Blender transform/budget/topology UI三入口全部33/33（实际确认、受限执行、报告读回/历史、旧proof删除/篡改/空/过大拒绝）。root 独立真实 Blender 拓扑与Qt gallery、开发真实浏览器关窗前置/只读 companion额外入口均通过；Rust锁定协议15pass3显式隔离skip、feature check与三个实际P2/P3/P4 pipe各通过（1.42s/1.30s/1.06s），开发同源 Rust 状态3/3独立审核，真实 Tauri Windows待CI。合并Cargo保留4 example/6 feature，metadata locked验证，旧报告 steps cwd/Edge保持。
- 普通Kit1.19.1 官方release build-only七runtime、snapshot .72，JS index-CTSMaZ5K.js SHA256 897dc012261d7762e623530c524029a3a4ba6277e8b853bbed15ba19cf4723e0，CSS index-Zb-6JmlP.css SHA256 ef41c313b1cf695a6e9375b7232cd9073e390ac4ece039490c23bae2222a6e5b（新报告展示），普通ZIP131045B/6文件 SHA256 eb3ab6f456c7295b96b5360b851e9bae1f6028e8c38fa10d7879b25b269dc6a5；48+4目录有效；固定 .51 EXE SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366 不动；无Tag/Release或正式签名。

## Unreleased · Windows 三个验收缺口（0.1.71-dev）

- 后续真实 .71 CI（main 8337819）：[native 52824764392](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52824764392) 3/3、[独立 host-view 52824764493](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52824764493) 1/1、[contracts 52824764434](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52824764434) 8/8、[普通包 52824764452](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52824764452) success。真实 Windows x64 163519208694 日志证实 actual Destroyed、map absent、4 requests/1 permit/consumed/same_document/child_live/deadline全部true、notifications ListenerDisconnected，确实闭合原验收误判和真实一次性关闭；独立 163519207581 三角色 owner A/B/synthetic host 皆 exit=0, stdout EOF, reader joined，真实新host-view隔离通过；qt-modal 163519207785 真实全套通过。仍非正式关窗或固定EXE已改变。

- Qt CI真正失败原因明确：旧 category 制作 exact enabled 集合未包含新 Blender mesh-budget；仅更正测试数据而不放宽。新增制作10 enabled及4 disabled精确refs、Blender标题徽标、导出原9 enabled exact set，实际GraphWindow切Maya隐藏新卡/原Maya transform仍可选，切Blender显示新卡/原Blender transform，真实Qt双击添加后确切FBX+mesh节点。开发与独立复审 PySide6 6.8.3 offscreen 实际gallery均通过。独立实际 Linux PySide6-Essentials/Shiboken6 6.8.3、Python3.12.16 offscreen，按 Windows CI 同一顺序运行26入口，25项真实Qt PASS、Windows-only launcher按原有OS guard skip（493.77s，并发不是性能基准），另整合root gallery实际PASS。47内置+4 bundled、17 module standard校验保持原值，生产Qt/模块清单/实际导出不变。
- 原生真实 Windows .70 成功路径已通过 observed permitted=1 + actual Destroyed + manager window absent等待，随后旧组合证明失败（当时无分项诊断，独立不能断言确切哪个布尔）。锁定原始 Tauri2.13.1 与 tauri-runtime-wry2.14.0 crate checksums/source核实，Destroyed分派后WindowWrapper/listener表退役，唯一sender可正常断开；旧等待额外CloseRequested消息仅接受Timeout，误把合法无新消息的Disconnected当失败。仅在成功分支合取 timely evidence、exact四事件/一次permit/consumed、同document、actual Destroyed、map absent、self child alive、before deadline全真时允许无额外消息的 Timeout 或 Disconnected；任何真实额外消息仍拒绝，原保窗分支继续只接受Timeout。诊断只精确布尔/计数/分类及退出状态，不输出secret。开发与独立复审从同源Rust std channel提取确定性4/4通过，正常Windows实际第四关闭复验待CI，生产P3/默认关闭/固定EXE不改。
- 宿主视图 .70 Windows实际已编译/typed合同过，真实运行EOF退出失败；原generic日志不知道具体哪个child。独立旧fixture复现：单线程静态HTTP在本机隔离空闲/半请求保持连接时，私有stdin EOF后原8s窗口仍不退出，关闭该socket才exit0；这是已确定旧fixture自身缺陷、与Windows症状吻合，不能断言原Windows确切child。新仅隔离测试HTTP ThreadingHTTPServer、最多16并发连接、1s读超时、明确停止accept并主动关闭本次接受socket、non-daemon worker join，Rust固定8s要求各自child真实exit0、干净stdout EOF和reader join、拒绝额外frame；无kill成功，不换解释器、不扩展普通HTTP/P3。实际idle/half两子场景、完整GET仍200、保持socket跨host EOF，新真实正常退出。独立Rust typed+实际private peer及三进程overlap验证通过，role owner A/B/synthetic host分项诊断、CI明确日志三角色成功，Windows实机待新CI确认。普通Web/用户DCC不存在此fixture服务接口。
- 整合冻结后实际 Python3.12 601运行600pass、1 Windows专项skip、0失败(719.056s)，包括真实Blender合成场景、新静态idle/half EOF合同；真实 Chromium158/Node普通30+实际Blender旧transform/new mesh报告两项32入口全pass。整合root真实Chromium/P4三组正、负与successful-close browser证明均pass（不冒称真实Windows窗口）；Rust locked协议15pass/3显式隔离skip、feature check、隔离P2/P3/P4实际pipe3/3（1.68s/5.22s/1.81s）。另实际Rust窄transport2/2及真实私有Python peer1/1通过，独立严格核对源Cargo.lock registry全部版本/checksum一致，非Linux实际Tauri编译。
- 固定官方Kit1.19.1七runtime、snapshot .71，JS index-Dc-5TR-Q.js SHA256 063b36bcc007b552383ec304e3b64d5c6be15f262bb66fc84fca2358e63b2c75，CSS index-C-taxg7L.css SHA256 aac8edae79e21a132c584e09dc620dfed73d9bf604afc1fc5ed2ab827b33f548 与 .70 字节一致；普通ZIP130864B/6文件 SHA256 b72a6886d1ac3ca083928fad5b4ad75a557aba22e93c10651e50cfe157ed4093，47+4目录通过；固定 .51 PE SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366 不变。无Tag/Release/正式签名。

## Unreleased · 基础网格规模 / 原生隔离窗口取证（0.1.70-dev）

- 后续实际 Windows CI（main 2422fca）：[原生 52820356243](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52820356243) signed/许可2项通过，windows-x64 163504262024 前三窗、锁定Rust、P4、2项许可单测已通过，新增第四 actual close stage 真实失败（successful native close proof not exact）；[独立 host-view 52820356013](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52820356013) locked build与typed测试过，实际WebView2 private child failed to exit on EOF，失败；[contracts 52820356331](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52820356331) 7/8，qt-modal 163504261188 在 module_gallery_qt_smoke.py:53 制作分类精确集合未包含新mesh-budget断言失败，其他4跨平台Python/Edge/固定壳/Web preview均成功。[普通包 52820356053](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52820356053)成功。不是新真实Windows关窗/宿主连接全部通过，不将构建成功当运行验收。

- P2 固定新增 builtin.blender.inspect.mesh-budget@1.0.0（manifest d0cf9638845b70db637829df83cee657e39417b2927c0cc0a8ea0d7abca9e20e），index仅追加成为47，trust root beb2650906cec656d71e834781fe91260850e500cc0c25cf9c4d267b43da7a00；独立核验旧46基础/4复合清单逐字节同、旧index原序原值。Blender ObjectMode、当前 view layer 精确1–128 mesh对象、无options/frames；仅base datablock顶点/边/多边形/面角、每对象材质槽/修改器数量及共享datablock去重，不求值修改器/triangulation、不承诺实际导出大小。256KiB封顶与exclusive xb、既有可信stage/output root/receipt/不覆盖；严格schema/JS-safe数字/共享分组及总数重算、readback proof与过大/损坏拒绝。无效名称Unicode错误正常拒绝不拓展接受范围。开发与独立审查真实4+2专项、root原生 Blender4.3.2 smoke：三对象两共享Cube与Triangle，逐对象19 vertices/共享唯一11，修改器计数区分未保存但数据不求值，选择/active/time/原文件SHA不变。Web旧受限backend真实Blender运行、用户显式确认、实际receipt/JSON预览/历史读取、两共享16/8；开发真实 Chromium 专项，放弃不写、proof删除留白、篡改/空/过大拒绝、不重复执行。旧模块/导出功能保留；CI原transform与mesh-budget各自明确cwd/Edge。不是正式 Windows EXE 执行。
- B2 新feature-gated 独立native example/单独Tauri config、独立 Windows workflow（无global Tauri/main/invoke/普通入口），实际Rust parent 管理本机私有 synthetic DCC peer 和两个私有Python owner，强typed reply/schema仅允许固定view，最新单次reply identity/窗口/nonce/epoch/deadline，scene_changed立即清屏，刷新重新读取、旧owner/scope/reload/foreign退役拒绝。renderer仅加载本机固定静态HTML GET /、其余路径拒绝、CSP禁动态网络；native投影白名单完整中文DOM逐行精确，无raw pair/token/receipt/path/对象名或私有字段，测试不把私有needle传入脚本。正常启动和普通Web无入口；实际 Windows WebView2 + synthetic endpoint 待新增CI，不冒称实际Windows Blender。实际独立Linux 真实Rust→private synthetic DCC/Python owner单测+roundtrip，root从整合源的窄crate运行、17个registry版本/checksum逐项核对原Cargo锁；独立6组真实Chromium redacted DOM pass，旧.69真实Blender Linux→Chromium再次回归由开发者完成。Tauri API官方锁定源码核对和轻量shape-check非实际Linux Tauri构建。
- P0 第四独立实际Windows试验：既有.67/.68/.69 unknown/cancel/negative三阶段全部保留；真实actor排空冻结、精确私有P4 arm/prepare/status sealed，第三次真实close仍阻止，再用新challenge真实读取同文档/同revision/无pending/unknown的冻结状态，并独立再次exact sealed status。只有当前隔离自有window、document有效、deadline内、无wrong/expired、子进程alive才消费一次性permit，第四次原生CloseRequested允许，必须实际Destroyed/窗口已不在app、exactly4/1，子进程此刻仍活，再以原deadline request EOF并验证status.success（强杀不可计通过），单笔持久图/undo/receipt/no replay/layout不动。普通生产P3/默认退出（即使构建feature的正常入口）无变更。开发+独立审查+root真实Chromium三个正负及新successful-close浏览器模拟窗口层用例/真实P4私有侧车通过，新成功例仅浏览器实际 page.close+正常EOF，不冒称Windows窗口事件；另外同源Rust permit/parser实际2/2含过期、重放、错marker、reload、错revision、只消费一次。实际Windows新增真实CloseRequested/Destroyed stage待本次CI。
- 整合真实 Chromium158 / Node 30个常规/原生项目入口 + 两个实际 Blender Web report UI（旧transform、新mesh-budget）全部通过（32个入口）；另 root 新/旧3隔离真实Chromium/P4 fixture、真实Blender current/background smoke、窄Rust typed+实际private process2项亦通过。Rust协议 locked15pass/3显式隔离skip、feature check与实际P2/P3/P4 pipe3/3（1项各自通过）。CI独立终审修复旧 transform step cwd/env 缺失，保留旧与新报告入口。
- 首轮 Python全量600执行、598pass1skip1失败(586.349s)，为旧 metadata exact-set 测试仍期望4种Blender target format、没有新 mesh-budget-report；更新测试同时核对仅 Blender 有该format、Maya明确没有，原7项metadata suite全部通过。未修改或放宽业务校验。冻结所有资源与最终源码后，root 独占完整第二轮：600项运行、599pass、1 Windows专项skip、0失败（316.022s），含真实 Blender4.3.2合成场景及新节点真正HTTP后台报告链路。
- 固定官方Kit1.19.1七运行文件release build-only；snapshot .70，新节点/UI报告摘要改变实际JS index-C0lnEogj.js SHA256 d64f94593fe9199e5c5aa1a091168034d1d852b4a676c0583e3d6376dfcd56c9、CSS index-C-taxg7L.css SHA256 aac8edae79e21a132c584e09dc620dfed73d9bf604afc1fc5ed2ab827b33f548；普通ZIP130863B/6文件 SHA256 6884201b4b7bdc1c761c9b2793781bfa0a1e7fd25f0a2372f0be34e477b07157，47+4目录验证通过；固定 .51 PE SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366 不变。无Tag/Release/正式签名。

## Unreleased · 平移订阅候选独占对照（基于 0.1.68-dev）

- 上轮真实结构证据的同一候选 f32b518、同 .68 core b2fa072 / 官方 Kit1.19.1 / 固定 Chromium158 / default B；100节点150边 O1/N1/N2/O2/O3/N3 六组独占串行 18:34:17–18:37:38，实际普通dist身份（非probe）、每轮15图写、4 undo/redo、最大端点误差3.412e-5px全通过；原结构求值12→0真实，非性能数字。
- 独占 P95 中位ms SVG基线→隔离订阅候选：drag50→33.4、pan50.1→50.1、zoom33.3→33.4、wire16.8→16.8、group33.4→33.4、note16.8→16.8；pan renderer1031.36→1083.99ms（+5.1%），drag CPU1275.08→1575.66ms，整体renderer 5076.94→5306.66（+4.5%）、backlog1536.2→1594.75（+3.8%），单笔commit/receipt/load296.14→519.85（+75.5%），N3 pan P95 100.1ms波动，全≤16.7两组0/3。**拒绝合并**，真实结构改善不能替代实际手感；参数/场景/材质原样。不声称这些单次波动是已确证根因，完整[原始数据与计时身份检查](benchmarks/large-canvas-0.1.68-pan-slot-rejected.json.gz) （14836B，SHA256 01306a817744dfbee68e5b83f5197bab8ac584560f5ca79100334e27865c602e；原证据只移除两私有库ID，数值不变）。后续优先主线程与提交链路分段定位，不重复已拒绝方案。

## Unreleased · 私有宿主视图 / 错误与过期 checkpoint（0.1.69-dev）

- 后续实际 CI（main 6663f4a）：[Native Windows 52814063268](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52814063268) 3/3，Windows x64 163482886051 实际 locked Rust15/3skip、P4真实pipe、原重复close保窗、正checkpoint取消及新增真实 wrong/expired checkpoint拒绝并保窗步骤全部成功。两组实际日志标明单笔手势/undo/receipt、不重播。[contracts 52814063275](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52814063275) 8/8、[Web 52814063413](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52814063413) 普通包成功。尚非正式关窗。

- B2 可信桌面 owner 最小独立切片：私有 stdin/stdout 只有固定 pair/read/report/check/disconnect，显式同机配对由私有 owner 保存并立即连接、固定 nonce/window/request ID 防重播、精确 endpoint/scene/摘要、30s 私有 receipt，每次重新核对当前场景、失效/断开拒绝；只投影枚举/计数/数值/ordinal，不含配对码/token/凭据/文件路径/对象名/nonce/window/endpoint/receipt，异常只固定码，不给浏览器授权或维护桥接连接。普通Web/Tauri/公共HTTP未接入此模块，独立fixture HTML只接受严格固定view/无网络/只 textContent。开发两轮和独立审查冻结 archive 实际 Blender4.3.2合成 background main-thread→两独立 -I -S -B 私有 Python owner→真实Chromium158只读投影：snapshot 101–105、当前102.5、report 4 mesh/1 camera/0骨架、OBJ网格/相机与FBX隐藏资格、错窗口拒绝、同endpoint二次显式配对旧会话失效、真实场景切换拒绝/重读、断开清退、无浏览器网络请求或私有字段，场景指纹不动；4项独立合同含边界、30s精确过期、旧能力Maya snapshot-only进入CI。 整合 root 首轮并发启动 Blender 在原 50s ready 期限内未就绪（本次stderr未保留，未知确因），待其它测试完成后同一现有入口、无改参数立即复验通过，独占保持原fixture不动；不将首次启动称为通过。此为真实独立owner与Web渲染证明，而非正式独立EXE/WebView2已支持宿主连接。
- P0 保留 .67 unknown 三次close、.68 正向独立容器实际窗口seal/cancel；新增独立 fresh archive negative 窗口试验：实际 App 固定一笔 actor drain后先送错误challenge真实checkpoint，同一正确checkpoint保留至10s期限后再送（严格current document、不允许reload后称原页）。两个真实导航均被精确拒绝；不arm/prepare/cancel，不授权退出，独立只读P4 Status blocked证明确实unarmed；后续四次真实CloseRequested要求原文档与自有child保留；单笔图、undo、receipt及布局精确验证。开发/独立审查/整合root真实 Chromium158 + 实际P4 Python正/负均pass，普通dist无marker，实际Windows WebView2新阶段待CI；正式P3、原生EXE和普通Web行为没改。
- P1 独立结构定位（候选未合并，非帧耗时）：App 根模板的实际 Provider slot 订阅 pan.x/y，100/150真实 Chromium158 三主题分别12次独立 rAF 中键平移，基线 shell slot求值12/12/12、隔离相机订阅候选0/0/0；两边均 workspace style12、节点style/SVG d变化0、真实端点同36×24、草稿原字节无写。普通非探针候选5条负坐标连线三主题两相机216命中点坐标/命中一致，笔画对比度中位一致，单点最大差2；6实际功能入口与64相机输入合同通过。先前 App onUpdated 探针错误已改为真实slot求值，未在并发环境宣称帧耗时。候选 f32b518 后续独占六轮已拒绝合并（见下）。可审阅[结构与视觉原数据](benchmarks/large-canvas-0.1.68-pan-slot-diagnostic.json.gz)（SHA256 dece3b2c3f08b6659410b42f33a50018166ef66b4f118f3c6ece02ae048d7526，原数据仅移除私有存储ID/本地路径元数据）。
- 冻结普通资源后的实际 Python3.12 整合回归 594项运行、593pass、1 Windows专项skip、0失败（687.474s）。实际 Chromium158 / Node 所有30个普通/原生入口分别通过：第一轮 gesture-toolbar-authoring 出现 browser/context 已关闭（未完成断言），原日志保留，随后该入口及余下15项逐一复验通过，未改产品/放宽门槛，不称第一次完整浏览器单跑全绿；另隔离 page checkpoint 正/负实际入口各通过。Rust locked 15pass/3显式隔离skip、feature check、三个独立实际P2/P3/P4 pipe 3/3（1.43s/6.10s/2.42s），0失败。
- 固定 Kit1.19.1 官方release build-only 七文件，snapshot .69，JS index-CSRjhfAz.js SHA256 ed68b7ed768c55c668fdcdad4c188883f56bbcea5436d6498364b1ba74749cef，CSS index-OE9Wtf_i.css 与 .68字节一致，普通ZIP130625B/6文件 SHA256 1f075e8680bd1f451c34c420906e7849504188be6e013ad17e10525691543232，46模块/4 bundled composites通过；固定 .51 PE SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366不变。无Tag/Release/正式签名。

## Unreleased · Blender 对象资格 / 隔离页面 checkpoint（0.1.68-dev）

- 后续真实 CI（main b2fa072）：[Native Windows 52809018655](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52809018655) 3/3，Windows x64 163465650390 实际原始日志 locked Rust 15/3skip、P4私有pipe、既有三次CloseRequested保持同一窗口、新真实 WebView2 actor drain/封存/取消与保窗成功，唯一手势及 undo/receipt，无重复，ordinary dist 无 marker。[contracts 52809018725](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52809018725) 8/8（含真实Edge及Qt synthetic），[Web 52809018818](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52809018818) 普通包成功，manual unsigned正常跳过。仍未启用正式关窗。

- B2 固定 scene.target-check：明确配对的 Blender 独立 Qt 画布中，按真实 FBX/OBJ 节点与场景/对象连线解析精确名称或未截断选择，当前 active view layer 检查存在、可见、可选、OBJ mesh 限制；128 个不同格式/名称组合、32KiB、无模糊匹配、无路径/脚本/通用 RPC、严格连接/scene/摘要和有序有限回执、主线程前后快照核对。隐藏状态可能改变而同快照摘要不变，显式检查每次真实重新查询；图或场景在途变化拒绝。不冒称完整场景版本、导出预检或执行许可。新版客户端可连接旧Blender/Maya（目标按钮按能力禁用），旧客户端可能拒新能力，两端同时更新。开发/独立审查/root 三组分别真实 Qt6.8.3→Blender4.3.2 背景合成主线程场景：精确名/网格/相机/隐藏/锁选/不在视图层/重新显式检查/图或scene变更失效，原指纹不动；root旧帧预览/数量报告/双host smoke通过，6 新authoring测试进入CI。
- P0 隔离测试特有第二阶段，保留 .67 Windows unknown 三次close fixture。真实浏览器 App 的已有 actor 队列固定一笔 translate（+17,+9）立即冻结、drain/receipt/load取得新revision（非模拟HTTP、非用户操作）；当前窗一次随机challenge同源精确导航、reload/期限/上下文失效，native owner arm→prepare→独立status，重复prepare/退休拒绝，封住仍防关窗，取消精确released才允许真实页面解冻、继续保窗。隔离真实 Chromium158 + 实际 P4 Python开发两轮、独立审查及root各一轮通过，实际图有且仅一笔、唯一undo/receipt、原布局不变。专用test bundle/marker只在手动临时archive和CI，不进普通Web、生产P3不改。锁定实际Tauri API审查，新的Windows WebView2 阶段仍待本次推送后CI；不是正常关闭功能。
- 首轮原Rust P4实际broker测试出现旧入场短竞态（首次13pass1fail3skip，serial整套14pass，独立三轮两过一报明确 busy）：reader 交付帧后释放短排序锁之前下一命令可被拒、已知未入队，旧测试把拒绝误当已发。最小修复只在 test / 显式 owner-window-fixture feature 对**已知未入队**两类 busy 用同一总deadline有界重试；5秒单命令预算不延长，已入队/unknown/错误/超时不重放，生产 close_control/验证/协议保持原样。确定性锁持有时无帧、释放后唯一 Owner、结果丢失不重放、短deadline未发；独立全套15pass/3skip、feature locked check、旧实际故障用例6/6、实际P4 pipe通过；整合后同样15pass/3skip、feature check、旧用例3/3及三个实际隔离P2/P3/P4 pipe 3/3。未以放宽超时或重跑遮盖。真实Windows新fixture仍待实际CI。
- 冻结资源后实际整合 Python3.12 全量590项、589pass、1 Windows专项skip、0失败（363.381s，真实Blender4.3.2隔离合成场景）。Chromium158/Node 30个普通/原生项目真实入口全部通过；另实际隔离页面P4新入口单独验证通过，不计入普通30。原native试验feature only。
- 普通 Web release build-only 固定官方 Kit1.19.1七运行文件、snapshot .68，JS index-DTl1owVu.js SHA256 640fa5b215f3008d5caf9f880ea74dfc12060e867785a897e50c69c00a190ef0，CSS index-OE9Wtf_i.css 与 .67逐字节不变；普通完整 ZIP 130624B/6文件 SHA256 9e43f272e096682a6cd3166b9d390e64dff465bf19d603815e984ce1fb32b808；46 模块+4 bundled composites通过；固定 .51 EXE SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366 不变。无 Tag/Release/生产签名。

## Unreleased · 独占画布连线渲染对照（基于 0.1.67-dev）

- 重新构建研究候选 10a51333（先前云端重置，非原 4ab1783 逐字节复原），同 .67 main 2c52950、同官方 Kit1.19.1 固定七运行文件、Chromium158.0.8127.0、相同真实 sidecar/default B、相同100节点150边基准，独占串行 O1/N1/N2/O2/O3/N3 17:48:08–17:50:37，非追踪。候选 viewport Canvas2D 实际12个计时边界 renderer proof、原 SVG 命中及逻辑边，不是回退。两套基线/候选三个主题、两个视角、DPR1/2 432取样配对通过。六轮15原子图写、4 undo/redo、最大端点误差3.412e-5px。
- P95 毫秒（3轮中位 冻结SVG→候选）：单节点16.8→49.94、平移33.4→50、缩放16.8→33.3、连线16.8→33.3、组移动16.8→49.9、注释16.8→16.8；总renderer任务3376.22→5254.27ms（+55.6%），释放后backlog998.31→1197.89ms（+20.0%），全6项≤16.7ms两组均0/3。**拒绝合并**，保持真实原SVG与材质，无视觉降级；双重栅格/命中负担仅待验证推测，不当作根因。完整独立原始[JSON gzip 证据](benchmarks/large-canvas-0.1.67-viewport-raster-rejected.json.gz)（13,799B，SHA256 53b5191a1d203e322ab128609fbfb01b82fb8d4dfab28e913c32e44e4ee15960）含六轮原始计时、截图采样、资源摘要、诊断、运行顺序与空stderr。未声称逐像素一致、真GPU或Windows性能。后续先定位主线程瓶颈，不再盲换渲染技术。

## Unreleased · FBX 帧范围预览 / 隔离窗口保留（0.1.67-dev）

- 后续实际 CI（main 2c52950）：[Native Windows 52804637684](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52804637684) 3/3 全绿，普通 Windows x64 163450641793 原生构建、实际 embedded/project WebView2，新增 isolated repeated CloseRequested step 确认三次 close 请求保留同一真实项目窗且仅一次 private P4 arm；signed/许可证据也通过。[contracts 52804637607](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52804637607) 8/8、[普通包 52804637561](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52804637561) 成功。这仍是隔离保留试验，未启用正常关窗。

- B2：当前独立 Qt 编排画布通过已配对 Blender 的实际快照对 FBX 节点真实连线求值，仅预览帧数和按 FPS 播放时间。支持场景范围、自定义、嵌套图及多个 FBX 各自时间；无有效唯一 Blender 场景、错接、非整数、反序、负起始帧（真实 Blender 4.3.2 的 Scene.frame_start 最低0）、旧 host 快照/在途图变化均拒绝，不自动裁剪，不执行导出。独立开发和复审各自实测，整合源码 Qt6.8.3 工作台菜单→真实 Blender 4.3.2 背景合成场景主线程（101–105 共5帧、100–102共3帧及越界），旧场景与在途换图拒绝并显式重读，画布和场景 fingerprint 不变；Qt 两个本机 host synthetic smoke 通过，Maya 预览禁用；.66 实际只读 count 回归也通过。6 个独立逻辑测试及 Qt synthetic 已进入 CI。实际 Qt/Blender 入口，不冒称 Tauri Web/Maya 在线执行。
- 全量 Python3.12 首轮 584 项、581 通过、1 Windows skip、2 fixture 启动失败（1054.030s）。两失败均是旧 CommitMarkerHTTPTests 的子进程未就绪（stdout EOF，未进入断言），本轮误与 Vite 重构 dist 并行；实际空 dist 时 server_for 明确 FileNotFoundError，原 stderr 被原测试丢弃，故不能声称已确定原错误根因。冻结资源后同一三项完整 suite 两次独立复验 3/3（23.101s / 7.016s），无改代码或降低门禁，全部非skip项目已有独立通过证据；不把首次全量称为零失败。远端 .67 全量合同仍待 CI。
- 冻结真实 Chromium158 / Node 30 个入口全通过，包含 Kit/preview、close admission/controller、实际 B/C 与丢ACK、连线像素/命中、相机/节点/注释/组、工具栏及历史/模块/恢复/原生项目/signed/两版 manager。未修改 Web 行为；隔离 close fixture 不等于真实生产关窗。
- P0：新增 feature-gated Cargo example 隔离真实 Windows 生命周期验收，CI 临时源码归档、独立 venv、临时复制测试程序，非正常 Launcher；真实项目 WebView2 就绪后，后台线程三次调用 close()，UI CloseRequested 同步 prevent_close 并只投递一次私有 P4 arm，保留相同窗口/子进程；无 trusted page checkpoint 不会退出，测试成功要求明确 marker、回收自有子进程及退出码0。独立核对锁定官方 Tauri 2.13.1/Wry 2.14.0 close() 事件 API 原始源码及 feature/CI 边界；实际 Windows 待本次推送后运行。生产仍 P3，不支持正常安全关窗，未替换 EXE、不放宽公开接口。
- 整合源码 Rust locked 14 pass、3 显式隔离入口默认 skip；随后真实 P4 owner/P2 pipe/P3 signed manager 三个新归档 fixture 3/3通过（4.18s/3.58s/14.37s）。Cargo metadata 确认 example 需要独立 feature，正常 native binary 版本 .67。构建固定官方 Kit1.19.1 source，snapshot 产品版本 .67；JS index-Ch5HPUGS.js，CSS index-OE9Wtf_i.css 与 .66 字节一致。普通完整 ZIP 130625B/6文件 SHA256 0efc661960d7abfbfb32093c6d47b9b58f94327414e2e8ba2d516cdcb665a8b9；46 内置模块、4 bundled composite 校验通过；固定 0.1.51 PE SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366 不变。无 Tag/Release 或正式签名。

- P1 独立研究候选（未并入）：viewport 有界 Canvas2D 普通线、原始 SVG 命中与失败回退，真实 Chromium158 DPR1/2 三主题/两相机432配对样本，笔画对比度中位差≤1、单点最大损失4、两端离屏仍显示跨视口线、实际插线/选组/注释/Undo及无Canvas回退。独立研究未做独占性能对照，未断言更快或默认启用。本版 CSS 无变化，待同核心/同Kit六轮独占测量后决定是否引入。

## Unreleased · Blender 只读场景检查 / 私有 P4 协商（0.1.66-dev）

- 后续真实 CI（main 90d740d）：[原生 Windows 52799692080](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52799692080) 3/3 成功，实际 Windows x64 job 163433704225 的 P4 私有 Python 试验、常规 EXE 源码构建、embedded/project WebView2 smoke 均通过；signed fixture 与 license-evidence 成功。 [contracts 52799692067](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52799692067) 8/8 成功，含实际 Edge admission 163433703198、旧固定壳和 Qt modal；[普通包 52799692021](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52799692021) 成功，unsigned manual 正常跳过。这仍不代表实际 Windows 安全关窗或正式发行。

- 实际 .65 [contracts 52793638603](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52793638603) 8项跨平台 job 全绿；Windows web-close-admission 163413025685 实际使用固定官方 build-only Kit 七文件，严格锁通过后运行真实 Edge close B/C 和普通丢ACK fixture，production marker 检查通过。普通资源包52793638689成功；不是跳过上轮失败门禁。固定旧壳真实 project smoke 通过，.65没有新Rust编译。
- B2 首个真实用户入口：Blender 仅显式配对的有限只读场景检查。实际 Blender4.3.2 原生隔离未保存合成场景、现有 owner main-thread pump，真实 Qt6.8.3 过渡独立工作台通过配对读取 BridgeBody、点击检查2个网格/0相机/0骨架/0文件外部库；切换实际合成场景后旧快照请求明确拒绝、清空旧结果、用户显式重新读取 BridgeNext 后检查成功（111–115 范围），断开后不可检查，宿主 fixture fingerprint 保持无修改。实际 Qt 双 loopback 组件 smoke（旧Maya snapshot-only/newBlender report）通过，切换/无能力/旧结果清理/密码清空/断开。CLI --report 只显式请求已公布能力，默认仍快照；静态 contract 确保不打印配对材料。仍非原生 Web工作台已接 DCC，不执行导出或写入、Maya 检查暂不可用；Blender 背景主线程手动 pump 是真实 native bpy 查询，不冒称交互定时器或真实用户场景。
- P4 Python 显式协商实际5项测试，通过 private stdin/stdout/HTTP gate/旧P3不公布能力，以及真实签名 manager 验证与 private arm/prepare/cancel 交错，待 native owner 独立核对实际 Rust 状态/截止时间之后才设计真实关窗。原生 launcher 仍 P3；固定 EXE 不变，无公开 HTTP close route 或通用 RPC。

- 冻结 .66 实际 Python3.12 全量 578 项运行、577 通过、1 Windows 专项 skip、0 失败/错误（802.456s，实际 Blender4.3.2 隔离合成场景；同时回归浏览器，非独占性能基准）。
- 冻结实际 Chromium158 / Node 30 个入口全通过：Kit identity、preview、close admission/controller、真实 B/C 和丢ACK、画布连线截图/相机/群组/注释/键盘/工具栏、队列 FIFO 和 durable、模块展开/插入、普通 authoring/history、native project DOM fallback、resource protocol、signed resource、两种 resource manager 及 native sidecar。纯控制器合同不冒称真实关窗，生产 dist 无 test marker。
- 实际冻结 Rust 协议 crate（Cargo locked）14 项通过、3 项显式隔离入口默认跳过；随后以实际冻结源码新建三个独立 fixture，逐一运行 P4 owner、P2 原生 Python pipe、P3 签名活动 manager pipe，3/3 全部通过（2.61s/1.98s/5.57s）。P4 源码协议仍仅在隔离 owner fixture 启用，不连接实际 Windows CloseRequested，也不改变旧壳启动协议；真实 Windows 新源码 native CI 待 push 后验证。
- 实际固定 Kit1.19.1 source 构建及 snapshot 0.1.66-dev，JS index-BeV6X4T-.js，CSS index-OE9Wtf_i.css 与 .65 逐字节相同。普通完整 ZIP 130624B/6文件 SHA256 416b641a1a2a705e209ac87cd9bc4707e838b1cfcea215aa555db3edd0517324；46 内置模块、4 bundled composite 校验通过。固定 0.1.51 PE SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366 未变化；仅新原生源码修订号 .66，不创建 Tag/Release、不签发生产资源。

## Unreleased · 跨平台 Kit 构建门禁 / 私有关闭入场（0.1.65-dev）

- 冻结最终集成 .65：真实 Python3.12.16 + Blender4.3.2 合成场景共565项、564通过、1 Windows专项跳过、0失败/错误（363.346s）；30个真实 Chromium158/Node入口全部通过（新增负坐标连线真实截图、三主题及命中、完整 B/C 真实手势/恢复、私有 close fixture、普通编辑/历史/模块、原生项目/签名资源与资源管理、各确定性合同）；生产 dist 无测试 marker；内置46+4清单核验。普通 ZIP 130624B/6文件 SHA256 `45fca7320bb279c43c76e5a4010188a1ca418bec0b95e07ba842460eafdcd980`，CSS与.64逐字节一致；固定0.1.51 EXE摘要不变，Rust未修改/重编。
- 实际 .64 [contracts 52783828226](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52783828226) 七 job 全绿；新增 Windows Edge close-admission job 163379319080 失败于 build gate，真实正确 Kit 1.19.1 源码在 Windows Node24.24/pnpm11.7/Vite6.4.6 生成不同动态 chunk `ZCommandSearch-D4Jyov8P.js`，固定锁期待 `ZCommandSearch-DU7dUI0s.js`，原严格校验正确拒绝，尚未到测试 fixture。普通 Web 包52783828246成功，不是业务图写或固定 EXE 故障。
- 固定官方 Kit 1.19.1 构建用 manifest 472B SHA256 `62f175a487d16dbc55b5f89d3e159176ac231452dc20a7daee531fc9ce5c53a4`、tokens tgz 13010B `627c6fd9b9c79919a632c24bf153d159b3825d65c454eb1ca752350d27241bb7`、Vue tgz111870B `6d4d25e5404acc9552ebcdbcdac681dee500269b44e8e34ab8733e7613295615`。实际在线/离线原资产及所有7 runtime（含动态chunk）规范化摘要与原锁完全匹配，另独立比对当前 Linux 源构建的7原始运行文件与官方tar内逐字节完全一致，不放宽 Vite gate。Windows 新 close-admission CI 显式选择 `--kit-runtime release`，仅温和开发构建输入，不是产品在线安装；Linux正式审核手动 workflow 仍显式 `--kit-runtime source`，新增 Git LF checkout/raw blob校对。已有不匹配缓存停止，不重置；固定Kit不变。
- **真实完整 .64 独立资源和对应源码复验**：在 exact remote worktree `bd6918220d3b490e30d1a0c5853d76373da2bbd0` (tree `b29e357ff2e2a14d2036e9f459485be4899826e1`) 重新生成 snapshot（原 blob 不变），用本轮真实 pinned Kit 源构建输出编译完整临时审核 ID `web-900000005`，130400B/6文件，manifest SHA `a31838a45cc98a8cb70d8ffd27691f3c699b942a88822635e5b2f7e1b2d229fa`，ZIP `7cbb3d8f17a46a8d48ee4ea563556005c72ad9f4978585854272e93124d21f14`。对应源码 13,649,616B SHA `c62ce5d91be147e20d627e1fe951ca55a032483c87207f88bd204574de707e5d`，JSON `36acc3940a0ce94a10944fd799a8e4e45467acf72211b8d4f93b5c44de09ff65`。生成+独立 --verify+1617文件各 SHA/长度/无EXE 复核，Studio619/14明确排除，Kit272/4，Vue701全保留；7 Kit runtime、5 Vue原始npm SRI与真实dist逐项对应；review-only、releaseApproved=false，未构建正式资源/签名。集成当前 .65 的本机 source 与 release 两条构建路径均实际成功，完整 dist 文件集逐字节完全一致，CSS仍与.64相同 SHA。另新建干净 .64 worktree，仅接当前 build helper+固定资产锁，从无 Kit 缓存真实 release-mode 完整构建成功；其 JS 与当前 .65 除核心版本文本归一后逐字节一致，说明全新暂存输入链路完整。对比原 .64 JS 体积增加来自新增固定 buildRelease 公共元数据，不改变组件或实际运行更新权限。
- 画布真实独占 100/150、同 core .64、Chromium158、B-default，唯一候选普通SVG `will-change:transform`。真实 LayerTree 诊断独立于计时：普通 wire-svg 独立层3490×2440（area不是显存），root document 单拖60→0、平移64→0、缩放32→0、组拖60→1；但普通 wire层单拖60/组拖59、平移0，未收到 layerPainted，不能由根层重绘降低推断加速。三主题负坐标4节点5边实测前后每阶段40样本36命中、5边均有可见对比、负坐标9/9、端点<2px，真右击/双击插线选择和Esc、pan/zoom不写草稿；光栅采样中位contrast下降约8–10%（无消失）。无诊断六轮 O1/N1/N2/O2/O3/N3，15原子图替换/4逐笔撤销重做、最大端点误差3.412e-5，全手势P95<=16.7两组0/3。单拖 P95 33.5→83.4ms、组拖33.4→116.7ms、平移66.7→66.6ms、六类主线程任务中位5052.63→6345.99ms (+25.6%)；积压清空1319.87→1639.42ms，**拒绝、恢复原 CSS，未牺牲视觉或声称加速**。[实际数据](benchmarks/large-canvas-0.1.65-wire-layer-rejected.json)。后续研究巨大层的实际可见域/分块绘制而非全局合成，保留命中和负坐标。
- 真实私有 HTTP gate 与 owner control：在途请求/正文/响应计算与异步资源共同计数，新请求 sealed 后被拒绝；固定 arm/prepare/status/cancel、attempt nonce、单次prepare、有界过期无自动解封、精确取消/迟到/丢 ACK 只读核对，无新公共路由或旧原生协议修改。独立复审发现真实陈旧版本 RevisionConflict 未捕导致独立管道退出，显式修成 blocked，真实 CAS后旧版本/取消/继续load 验证保留窗口和原草稿。生产仍不调用该适配器、无原生 close/kill，见关闭合同。
- 00:05 上游独立 UI Kit 1.19.2 实际 Windows PySide6 CI 与 Linux 同一 MaterialBackdrop 生命周期异常，已报告 [Kit #2](https://github.com/zgy-team/Zgy_UI_Kit/issues/2)。Web 实质组件源无变化，Studio 保持已验收官方 1.19.1。

## Unreleased · 对应源码审核 / 关闭入场 / 三主题图层诊断（0.1.64-dev）

- 实际 Chromium 158，固定 0.1.63 资源和 Kit 1.19.1、100 节点/150 连线、1600×1000，新增独立 LayerTree/CDP 诊断，液态/黛青扁平/国风扁平顺序各一轮。三轮均保持 15 次原子图替换、四笔独立撤销重做、端点误差 <0.00004 px（详[三主题测量](benchmarks/large-canvas-0.1.64-layer-diagnostic.json)）。三种主题的 document 根 layer paintCount 单拖+60、平移+64、缩放+32、组拖+60、注释0；100张节点卡片在平移时液态0/黛青0/国风+1，图层身份稳定；普通 SVG 连线未观察到独立明确 owner，临时拖线出现独立 SVG 层。没有收到 layerPainted 事件，不把缺失数据解释为没有重绘；clip面积不等于 GPU成本。诊断带额外开销，不能比较性能或推断文档重绘均由连线造成。下一轮单独尝试普通 SVG 局部合成提示，必须保留视觉、完整连线与交互并真实 3+3 测量，变慢撤回；未达到严格 16.7ms，不声称已加速。最终 .64 生产 CSS 与 .63 均为 224305B，除 Vue SFC scope 哈希按同一占位归一后逐字节一致，未调整光学材料/视觉样式。
- 独立 Web 审核候选实际从 .63 exact main、官方 Kit 1.19.1 和 Vue 3.5.30 构建临时资源 `web-900000004`（仅隔离测试 ID，不发行）。完整资源 128740B/6 文件，manifest SHA256 `7dd123d9ce0d4a8301da05c5c8e29cea5d5c632409e2b9eab1127f69d0a12675`、ZIP `00104dd849eebd4a90853cb1bbb17d2430e729a3d955ef02dd5729b46a09207e`。对应源码 companion 13,611,290B/1608 项，SHA256 `d29799b768a3ed56df5d4d712b1a759838c123d074ea5649991dbac839d423bb`，JSON `b5f4aa1da1172ef2afdaf332c5c55a3cf1af27583ca063df3c01a979d4fcd6da`；最终集成工具实际复验 Studio 610 原文件/14 明确排除两份历史 EXE 和生成资源、Kit 272/4 排除预览视频、Vue 701 文件、7 Kit runtime、5 原始 npm SRI 归档，实际 snapshot 与 Git 原 blob 一致、dist 文件集与资源 ZIP 逐字节一致。生成及独立重新计算验证和 1608 个归档文件逐项 SHA/长度/无 EXE 核对通过。CRLF 以原 Git blob 标记而非 checkout/archive 转换字节，实际构建工具版本另记录。仅 reviewOnly，不宣称正式法律通过、签名或发布。
- 可信 Web 关闭前置分类：普通请求入场和既有 B/C actor drain 分离；普通写入丢 ACK 保守 unknown，保留原注释及参数草稿，无关重读不消除；资源交错响应保守计数。临时独立 Vite 真实 Chromium B/C 测试 freeze 后拖动/键盘/注释/重读不产生新请求，已接纳 actor drain，C pending0 尚有 journal-close ACK 时仍等待；普通真实 CAS 后丢 ACK 保留 unknown/草稿，正常 beforeunload 提示范围不变。未接 Native 窗口、真实执行态或用户恢复入口。
- 私有后台资源 activity factory：真实签名合成 fixture 与真实 checkpoint gate，检查/下载/选择读回未完成时拒绝 seal，释放后准确 checkpoint；sealed 拒绝新任务，线程启动/worker 失败释放；本地检查失败不残留 checking，意外退出待选标 unverified。4 项私有合同和既有管理入口复验，仍未注册生产关闭通道。

- 冻结最终集成 .64：Python3.12.16 554 项运行、553 通过、1 Windows 专项跳过、0 error/failed（790.110s，真实 Blender4.3.2 合成场景；与浏览器非性能测试并行）。29 个真实 Chromium158 / Node 合同入口通过（含三主题 toolbar、实际 B/C FIFO/恢复、隔离 close App、普通编辑/历史/模块/收藏、native project 签名资源及管理、关闭诊断合成合同）；生产 dist 无测试 marker。46+4 内置/组合清单核验。普通资源 ZIP 130383B/6 文件 SHA256 `1fcbaf0ab4985effb66328e8216d97e08b1c188dff84eb8499dd2639259f11d4`，固定旧 EXE SHA 不变。原生 Rust/固定 EXE 未重编，新增实际 Windows Edge 隔离 close fixture CI 待复验。

- 实际 0.1.63 Windows [原生构建与签名 fixture、许可补充三 job](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52776476986) 全绿；[跨平台合同七 job](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52776477040) 全绿，包括 Windows 2022 Python 3.8、Edge Web、固定原生项目及 Qt；[普通资源包](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52776476877) 成功，手动未签独立资源仍跳过。未批准正式发行。

## Unreleased · 旧 Windows 请求边界 / 画布合帧 / 发行证据（0.1.62-dev）

- 0.1.61 [实际 Windows native 52766409972](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52766409972) 普通、独立 signed fixture 两 job 全绿，上轮新增的**真实签名但 DOM 不挂载 → 回收旧候选、新项目真实 WebView2**门禁通过，草稿/pending SHA保持，P3 live实际验证通过；Web package52766409832成功。contracts52766409766 六组通过，Windows2022 Python3.8 job163319811809 在257项中1 error/9 skip：历史授权测试空session token期望403，实际 http.client.getresponse 读取状态行前 WinError10053，不掩盖或判为成功。此轮 Rust 源未改、源壳仍0.1.61-dev；固定0.1.51 EXE未替换。
- P0 旧 Windows HTTP请求边界：旧源码针对提前拒绝 POST 直接send_error而留下 ordinary Content-Length body未读；Windows 连接关闭可产生abort，该具体旧源码分段真实raw socket对照测试失败（提前返回403 bytes，关闭导致服务端ConnectionResetError）。候选先判原鉴权和状态，仅唯一严格数字长度≤1MiB、无TE/Expect的普通拒绝请求有界1s内分块丢弃原bytes，随后发送原错误状态，不解析/dispatch，不改原权限/错误码；歧义/过限/慢流仍有界拒绝关闭。真实raw fragmented body、重复capability、错路404/类型415、慢流/歧义无dispatch/写草稿四项通过（旧失败、候选三轮通过），实际目标history测试在Linux通过；Windows10053根因仍待实际.62原CI合同复验，不宣称已在Windows修复，不捕获客户端异常假装403或重试写。
- P1 camera：仅实际平移绘制按 rAF 保留最新绝对点、结束/清理/失捕获同步flush（保持最后真实move、不用失捕获事件坐标），generation拒旧帧，滚轮前flush且pan中按最后真实指针重新锚定，fit/进入退出子图/页面还原清旧手势，主动释放对应捕获；真实位置改变立即取消瞬态连线/选择器、无额外通知、不写图。确定性64 move→1 publish且取消旧回调不污染；真实Chromium中键末点/端口同变换/滚轮锚点及重定位/失捕获/fit无回跳/无图写，实际connection picker首平移取消及group/keyboard/annotation/toolbar/B回归通过。实际100节点150线同core0.1.61、Kit1.19.1旧dist与camera候选+HTTP修复前置dist，先3+3再额外3+3复测初次zoom偏差；12轮独占序列 O1/N1/N2/O2/O3/N3/N4/O4/O5/N5/N6/O6 全功能、每轮15图替换/四独立undo/redo准确及端口误差<0.00004px，[全部原始数据](benchmarks/large-canvas-0.1.62-camera.json)。六类renderer tasks中位3920.85→3478.65ms -11.3%（非CPU占比/单帧），pan独立任务705.07→774.94ms +9.9%，平移P95中位33.4→33.4未改善；拖33.3→33.3、缩放16.8→16.8、接线16.8→16.8、组拖33.3→16.8、注释16.8→16.8。默认B四笔清空1102.99→926.09ms（-16.0%，不同样本存在波动），单手势217.79→212.99ms。整体测量有收益、确定性合帧和实际交互边界修复，不能声称 pan 单独提升或达到16.7，全≤16.7两组均0/6，继续frame profile优化。
- 实验 C 新action `journal-commit-with-marker`：在原独立日志锁内，只在原attempted原子持久且图提交后返回现有原收据+完整same journal snapshot/token；成功严格匹配后免一read，传输丢ACK仍真实journal-load/原receipt只读查验，不重复提交；缺/坏marker成功ACK直接停，不降级/伪造，不放宽cap、旧journal-commit精确shape不变、默认B不变。保持每手势图CAS、完整权威proof、独立confirm/undo，外部推进historical冻尾。真实HTTP3项（旧shape、B404、真实丢ACK重启只读、持journal锁后graph推进）、Node坏marker、Chromium健康四笔无额外journal-load、多个旧丢ACK/实际崩溃、多笔日志、跨会话均过。真实同core0.1.61/同Kit1.19.1/同camera候选，6轮独占 O1/C1/C2/O2/O3/C3，功能全过，每组14日志、15图替换、逐笔4undo/redo精确，[原始数据](benchmarks/large-canvas-0.1.62-commit-marker.json)。四笔请求23→19，解锁到清空1981.69→1001.60ms（-49.5%，旧1982中位、新1002中位，波动不代表所有场景），pipeline renderer task1094.98→807.70ms（-26.2%）；单手势确认300.65→525.04ms反而慢（+74.6%），六类renderer tasks3883.34→3924.29ms（+1.1%）。P95单拖16.8→33.4/pan66.7→50/zoom33.3→16.8/接线16.7→16.8/组16.8→33.3/注释16.8→16.8，严格均0/3。保留实验旗标、不宣称单次普遍更快或默认启用、原生关闭未接持久屏障。
- P0 发行审核证据（**不是发行许可结论**）：实际 Linux Cargo 1.101.0 Windows目标filter + locked official缓存metadata/tree，原 `.crate` checksum及解包manifest/original license bytes核对，真实generate+verify 247个包含本地package、436原始文件，5缺 archive 自带文本（alloc-stdlib0.3.0、selectors0.41.0、webview2-com0.39.1 / macros0.8.1 / sys0.39.1），明示manual review、生成 `reviewOnly=true,releaseApproved=false`。另实际原crate webview2-com-sys0.39.1锁SHA b3a07132775117d6065853d9d1178157b8c90e228de47129d6bce2c7edebedfb、官方 Microsoft.Web.WebView2 1.0.3800.47 nupkg SHA56c9f26bdd07916a2d1949fb58a5c7e434dfa1173577dca879206050c4e718db、x64 static loader 10500472B逐字节一致 SHA89c6b872783b8f6c3cedbff618adb42082d455c615453ae10cfc753f1e8f25d8；已取得准确上游Rust LICENSE、Microsoft SDK LICENSE/NOTICE/nuspec原文及摘要；许可证不同来源，不凭 binding MIT代替SDK。新独立Windows CI `windows-native-license-evidence` 使用真实locked target build events/实际native link search/PE SHA并核对上述SDK，原文本和JSON仅上传review artifact、不上传EXE/不正式发布；Windows真实链接证据尚待本轮。脚本2+3合成归档/源/角色/篡改回归通过，Python3.11+独立CI3.12，旧Python只跳此审核专用测试，不影响产品。详见[NATIVE_DISTRIBUTION_GATE](NATIVE_DISTRIBUTION_GATE.md)，仍须完成缺原文补充、所有条款与对应源码义务人工核对，不生成生产key或正式Tag/Release。
- 冻结0.1.62-dev **536项 Python3.12运行，535 PASS / 1 Windows verbatim专项skip / 0失败（277.398s真实Blender4.3.2隔离合成）**；19真实Chromium/Node合同入口（camera-motion、camera实际、canvas-frame、group、keyboard、annotation、connection、三主题toolbar、C actor+C real、B real、Kit identity、preview、native-project-dom-fallback、P2、signed-resource、普通及P3 manager、native-project实际进程重启）全部通过；Rust1.101.0 locked12/12+2明确实跨进程P3/P2过；Astra独立终审无新增stop-ship。Kit1.19.1不变，真实完整dist index--0x5ekVb.js / index-DYfprLJG.css，普通ZIP128719B/6文件；46+4目录验证、CI YAML三原生job解析、git diff --check。Rust源壳0.1.61不为普通Python/Web迭代改版本或提交新EXE。固定已交付SHA dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366 不变。实际Windows3.8合同、review evidence、真实生产发行仍待验，不创建Tag/Release。

## Unreleased · 原生 DOM 失败安全回退 / 官方 Kit 1.19.1 / 同快照收据（0.1.61-dev）

- 0.1.60 main [原生 Windows CI 52761113734](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52761113734) 普通/独立签名两 job 全绿：实际新 EXE 编译、embedded/project WebView2 首启重启、真实 Windows Rust/Python P3 live resource manager、签名/坏签项目 WebView2。同期 [contracts 52761113714](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52761113714) 7/7，普通 Web package 52761113746 job成功；unsigned-independent-resource 手动专用 job 本次跳过，非发行。固定已交付0.1.51保持不变。
- P0 新真实 DOM 失败回退源码：签名候选只有 HTTP ready 且未完成真实 DOM，使用独立 pending/ready/retired 原子状态、不同窗口身份，隐藏直至 DOM 确认；先确证旧窗口销毁并回收自有进程，再以新 nonce/不同端口启动明确 project-only P3，publisherKey:null、固定项目资源、`project_requested`、无资源 manager、不触碰 pending。已实际 DOM ready 后服务中断保留现有 WebView 和异常提示、不自动重启；销毁/reap不能确认不重试；其他失败/第二次失败才走离线保底。真实 Python 5项（含6类非法hello无端口、真实两child与旧端口关闭/旧token拒绝/无manager/草稿待选原字节/再次普通签名仍可加载）、旧P1 3/3、P2 4+Windows专项跳过。新增实际 Chromium158 + 真实 -I -S -B 两child `native-project-dom-fallback-authoring.mjs`：完整有效签名 web-2 HTTP就绪、惰性空DOM，关旧Context和child才启动project-only真实普通DOM，准确状态/无manager，旧端口不可连接、pending与draft原字节无写。这是可移植跨进程/浏览器验证，不是原生 Windows 生命周期已通过。Windows CI新增独立signed fixture真实 WebView2 必须首次实际stage8而第二次普通项目DOM成功、pending/draft SHA不变；隐藏WebView的计时器、销毁回调、真实原生进程回收仍待此门禁。固定旧EXE和生产issuer均不变。
- P1 官方 Kit 1.19.1 `6842edc36b20071049313bbc8f8fc9622f075cde`：前轮独立官方五资产、114 Web单测/#1样式矩阵已过；本轮消费者先修正 Kit 的 lostcapture drag-end（只有pointerup才commit；非正常结束取消RAF、还原位置/选区/相邻线），确定性无后续move/up零写测试与真实Chromium捕获失去、鼠标仍按下先断言选择/位置及实际draft文件不变，两版均过。实际官方tag frozen install/build，7个运行时JS/CSS归一化 SHA 全匹配官方发布包，新 ZCommandSearch chunk 替换 geometry chunk；保留 consumer translate3d 与 will-change、图节点无背景模糊。真实同core 0.1.60 + 同compat patch/同B graph server，官方1.18.2/1.19.1 完整两套Vite dist，3+3独占CPU（A1/N1/N2/A2/A3/N3），100节点150线全部功能/逐笔 undo/redo/真实端口<0.00004px准确，[原始六轮数据](benchmarks/large-canvas-0.1.61-kit-comparison.json)。1.18.2→1.19.1 主动六类 renderer task 中位5261.65→5051.20ms（-4.0%，不是CPU占比/单帧）；平移P95中位83.3→50ms，拖33.4→33.3、缩放33.4→33.3、接线16.8→16.7、组拖33.3→33.3、注释16.8→16.8。四笔队列清空中位993.29→1064.32ms（+7.2%，第三轮新版本1525.54ms）；单手势确认338.76→355.66ms（+5.0%）；第三轮新版本注释33.3ms等波动，不宣称全面提速；严格全≤16.7两组0/3。候选真实 group/keyboard/annotation/connection/preview/toolbar三主题与B FIFO、组件身份9入口通过，画布运动中位无明显回归且平移优势，接入1.19.1。正式 Web 独立资源更新未发布；新Kit随完整源码/构建使用。
- P0 实验 C 同快照只读 `journal-proof-state`：精确原请求收据及完整原有 _state 从同一 graph locked snapshot 读取，仅 current才包含状态、历史/未知 null；HTTP 2MiB 响应上限不放宽，413/丢失proof拒绝继续，不重播；逐笔journal attempted/图CAS/confirm/undo 保持，确认阶段重新核验外部推进，不合并图写。B原接口不变。真实HTTP3项（独立进程锁内构建state令竞争CAS拒绝、same state与load等价、历史/未知/异workspace/异payload/默认B404、2MiB cap无写），Node合同、真实Chromium完整C故障（含丢/坏proof、另一服务在proof后推进图造成historical halt并保留尾项、旧batch/crash）全部过。真实旧/新 C 同Kit1.18.2、同core 0.1.60（新版候选在最终bump前），100/150六轮 O1/C1/C2/O2/O3/C3 每轮功能、逐笔4undo/redo及15图替换、14日志替换不变；[原始数据](benchmarks/large-canvas-0.1.61-joined-proof.json)。每批4手势读请求27→23，单手势完整确认中位644.37→498.65ms（-22.6%），但首ACK解锁清空1738.03→1884.37ms（+8.4%）、pipeline renderer task931.91→1245.90ms（+33.7%），整体六类renderer task5966.08→5929.64（-0.6%）。三轮有快有慢，保留一致性修复和实验旗标，不能声称总体加速或默认启用；旧C→新C P95单拖50→49.9，平移83.3→83.3，缩放33.4→33.3，接线16.8→16.8，组33.3→33.4，注释16.8→16.8ms；严格均0/3。仍需更多画布profile和可靠关闭路径。
- [原生发行门禁](NATIVE_DISTRIBUTION_GATE.md)：基于当前Cargo.lock/上游公开声明与微软官方SDK说明记录尚待实际 Windows target依赖原始许可清单、WebView2静态loader许可/再分发、嵌入及独立Web对应源码和notice、独立受控签名者，**未完成实际完整许可审查**、不生成/发布生产key、未授权正式tag/release。普通开发 CI artifact仅构建证据，不作为正式分发，固定旧壳需按其对应源码独立核对。
- 冻结最终0.1.61-dev Python3.12 **524项运行、523 PASS、1 Windows verbatim专项skip、0失败（342.142s、实际 Blender4.3.2隔离合成）**；17 Chromium/Node合同入口通过（canvas-frame、group、keyboard、annotation、connection、gesture-toolbar三主题、C actor、真实C、B、Kit identity、preview、P3 project-only DOM、P2、签名资源、普通及P3真实资源管理、native-project实际进程重启）。实际官方Rust1.101.0 locked12/12+2明确真实私有pipe P3/P2，两组通过；独立Astra审查无新增阻塞。官方固定Kit1.19.1完整build index-CwT9sMh4.js / index-DUMwpNX7.css；普通ZIP128321B/6文件、46+4目录验证、YAML/git diff --check。固定EXE SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366 不变；新源壳0.1.61的完整Windows GUI/故障回退仍待真实CI，Linux云不冒称Maya主窗或真实生产资源在线。无Tag/Release。

## Unreleased · 可信原生资源管理 / 手势批量客户端（0.1.60-dev）

- 0.1.59 main [原生 CI 52754828254](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52754828254) 两组实际 Windows 均成功：普通 EXE/内嵌及项目 WebView2 首启/重启，隔离签名真实私有 pipe 与实际 WebView2 正签/坏签回退；[contracts 52754828195](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52754828195) 全七项及 Web package 52754828217 成功。确认上轮 local drive alias 修复，不把临时 fixture 当生产。
- P3 原生私有持续验签源码：保持固定 issuer、-I -S -B、单一有界读写所有者、原manifest/nonce/唯一请求ID/SHA/严格bool、启动8/会话4096限额及拒签不终止/传输错误终止；idle receiver显式停止唤醒，无100ms轮询。实际官方 Rust1.101.0 locked 11/11，另两项显式真实 Rust→Python 子进程 P3 live manager 与旧P2正签均通过（真实固定官方网络transport fixture替代外网）；拒签之后继续检查/准备/选取/重启，待选和草稿独立。运转期间服务异常保留已显示 WebView，停止自有子进程，不自动销毁未确认投影；实际 Windows 窗口中断仍待实机验证。新源壳0.1.60、正式公钥None、固定EXE不替换。
- 新 protocol3 受信 authoring-only 双标记才开放在线 manager，逐层显式 NativeManifestVerifier，保持旧协议与无key/普通/执行禁用。实际 Chromium158 `STUDIO_RESOURCE_NATIVE=1` 本机私有 -I -S -B 真实子进程/外部Node Ed25519，实际线上清单校验/拒不兼容与坏签、下载失败保留、准备不启用、明确下次启动、两次进程重启加载真实当前资源、TTL过期无闲时联网、本机已准备列表和离线选择、草稿原字节零重播；固定官方网络读取替换为临时transport，因此不宣称生产网络或实际Windows EXE安装通过。离线目录≤128扫描/≤8返回，固定 cache 原始签名、完整ZIP/HTML/准备树 reverify，真实测试同ID异SHA冲突持续/128身份上限/坏pending保留/不可操作；真实 HTTP 5项、局部目录3项、P3真实子进程3项全部。新增Windows CI独立P3真实Rust/Python live预验及实际浏览器P3路径，普通可下载CI artifact无issuer，隔离签名fixture不上传。实际 DOM启动失败的主动安全项目重试、生产发行者、正式资源及真正热更新待后续。
- C opt-in 客户端已用 journal-append-batch：首笔立即、当token可用冻结等待1–16笔、原精确JSON全快照校验才标记durable，丢ACK只读整批验证，逐笔图CAS/原receipt/权威load/confirm/Undo保持。Node actor [1,16,5]、完整/未写/部分ACK边界，真实Chromium [1,2,1]、首笔held后[1,3]、multi-row原子rename前后实际退出与重启、五类旧丢包、两独立服务竞争、活跃指针、逐笔撤销均过。默认B仍不变，未durable的内存手势不能承诺断电全恢复。
- 实际Chromium158 100节点150边 9轮顺序独占CPU，旧C=0.1.59单append（原核心/原dist），新B和C=0.1.60（同新核心/同新dist），均Kit1.18.2，B1/O1/C1/C2/B2/O2/O3/C3/B3九轮功能/精确逐笔4 undo/redo、15次总图替换、端口误差<0.00004px 全过；[原始九轮数据](benchmarks/large-canvas-0.1.60-batch.json)。四笔旧C→新C：原子日志16→14（每笔图CAS独立），首ACK解锁至清空中位2318.33→1908.49ms（-17.7%，新C三轮1808/1908/3007ms，第三轮比旧C慢，不能声称每次提升），单手势完整确认707.95→598.26ms（-15.5%）；主动六类renderer task中位6231→5906ms（-5.2%，非CPU占比/单帧）。同新版B清空1425.88ms、单手势393.22ms，C仍慢约33.8%/52%，保留实验。旧C→新C P95单拖33.4→33.4、平移66.7→66.7、缩放33.4→33.4、接线16.8→16.8、组拖33.3→33.3、注释16.7→16.8ms；三模式严格全≤16.7均0/3，未达到帧目标，仍需独立画布优化。
- 最终冻结 Python3.12 **519项运行，518 PASS、1 Windows专项skip、0失败（334.134s，实际 Blender4.3.2 隔离合成）**。9真实浏览器/合同入口（普通及新P3真实私有子进程manager、P2签名/坏签、签名快照、C/B、Kit identity、preview、固定项目原生模式真实进程重启）通过；Rust锁定11/11+明确两项实际私有pipe均通过；独立终审无阻塞。固定Kit1.18.2 实际构建 index-vZxpJ8dU.js / index-DTprkKT2.css；普通ZIP126976B/6文件、46+4目录一致；固定EXE SHA dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366 原样。上游1.19.1官方资产独立验证通过，但源码发现lostpointercapture可能被消费者当正常拖动结束，尚无真实消费者回归，暂不升级锁。Linux云无Windows新壳GUI/Maya主窗/正式生产签名，等待实际Windows CI；没有Tag/Release。

## Unreleased · Windows 签名启动回归 / 有界批量日志（0.1.59-dev）

- 0.1.58 main [原生 CI 52751567529](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52751567529)：windows-x64 实际编译、内嵌 WebView2、真实项目首启/重启及 artifact 成功；隔离 windows-signed-fixture 实际编译成功但 signed smoke 退出4，未通过。同期 [contracts 52751567563](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52751567563) 七项全绿、Web package 52751567505 成功。
- 独立源码交叉审查确认 Windows Rust canonicalize 会返回 extended-length 本地驱动器路径，Python ntpath 在输入已带前缀时保留该前缀，而原 Web cache 故意拒绝 UNC/device namespace。0.1.59 候选仅对可信 native checkout 的本地盘符别名核对 samefile 再规范化缓存根，仍走原完整祖先 reparse/link/普通目录检查；同一性失败保留拒绝输入，绝不放宽其他路径。在 Linux 结构核对通过，真实 Windows 新增 regression 等 CI 证明。将 smoke 退出阶段细分4/5/6/7/8（握手、所期资源、窗口、子进程退出、DOM 超时）；新增隔离 fixture 的 Rust 编译 issuer、canonical entry/Python 实际私有 pipe 正签/坏签门禁，再独立真实 WebView2。未把推定根因当作已验证 Windows 修复。
- 重新实际下载官方 Rust1.101.0 三组件逐 SHA256 校验，真实 locked Rust protocol 单测6/6；新隔离带空格路径的 archive fixture、实际临时编译 issuer、无 pip venv、canonical Python 与 entry 的 -I -S -B 双端：有效签名/实际翻转签名的项目保护回退2/2。源码正式公钥仍 None，隔离私钥仅 RAM，无签名 fixture artifact，不替换已交付 EXE。Linux 新壳 GUI未编译，Windows实际新门禁待CI。
- C 试验后端新增1–16笔原子 journal-append-batch（总128笔/256KiB unchanged），精确CAS/严格序号/身份/字段/逐对象前后位置连续性。真实 HTTP 新6项，独立审查最终相同源码6项及另行历史冻结、损坏文件和极限序号验证全过。丢ACK仅读真实 snapshot；实际 OSError/os._exit 前后重启证明整批原子、竞争同会话只有一个 winner；不同会话后续 graph CAS 保护赢家；每笔仍独立 receipt/undo/redo、无图/历史合并，旧单笔兼容、默认B拒绝新API。当前实验前端仍逐笔 append，尚无批量客户端吞吐提速数据，不改变默认行为或崩溃保障。
- 实际完整固定官方 Kit1.18.2 构建 `index-Cw2bLt7K.js` / `index-D41wQCPI.css`；Chromium158 八个真实/合同入口（native protocol2 正签坏签、可信资源管理、signed snapshot、实验C、默认B、Kit身份、preview、native project 编辑重启）通过，非Windows WebView2；固定EXE SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366原样。官方资源生产签名、native在线manager、真正资源热载仍未开启。

- 冻结最终集成 Python3.12 全量 **511 项运行，510 PASS、1 Windows verbatim 专项跳过、0 失败**（277.710s，实际 Blender4.3.2 隔离合成场景）。真实目录46模块+4复合验证；普通完整 Web ZIP126237B/6文件；YAML 和 git diff --check 正常。未在 Linux 将新 Windows 路径专项、实际 Maya 或新 WebView2 冒称通过，待 Windows CI；没有创建或删除 Tag/Release。

## Unreleased · 原生私有验签源码 / 持久手势浏览器试验（0.1.58-dev）

- 0.1.57 main 远端 52746376612 全部七组（Windows Edge、固定原生WebView2、Qt、四平台Python）及 Web package 52746376658 成功。
- 原生安全启动源码：真实官方 Rust 工具链 1.101.0 在隔离云目录安装并逐组件校验摘要，Cargo 实际生成锁（既有共享依赖版本与 checksum 不变）。新增同一壳实际引用的 zgy-native-protocol（固定 ed25519-dalek 2.2.0）；严格私有 protocol2、有界128KiB原manifest/180KiB管道/1KiB ready、最多8个唯一请求ID、nonce与SHA、canonical Base64和raw64签名，父端真实 verify_strict 后记录digest→独立schema2资源/core/Kit/API声明，ready必须准确相等。Rust locked单测6/6，真实 Rust crate 驱动 Python -I -S -B 侧进程3场景（无key、真实临时签名、坏签名项目回退）通过；Python保持旧协议1、不需子进程cryptography的明确内部验签适配器，失败不降级或信任摘要。独立真实父进程验签、错nonce/id/digest/拒签/非bool/额外字段、HTTP就绪回退通过。
- 原生源码0.1.58-dev 新 protocol2 startup 验证精确 core/API/resource/Kit/manifest 和实际 DOM探针（同源随机nonce/工作区与Kit信息），默认固定生产发行公钥为空。已选签名资源 HTTP 就绪失败回原项目，无签/坏签保留数据；真实 DOM 未就绪仍走旧明确离线保底（尚未安全重启原项目），ready后没有持续验签、native下载管理或热载。CI 增加正常候选 locked Rust测试及独立Windows签名fixture job（源码归档到专用临时目录、随机私钥仅RAM、临时公钥仅fixture源码、独立target且无fixture artifact上传，真实WebView2要求selected/坏签回项目精确状态）。云已运行fixture准备脚本和源码审查，完整GTK/WebKit不在Linux云，真实Windows两原生job待CI。
- 实际独立真实 Vite 编译 0.1.58-dev/Kit1.18.2/web-900000002，CLI schema2 ZIP126257 B/6文件，临时外部父进程真实Ed25519签名，实际-I -S -B子进程与Chromium 4场景：有效签名实际4节点DOM、资源/core/Kit及manifest/API metadata与全部HTTP资产/许可证SHA准确；坏签、错digest/null issuer均真实项目回退、待选指针和草稿字节保留、无原生可安装假按钮/页面错误。另真实Node Ed25519父验证与坏签重开保留1次实际编辑不重播。未冒称Windows WebView2或生产key。
- C实验模式：python launch_web_studio.py --authoring --durable-gestures，显式普通本机同源作者开放journal-*，拒绝原生/执行/签名资源/无authoring/错误组合，旧默认B不变。释放即局部投影、精确before/after、唯一会话/序号；持久append→绑定→attempted+图CAS→原收据与权威load→确认，丢ACK只读精确原journal-load/receipt核对不再写；未知/外部变化停止保留投影和原日志，后来释放仍可能在前token待确认时仅在内存，不承诺强制退出零丢失。恢复面板仅一次初始/切workspace或用户点击读取，查看/导出pending/invalid/empty，不自动重放、确认或删除他会话；坏文件保留。真实HTTP和Chromium验证连续4笔、首ACK到达下次活动指针、逐笔独立undo、五类真实已写ACK丢失无重发、四阶段实际kill/restart、CAS前os._exit、两独立服务/浏览器会话竞争不覆盖赢家，恢复导出精确且原稿不变；默认B回归与Node actor合同通过。

- 真实 100 节点/150 边 B vs C 同一0.1.58冻结dist、Chromium158、独占 CPU 中 B1/C1/C2/B2/B3/C3 六轮功能全部通过。B→C 主动六类运动累计 renderer tasks 中位5862→6074ms（+3.6%，非单帧或CPU占比）；单手势释放到最终ACK494→660ms（+33.8%）；受控首ACK解锁后四笔 backlog 清空1688→2244ms（+33.0%），pipeline renderer tasks1314→1516ms（+15.4%）。C四笔释放至durable append ACK中位125/1316/1004/496ms（后续受token等待），到confirm 2582/2033/2327/2469ms。主动P95中位单拖50→33.4、平移66.6→66.6、缩放33.4→33.4、接线16.8→16.7、组拖33.4→33.3、注释16.8→16.8ms，两模式严格全≤16.7均未达，不能声称普遍提速。四笔C实际16次journal原子替换/4次graph CAS，B/C每轮15次总graph替换及逐笔4 undo/redo准确，端点误差<0.00004px；因真实持久成本明确 **保持实验模式**，避免默认UX退化。完整[六轮原始数据](benchmarks/large-canvas-0.1.58-durable.json)和参数化 desktop/web/tests/large-canvas-durable-benchmark.mjs，C尚未优化批量安全append/确认往返。

- 最终冻结 0.1.58-dev Python3.12 **504/504**（365.370秒，真实 Blender4.3.2合成场景，无跳过；前一轮完整 504/504），26个真实 Chromium/Node测试入口（含默认B、试验C、资源管理、native protocol2真实外部验签/坏签回退、真实报告、固定项目sidecar重启）全通过；独立 Rust1.101.0 对冻结源码实际 cargo test --locked --offline -p zgy-native-protocol 6/6，另显式跨端pipe fixture测试先前3/3，不混入普通 ignored 项。独立真实Vite四场景和持久模式两轮独立Chromium通过；6轮性能对照功能全过，仍保持C试用。46内置+4复合清单、隔离CI签名fixture脚本及无生产key常量精确核对通过。普通完整Web包126236B/6文件，固定交付 EXE SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366不变，原生新源码0.1.58编译/真实Windows签名测试两独立CI待核验。正式部署还须完整核对发行者信任、独立资源发布、Windows 实机及新增Rust依赖许可随包，不将测试/unsigned产物直接替换正式固定EXE。没有创建Tag或Release。

## Unreleased · 可信资源管理 / 持久手势日志后端（0.1.57-dev）

- 0.1.56 main 远端 contracts 52741537125 与 Web package 52741537417 全部成功。
- 受信独立浏览器启动时，且可信固定部署公钥可用、非原生/执行模式，开放严格同源会话资源管理 API。固定 GitHub 20 条发现提示、最多6个独立 web-N 版本的真实 manifest/signature 验签，区分核心/API 不兼容、未验证；60秒有效，显式刷新、失败旧列表失效、不自动取 ZIP；下载独立重验原清单摘要、精确核心/API/Kit及全包、原子准备。显式选择已准备资源后只记 pending，下次可信浏览器启动才用，新页面不自动切换，坏/不兼容旧待选状态明确，不强制覆盖损坏。单后台操作，重复同请求去重、不同请求拒绝。正常无信任部署、固定 EXE、普通项目浏览器无此可安装入口。独立官方索引6项连续3轮、原下载6项、HTTP管理3项、独立复审均通过；未配置生产发行密钥；云电脑尝试固定官方 index 实网读取时 DNS gaierror，故真实互联网传输未验收，不能将隔离 transport 成功当成生产网络成功。
- 最终 0.1.57 Chromium 实际浏览器资源管理 UI：完整项目实际编译资源、测试临时 Ed25519 与固定官方网络 transport fixture；真实服务中的清单验签、坏签名/签名正确但错核心、错 token/跨源、未配置、错摘要拒绝；用户点击检查→下载准备→选择下一启动，prepare 不写 pending，未选前项目身份不变。真实 8 秒测试 TTL：到期禁用下载、提示重新检查且空闲 API/transport 记录零新增；已准备的其他兼容资源仍能本地重验后选择。实际下一次浏览器进程载入 web-1；web-2下载网络故障保留当前与待选记录，再次明确准备选择后真实下一次 web-2；两次载入真实资源标记/版本、草稿原字节保留且无重播。来自同一 Kit1.18.2 实际候选 dist，测试注入不同资源 ID，不冒充新官方 Kit，也不冒充正式网上下载；0.1.56 两个官方 Kit 的实际独立构建对照另见前版记录。
- 新独立恢复日志后端：严格已知 workspace、32hex session/id、sequence 与 before/after、每工作区128会话/每会话128笔256KiB、canonical SHA256 envelope 意外破坏检测；真实文件锁、CAS、文件fsync和原子替换（POSIX目录sync）；仅队首允许固定 base，`attempted` 持久标记先于 graph CAS，已尝试不重发。精确 current/historical receipt 才可确认清理，historical 冻结 tail，current 连续基准防止悄悄重基；未知、坏文件、容量、旧 token、错误坐标保留；空日志可见，仅精确 CAS 显式 close。后端7项、实际跨进程 HTTP6项连续3轮（11.141/18.228/15.524秒）通过：真实子进程在原子替换前后退出、重新启动、双独立进程同工作区 session 隔离、实际文件完整性和容量，历史收据和外部变动不覆盖赢家。正常 frontend 仍旧 B 内存 FIFO，未接入此后端，不能承诺原生关闭或崩溃全恢复。
- [独立发行契约](WEB_RESOURCE_PUBLISHING.md)新增手动 unsigned CI schema2 资源构建输入，严格 web-N/core，固定锁重构建、无私钥/标签/正式发布，普通 push 仍产传统完整包；[原生生命周期设计](NATIVE_UPDATE_LIFECYCLE.md)明确下一次壳实质升级推荐的 Rust 固定公钥私有验签代理、保留 Python -I -S -B、受控 DOM nonce 与精确资源/core/Kit 身份、只读试载→确认写入权限、失败保留旧窗口与数据、真正 CloseRequested 与 durable 日志屏障，尚未实现或重建。

- 独立构建实证：在 0.1.57 候选 660858d 源码的隔离副本实际运行 `STUDIO_WEB_RESOURCE_VERSION=web-900000001` Vite 构建及真实 CLI 独立打包，schema2/core 0.1.57-dev/Kit1.18.2/commit e168957…/native API1、6文件、122262 B、ZIP SHA256 `7f29fea8579b85c215173880474b17b1a3a0af0842af22f6f8f843853cee84e0`，最终脚本入口门禁核验通过。另临时签名该真实 Vite 完整包（清单 SHA d1636a898b3c4354892056d5bd6d2a27d09947a73b90bbfa7f416f1b80c14d88），通过实际可信 -I launcher 启动 Chromium、完成初始工作区图和更新面板的真实资源/核心/Kit身份，HTTP资产逐一长度/SHA匹配、无页面异常。此为真实构建本地渲染；没有正式线上资产/公钥、未触发发布或原生热载。schema2 另增加至少一个实际本地可执行 JS script 入口结构门禁，拒绝无脚本/预载/惰性内容/错误类型；legacy 不强制，结构核验不是 DOM 成功证明。

- 完整集成先在 Python3.12 493/493（含真实 Blender4.3.2）通过；追加独立脚本入口结构门禁后重新冻结、隔离完整 **495/495**（276.024秒，无跳过，真实 Blender4.3.2 合成场景）。最终普通/既有 Chromium 22入口（实际报告、native-project本机进程与浏览器重启、FIFO等）通过，另最终真实受信资源管理浏览器含TTL整链及上述实际Vite包DOM验证通过；独立审查追加差异无阻塞。46内置+4复合清单通过，传统完整项目包122244B/6文件，固定EXE SHA256 `dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366`不变。当前不宣称新的真实Windows/Qt/Maya/网络正式发行测试，0.1.56远端七组（四平台Python、Qt、Edge、固定WebView2）成功，0.1.57待远端CI复核。未创建Tag或Release。

## Unreleased · 连续手势 FIFO / 独立签名资源版本与明确部署入口（0.1.56-dev）

- 0.1.55 main 远端 GitHub Actions 52735877625（全部合同）及 52735877672（完整 Web 包）均成功。
- A 阶段保留现有 schema 4 原子服务器收据；本轮 B 阶段前端加入单在途 FIFO、原地位置投影与局部边更新，正常手势释放后立即继续，不等待 ACK 和不提示。每笔成功提交原请求只读收据再 load，严格核验身份、基准、结果代次、修订及完整图/布局等于预测；网络丢 ACK 原样查证，畸形回执/unknown/409/外部变化暂停，保留原始意图，不重复写或盲目重放。真实 CAS 每手势一笔历史。在用户主动触发结构/预检/历史/工作区切换时等待并核对目标；拖线/搜索/插线等过期指针不排队，主动操作被阻时才短暂说明。初始化普通加载时仍允许原页面切换。Web beforeunload 只在待确认/故障时提醒，故障可导出精确意图 JSON；原生关闭、自动持久恢复和强制退出零丢失均未实现。
- 独立真实 Chromium 158（本机 loopback/真实 Python 服务，非模拟服务器收据）验证四次连续 node/group/note、前一 ACK 抵达下一活动指针时保持位置/DOM、每笔独立 undo、真实丢 ACK 后只读核对、真实 409 / 未落盘网络中断后留意图并不重复提交、预检/切工作区/运行面板等待屏障。三主题工具栏 10 按钮在正常拖动/等待期间无非预期计算材质、disabled 或几何改变；主动预检一次在 commit→receipt→load 后才发送，错误时仅查证，原文件未被覆盖，实际下载恢复 JSON 精确原始请求；node/note 连续性截图固定区域 SHA 不变，真实注释/文本编辑冲突各保留正确数据。完整新协议兼容 group/annotation/keyboard/frame 和大图测试（3次真实替换，端口误差 <0.001px，Esc不写）。独立 reviewer 另测错摘要/代次/跨工作区迟回执均停队。最终冻结 JS 构建 `index-pwmxB9OQ.js` 重新运行包括真实 native-project 浏览器重启、预览、编辑、连接/搜索、插边、历史、报告真实 Blender、库、恢复及全部新手势测试，总计 22 个测试入口通过；这不是 Windows WebView2 实机。
- 独立资源 manifest schema 2 的 web-N ID 与 core/Kit 实际身份分离；同核心多个资源可并存，旧 schema 1 仍严格产品版本兼容，固定公钥及所有摘要重验。真实 Vite `STUDIO_WEB_RESOURCE_VERSION` 和 CLI 打包均从实际编译元数据核验，禁止旧 dist 换标签。独立可信本机启动、HTTP 就绪检查、坏配置/资源回项目、显式 --project 保留待选和草稿；不放宽原固定 EXE 隔离，不自动启用生产签名。
- [双版本实测记录](benchmarks/web-resource-0.1.56.json)：同核心候选 c482779 分别真实编译固定官方 Kit1.18.2 与1.16.0（后一测试构建仅变更旧官方锁），真实 schema2 ZIP 119563 /117698 B（6文件）。两轮 Chromium 各5场景：1.18.2→1.16.0→1.18.2、显式项目回退、损坏已准备资源自动回退，实际 UI 版本/独立资源 ID/状态一致、首轮创建的草稿后续逐字节保留；第二轮逐一核对 HTTP 非 HTML资源 SHA。此记录在保留原页面初始导航的最终补丁之前采集，最终普通项目与签名快照浏览器回归另验。使用开发临时签名，未公布任何生产资源。
- 官方固定 GitHub 下载命令（固定仓库和 web-N release 三资产，先限长验签/精确身份再取完整ZIP）、显式已准备选择 CLI 分离，不接收任意 URL、凭据或 Web 路由、不自动启动/执行、不强制覆盖坏 pending。6项下载隔离传输和签名边界 + 2项真实 -I CLI选择测试通过，独立审核通过；真实子进程使用测试包装器确定性注入第一次已验签资源 HTTP 就绪失败，再启动原项目 HTTP 服务，旧端口关闭、实际保存草稿和 pending 原字节保留，launcher 4项专项通过；5s 网络连接/阻塞与每资产45s循环截止检查不是硬全程时限。无实际生产签名公钥、资源发布资产、实网下载和原生 WebView 热切换，不能称更新管理器已开放在线安装。下一步可信发布和原生生命周期，正常项目继续用固定 EXE+新dist。

- 性能：同一固定 Kit1.18.2、Chromium158 合成 100 节点/150 边，旧55和新56交错3+3，六轮真实功能全部通过。五种手势每轮累计 renderer tasks 总和中位 3688.95→3203.21ms（-13.2%，不是CPU占比/单帧）；P95中位 单拖33.3→33.4、平移33.4→16.8、缩放16.8→16.8、连线16.8→16.8、组拖33.3→33.4ms，全部手势严格P95≤16.7目标仍0/3→0/3。释放至写入响应中位181.88→127.25ms；新只读回执163.69、load207.6、最终解析确认250.94ms，旧解析286.81ms，样本存在波动，不保证普遍提速。新手势无需等待上一确认是功能变化。详见 [六轮原始数据](benchmarks/large-canvas-0.1.56-fifo.json)。另独立删除上游节点重复x/y属性的实验结果混合，连线累计+32.3%、缩放P95退化，不合并产品改动，仅保留[对照证据](benchmarks/large-canvas-0.1.55-remove-coordinate-props-experiment.json)。

- 最终冻结 dist 后独立 Python3.12 全量 **470/470**（196.553秒，Blender4.3.2真实合成场景任务，无跳过）；新增上段 HTTP 就绪故障包装专项4/4（3.358秒，其中1项为全量之后新增，总计471项唯一合同/回归覆盖）。早一轮真实 Blender 全量运行中恰好并行重建 dist，子进程在启动时未 ready 1项失败；本次串行完整重跑通过，不能说前次全部通过。46内置模块+4复合清单通过。固定 EXE SHA256 `dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366` 未改变；Linux缺Qt实机与Windows WebView2/Maya留待CI/实机，未发布正式签名包、Tag或Release。

## Unreleased · 原子手势收据 / 受信本机 Web 快照与 Kit 1.18.2（0.1.55-dev）

- 按已批准的[连续画布保存设计](WORKFLOW_GESTURE_PERSISTENCE.md)推进 A 阶段：`gesture-commit` 与 `gesture-receipt` 两个 API1 动作仅允许 translate 非零/move-note，固定合法工作区、32hex gestureId、精确旧 revision、原操作的服务器 canonical digest；查证静态 shape 不依赖当前节点是否已删除。已存在同身份同摘要直接回同文件收据不写/不重复历史、同ID不同请求拒绝、过期未知基准409、缺/淘汰 unknown 不当成未提交。schema 4 同文件 CAS 原子包含图/layout/history/receipt，旧1/2/3成功时才迁移，普通事务/undo/redo保持未淘汰历史收据，generation 区分历史与当前。128条与总1MiB限额；必须保住最新收据和实际一步撤销，无法容纳时明确拒绝原字节不变。当前界面仍走旧 edit/layout，未接连续队列、自动重发或崩溃恢复。
- 真实临时工作区HTTP/独立Python进程6项连续三轮通过（23.842/21.119/19.482秒）：真正原子落盘但客户端从未接收ACK，独立重启读回、重复请求零替换、node/note/undo/redo、严格 shape/跨已知工作区 unknown/未知拒绝、两进程同 revision 一胜、精确workspace os.replace前/后故障、129次真实写触发淘汰。Store专项6项，真实合法20节点大图25次旧历史写入约1,035,982字节，下一手势保留正确本次收据及撤销（1,035,983字节），旧收据/最旧历史按规则淘汰；另一合法124节点当前图591,681字节无法容纳新历史与收据时实际拒绝、原文件字节不变。既有Qt草稿格式和业务运行入口不变。
- 用户18:31/32两次询问0.1.54为何不能在线更新Kit。现已实现可信内部launcher显式配置的已选签名 Web 资源完整内存快照及同源 HTTP 服务，认证签名/选择/完整prepared树/版本和HTML身份，拒绝未声明外部 script/link/refresh/base/额外Studio meta，内存 bytes取自已验签ZIP，磁盘后改不影响运行；同核心/本机API严格相等，不放宽壳握手；失败显式使用项目dist、不修改永久选择。测试随机临时签名、无生产key/CLI/线上下载/原生热切换。真实 HTTP 11项，包括源实际dist资源SHA、身份混淆/坏树回退、真实session/Origin、非授权API与路由拒绝；真实Chromium默认本机同Kit fixture通过。另已独立用完整 product0.1.55/Kit1.18.2的合法签名资源加载真实编辑器、显示1.18.2、单次CAS创建节点，运行中损坏临时prepared JS仍返回签名原件；关闭/重开进程，安全回退原product0.1.55/Kit1.16.0项目且业务草稿原字节保留、零重复写、pending选择不变。不是生产在线安装或完整更新激活回执。新signed-resource浏览器测试入Windows Edge CI。
- 应用户希望新版，先独立核验正式 UI Kit 1.18.2 tag pinned `e16895752a5550a5c357c33757b55c2f65e74af7`（官方CI 52728911308成功、五资产中两tgz与Web manifest实际SHA逐一匹配；固定源清洁构建7文件与发布包摘要完全一致）。上游Issue #1已关闭，真实Chromium官方原样CSS 3主题×3质量×8种组件72/72断言：两扁平全部none、液态full/reduced/minimal按档降级。Studio独立0.1.54六套浏览器测试（preview/group/annotation/keyboard/gesture-toolbar/visual-continuity）全部通过。最终项目实际锁定1.18.2，继续只单Liquid-dark和两扁平、不引入背景，原短锁/玻璃节点静态光效/精确手势兼容保留。原生壳仍0.1.51、内嵌0.1.28，用户不需重新编译EXE。
- Kit 1.18.2 官方节点改2D translate并移除will-change；默认消费者100/150两对真实测试累计主线程各手势约2–3倍严重退化。保留Studio原 compositor-backed 节点：消费层外部 translate3d + will-change:transform，不改上游，继续无每节点实时背景采样，独立真实DOM响应式坐标/width/ARIA准确。最终旧54/新55独立交错3+3，各轮功能断言PASS。P95中位（ms）单拖33.4→50、平移100→66.7、缩放33.4→33.4、接线16.8→16.8、组拖50→33.4；累计renderer任务（ms）1450.92→1625.04(+12.0%)、1739.65→1218.18(-30.0%)、863.29→722.22(-16.3%)、339.57→403.31(+18.8%)、1987.04→1623.30(-18.3%)。先前广泛严重退化消除，单拖与连线仍有局部退化，不能称整体性能达标或无代价；全手势P95≤16.7门槛0/3→0/3。[六份正式、四份退化原始数据](benchmarks/large-canvas-0.1.55.json)。后续专注单拖/连线开销，可尝试消除重复Kit x/y prop（仅内部定位样式所用）与consumer transform计算，必须实际回归再采用。
- 0.1.54远端 Web包 CI52730881520成功、合同52730881550七job（Windows Edge包含新捕获与toolbar、固定EXE真实WebView2、4平台Python及Qt）全部成功。0.1.55 Linux Python3.12全量455项234.892秒通过（包括真实Blender4.3.2、手势与签名专项）；正式消费者切换至1.18.2后11签名及6Web发布包专项、固定46+4目录、Qt6五组再验。冻结最终19组正常Chromium、2实际timing/transform、2丢ACK、3无Blender预检、native-project真实进程/浏览器、visual-continuity、toolbar7场景、canvas-frame以及Kit guard通过。实际同核心0.1.55/Kit1.18.2默认签名回退1.18.2、反向选中1.16.0并回退项目1.18.2的实际编辑、草稿原字节与零重发也通过。最终 Kit 1.18.2 合成适配前全量浏览器完成后，在图形修复冻结状态再次通过 preview、group、annotation、keyboard、visual-continuity、gesture-toolbar、signed-resource 七套及11项真实HTTP签名服务门禁，真实大图见上。最终 Web ZIP117149字节6文件；新远端CI待核实。

## Unreleased · 位置保存视觉短锁 / 指针捕获取消（0.1.54-dev）

- 用户 18:14 补充两张实机截图：正常状态撤销/封装/预检/导出等亮，拖动后整排暂灰，适应画布保持亮，扁平主题也一样；由此定位为位置编辑自动保存的全局 busy 与按钮 disabled 材质联动，并非上游或 GPU 整屏闪烁。按用户要求不增加保存提示、动画、轮询或光标指示。
- 隔离真实 Chromium158 在旧0.1.53 三个主题分别暂扣真实 edit ACK，实际原本可用的撤销、封装、预检、导出、聚焦、复制、分组、添加注释八个按钮 native disabled 和计算材质均变化；重做始终灰、适应画布常亮，before/after工具栏PNG相同、held不同。新 `StudioAction` 区分短时位置保存锁与真正不可用：后者仍原生 disabled；前者保持材质、使用 aria-disabled 并在组件拦截 click/键盘且每个真实事务仍持有原 busy/CAS 守卫。不改变长期执行、加载及正常的不可用状态，不允许保存时重复操作。宿主下拉和原生参数输入仍保持真实临时锁以免丢字段，不称所有表单都无状态变化。
- 新 `gesture-toolbar-authoring.mjs` 真实7场景（液态、黛青、国风单节点、成组、注释成功/真实409/网络请求失败）两轮通过，逐个比较10个工具按钮拖动/ACK待定时 native disabled、opacity, color, background, border, shadow, transform、几何；相对基线变化0。42次真实鼠标操作+21次键盘撤销/复制/Enter无附加请求，无误封装或注释弹窗，原始真实失败/冲突回权威位置，短锁恢复；固定工具栏像素 before/held 6/7完全相同，第7场景仅局部126px变化（非整排灰化）。未新增保存提示。该测试已加入 Windows Edge CI。
- 0.1.53远端Web包52728168284成功，合同52728168179中4平台Python、Qt、固定原生EXE真实WebView2成功，上一轮Kit guard也在Windows通过；Edge group测试在真实捕获尚pending即释放时出现误选 output（期望 frames/source）。原因是 UA 的 pending capture 可能在 gotpointercapture 前取消而不发lost；窗口 capture阶段 move/up 仅匹配活动指针核对真正捕获，未获得或失去则取消、恢复位移和原选区不提交；下次真实按下按原规则开始。真实组回归显式验证 gotpointercapture 前 move/原位up、已生效未达阈值及活动拖动失捕获，保留原断言。确定性模拟丢失无事件/新短点击通过，未降低阈值或制造误提交。Windows真实CI待复验，无上游归因。
- 老板确认参考 ComfyUI 的编辑与持久化解耦路线（官方 workflow autosave、persistence V2 防抖）；详细 [设计提案](WORKFLOW_GESTURE_PERSISTENCE.md) 将原子收据、独立手势 FIFO、可恢复日志与关闭屏障分阶段实现。当前仅完成视觉短锁，不宣称已经支持连续后台保存。
- 100节点/150边实际 Chromium158、相同本机后台与同环境交错原0.1.53及新0.1.54各3轮，[六份原始记录](benchmarks/large-canvas-0.1.54.json) 全功能断言通过。五手势P95中位（ms）单拖33.4→33.3、平移50→50、缩放16.8→16.8、接线16.8→16.7、组拖33.3→16.8；累计 renderer 主线程任务（ms）924.67→974.80(+5.4%)、889.74→897.90(+0.9%)、607.32→524.86(-13.6%)、308.03→285.67(-7.3%)、984.67→1036.49(+5.3%)。累计时间非单帧/CPU占比；全手势P95≤16.7门槛0/3→0/3，仍不宣称普遍提速或无性能代价。
- 冻结 Python3.12 432项通过（239.567秒，实际Blender4.3.2），19组正常Chromium、native-project真实进程与浏览器、visual-continuity、2实际timing/transform、2丢ACK、3无Blender预检、canvas-frame、Kit guard、toolbar7场景两轮、Qt6五组和46+4清单通过；完整Web包115297 B/6文件。保持固定0.1.51原生壳与离线保底，不重建、未验证用户Windows或Maya；当前远端新版CI待复查。

## Unreleased · 画布注释回跳 / 布局回执与 Windows 构建根检查（0.1.53-dev）

- 用户实机报告 0.1.52-dev 节点移动整界面闪烁、注释更明显。隔离 Chromium158 对 0.1.51/0.1.52 连续采样真实服务转发但暂扣 HTTP ACK：普通节点位置连续；注释 before(821,532.375)→moving(849,556.375)→held 4帧(821,532.375)→ACK(849,556.375) 两版均复现。原因是 CanvasAnnotations.finish 在 CAS 回执前撤去 ghost；纯 layout 成功又走全图 clone/重测。用户 Windows WebView2 整屏光学闪烁未在 Linux 无头 Chromium 复现，不宣称其已经完全解决。
- 注释拖动合并到 rAF，note/group 使用 translate3d，完整分组平移不重排 left/top；释放位置保存为独立 pending 直至真实回执完成。期间不退出预览，当前拖动时禁相机位移/缩放，取消无 CAS；真实409只重新读取权威工作区/修订，不重发；编辑弹窗保存本地输入和明确提示。纯布局响应只在完整 graph/lastSaved/modules/嵌套/host/library 等严格相同时保留原节点与边对象，更新布局及修订/历史，首次分组才量高，其余差异走原全量权威路径。
- 新 `visual-continuity-authoring.mjs` 真实服务/浏览器严格四轮通过：节点 x382→410→held410×4→ACK410；注释 x821→849→held849×4→ACK849；真实争用409 note849→867→held867×4→权威907，未自动重提。编辑注释真实另一客户端成功、原请求409，明确提示并保留输入，取消后显示赢家文本，写请求恰一次。固定左上180×400 PNG字节哈希每组7帧只1个、外部控件与未选节点几何/可见性稳定，无 JS 异常；CI强制几何/ACK检查，像素恒等可选严格，不把 Linux 无头采样冒充真实 Windows GPU。新增测试入Windows Edge CI。
- 上游固定1.16.0 原样 CSS 独立三主题三质量计算样式证实 reduced 模式误对 daiqing-dark/heritage 启用 blur(8px)，full/minimal 为 none，三轮复现。上游[Issue #1](https://github.com/zgy-team/Zgy_UI_Kit/issues/1)已提交；1.18.0 官方 CI 10/10、main仍有同规则。这不是用户 full 模式整屏闪烁的确定根因；未修改上游，Studio 继续固定1.16.0。
- 0.1.52 远端 Web资源 CI 52723998763成功；合同 CI 52723998772 的 Linux/Windows 四矩阵、Qt及实际已交付 EXE WebView2 固定项目模式全部成功，Edge 前置 Kit guard 在 Windows真实 fixture根目录字符串比较失败。改用 Git 本身确认位于工作树且前缀为空，再验证固定commit及7文件摘要（不放宽）；目录别名接受、子目录及.git拒绝；Linux 三轮专项通过，Windows候选 CI 待复验。原生 EXE 无改动。
- 冻结 Python3.12 全量432项通过（280.034秒，真实Blender4.3.2）；19组正常Chromium、2项实际timing/transform、2项丢ACK、3项无Blender预检、native-project真实进程与浏览器重启、确定性canvas-frame与Kit guard均通过。独立连续性测试四轮及普通annotation/group另验；Qt6五组、46+4清单通过。最终完整Web包114782字节6文件。未重新宣称大图性能目标。

## Unreleased · P0 UI Kit 1.16.0 实际消费和前端更新识别（0.1.52-dev）

- 官方非预发布 v1.16.0 tag 指向 `f8990734b2f3effe1d1d2a2cd6555c695cf9e473`，核对 Web manifest、两份 tgz（13004 / 99200 字节、SHA256 对应）、独立源码构建和官方包中实际 7 个 JS/CSS 运行时文件规范化 SHA 全部一致。官方 CI 52715444972 Web Design System、四组 updater 与三组 Qt 成功；两个独立 Tauri Starter（缺图标、Windows tar 盘符）失败，Studio 不消费该示例壳。0.1.51 最终 main 的三项 CI 52715380956/52715380987/52715381042 全部成功。
- 真实 Studio Web 使用新 Kit，保留单 Liquid-dark 与两扁平主题，无环境背景层。初次实际 1440×900 截图发现旧 flex 选择框拉宽、品牌裁切，消费层调整 wrapper；1440/700 三主题真实截图通过，顶栏可见。真实 36px/22px 七步成组拖动旧版通过、新版仅30.857/少第一步；首次点击反选也被吞。原因是 Kit 延迟至首次过阈值才发 drag-start，自身抑制拖后 click。Studio 保存真实 pointerdown 与缩放/初始修饰键，待选指针纳入同一取消生命周期，按实际首尾位置预览并一次 CAS；按下时清理上一手势抑制，当前手势取消仍防误点击。Group 60 亚阈值步进、四组阈值前取消、首次 Ctrl/Shift 点击、恢复与单CAS，以及注释、键盘和确定性帧逻辑复验通过。没有修改上游 Kit。
- 更新管理明确实际工作台/Kit/核心/运行方式，原生壳未知不猜；上游发布记录不是安装包，检查网络故障不改变当前版本。只有可信准备验证才能投影为待选、核心版本严格一致，六类状态显式，无生产 key/下载/执行/激活；使用隔离 Ed25519 合成数据完成 stage→prepare→select→inspect 及破坏/权限/版本故障。构建锁增加七份运行时摘要核验，最终 Web 包核对实际 HTML 构建三项版本/提交，旧 dist 不得被重贴新版标签；这仍是构建一致性而非生产发布签名。
- 100节点/150边独立 Chromium158 测量发现上游节点实时 blur(14px) 的重大拖慢：未优化两对全手势 P95 大幅退化，最大200ms。最终仅 Studio 画布节点改静态玻璃渐变/边缘与选中高亮，禁用每节点动态背板模糊，其他按钮/卡片保持完整 Kit 材质。真实视觉、computed backdropFilter=none、功能断言均通过。相同云端 Intel Xeon 8573C/9逻辑处理器、1600×1000、相同脚本交错旧新各3轮，P95中位数（ms）单拖50→50.1、平移100→83.4、缩放66.7→50、接线16.8→16.7、组拖83.3→50.1；主线程任务累计单拖1709→2306ms(+34.9%)，其他分别2052→1628、1409→1048、443.5→251.2、2036→1563ms。不可将累计时间当作单帧或CPU占比，不宣称全局提速；全部手势P95≤16.7的严格目标仍是0/3→0/3。功能断言各轮通过。保留[六份正式与四份退化原始记录](benchmarks/large-canvas-0.1.52.json)，后续专攻单拖累计开销与帧门槛。
- Python3.12 431 项全量通过（234.964秒），包含真实 Blender4.3.2；后增加/单独复验 Web 包6项、待选状态3项与本机原生入口3项。五组 Qt6 和 46+4 清单通过。原生壳仍固定 0.1.51、内置离线保底0.1.28，用户安装/生产场景、Maya、Windows 原生项目实机与生产在线激活未测。最终 19 组正常 Chromium（group 增强断言两轮）、2组真实 Blender timing/transform、2组丢 ACK、3组无 Blender 预检、真实 native-project 进程/浏览器、确定性 canvas-frame 与 Kit build guard 均通过。原生项目旧测试曾在切空白后立即看到默认模板的同名节点，修为等待目标模板 active 且已启用，保留 1 节点及原草稿字节一致断言，普通入口一次及 native-project 三轮通过。新增 Windows CI 使用仓库固定原生 EXE 直接打开最新源码和 dist 两次，不重建，实际结果待 CI。完整 Web ZIP 114189 字节，6文件（最终静态光学适配）。

## Unreleased · P0 原生本机项目模式与 Windows 版待选记录竞争（0.1.51-dev）

- 0.1.50 远端 Web 资源包 CI 52711894756 成功；合同 CI 52711894811 的 Linux 两版本、Qt 和 Edge 通过，Windows Python3.8/3.12 在六并发待选版本发布时真实 WinError 5。修复为仅最后 os.replace 的 Windows 5/32/33 共享/访问冲突有界退避（总310ms），永久错误仍抛出且保全原记录，不重验或删除目标。收紧各平台6/6同时提交必须成功，真实临时签名及故障注入8项×3轮在Linux通过；Windows 3.8/3.12合同实际复验通过（包括6/6并发提交）。
- 用户实机打开旧原生0.1.28，最新Git不改变内嵌页面。0.1.51候选壳明确项目模式，定位固定项目目录及内部venv/脚本，私有限长nonce/版本/协议+实际HTTP头验证、固定环回导航，无远端capability、任意程序或DCC执行；实际WebView DOM确认后才算就绪，错误退回明确的离线预览，子进程异常退出/关闭回收。Python真实隔离进程与Chromium编辑、保存、退出、端口关闭及下次恢复独测通过，畸形握手及旧/错版本拒绝；原来的Python侧进程回归保留。embedded保持0.1.28，新壳另标0.1.51，原生Windows真实构建与WebView2 smoke（缺venv拒绝/保底/项目首次渲染/再启动）设为artifact发布门禁。Dot云未安装Rust/Windows；实际原生 CI 52714585907 通过Windows编译及WebView2保底、缺解释器拒绝、项目首次渲染与再次启动。artifact 18225677143 ZIP SHA256 369ca3a2ae2072caf1abba672c1ddcd3350ee502b8220233750088d1bfdee7af；固定EXE 7363584字节 SHA256 dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366，来源138e3d71d8ac20d4476e5c8fb4528110f39b9e28、GUI PE及壳/保底版本已核对后更新。未做Maya、用户电脑实机DCC执行或生产在线激活。
- 云端完整Python3.12 428项通过（148.549秒，真实Blender4.3.2），Web资源包97669字节6文件；19组正常Chromium+项目模式真实进程/浏览器、2组实际timing/transform、2组丢ACK、3组无Blender预检及canvas-frame全部通过；Qt6五组、46+4清单通过。候选CI 52714585829（Web资源）、52714585847（合同）与52714585907（原生）全部成功。此二进制交付是同一0.1.51的生成资产，不另升修订号。

## Unreleased · P0 前端资源待选记录 / P1 快捷选择器收藏（0.1.50-dev）

- P0 新增独立离线纯数据选择契约：准确版本、清单摘要、固定公钥和 API，待选记录写入和读取都重新验证签名候选与完整准备资源；幂等、切换、原子发布及写失败保全。只保留有界 canonical JSON，签名/资源/旧记录损坏显式拒绝，不执行、不下载、不激活、不改变活动版本。独审发现读取权限异常被误报为未选择，改为 lstat 仅捕获 FileNotFoundError；7 项真实合成签名契约各 3 轮通过，包括权限、IO 注入、并发六次提交以及保持原草稿。Linux 并发全部成功；Windows 共享/锁冲突可显式报告失败，测试要求完成者与最后记录严格匹配，尚未本机 Windows 验证。此版本仅本机可信缓存数据接口，不是生产签名或原生更新管理器、原生 WebView 热更新。
- P1 统一快捷节点、正向/反向拖线与双击/右键插入连线的候选收藏标记和「只看收藏」筛选；精确身份复用侧栏（内置固定版本，已安装/草稿还核对 SHA），与文字搜索相交，不改变兼容候选或顺序，每次打开默认全部。筛选/取消不写草稿，选择继续单次真实 CAS，反向替换仍需确认。旧 dist 无收藏入口独测失败，候选实际 Chromium 三组复验通过，含四维错误 pin、空筛选 Enter 不操作、键盘导航、取消、一次保存和撤销、既有冲突保护。
- 上版远端 CI 52708467999 / 52708468038 完成成功。五位 Astra 内部开发、独测、审查；冻结 Python3.12 全量424项（143.425 秒）通过，真实 Blender4.3.2 后台 FBX/OBJ、检查报告和队列用例；Qt6 五组、46+4固定清单，最终 Web 包97548字节6文件。最终19组正常 Chromium、timing/transform 实际报告、2组丢ACK、3组无Blender预检和canvas-frame全部通过；收藏新增断言纳入既有search/connection/insert与CI。未改指针算法，不宣称大图提速；未改 Kit 或 EXE/真实用户安装，未实测新版 Windows Edge/Maya/Tauri。

## Unreleased · P0 真实运行进度 / P1 键盘微移即时预览（0.1.49-dev）

- P0 单次运行展示已验证任务数/总数、当前节点、失败/取消/未知/未运行节点和本协调器实际单调时钟耗时；内部逐帧进度与ETA未知时明确未知，不猜测百分比，用节点数而非单节点耗时推断。确认的固定队列批次统计与新入队项隔离，移除计数独立，结束后不会把后续工作计入旧批次；其他协调器或重启无可信批次/时钟时显示未知，不改历史/回执/重试边界。日志主动开启跟随约2.5秒一次，沿用固定runId的16KiB尾部，关闭/退出面板/切换ID即停止、迟到响应隔离，已开启且同一任务终态时最多补读一次。独审发现启动异常计时不冻结，改为仅确认子进程停止时冻结；浏览器抓出v-show隐藏仍轮询，已用可见性修复；真实Chromium复验退出/停止后零新增读取、返回重新主动开启、终态补读最后日志、只读且不重复运行。真实Blender双场景FBX导出/回读及失败、取消、未知、批次边界通过。
- P1 键盘微移改为实际选区节点/相邻SVG端点、分组外框的即时本地预览；共享现有节点与相邻边快照/定位函数，按帧合并，最后方向键释放仅一次translate CAS。取消/失焦/鼠标动作/滚轮或草稿改变恢复原真实坐标、丢弃迟到帧；冲突409重新读取真实草稿、不重发。真实 Chromium 旧版首步预览失败，候选多倍率逐步节点/端点/组框、旁观节点不动、零预览写盘/单次保存、Esc/失焦/指针动作、undo/redo/reload及冲突后视觉恢复通过；保留既有F聚焦与焦点隔离。不改变原指针拖动算法（仅提取复用），未重测或宣称大图性能。
- 上版CI 52703219087 / 52703219072 全绿。五位Astra开发/独测/审查；首轮417项全量遇旧竞争测试读取非获胜服务的本地batchProgress为空：保留真正双向并发，同时核对胜方批次/败方未知、共享队列状态一致、子进程唯一、最终取消与后项pending，另两指定胜方场景，5轮15/15通过。冻结Python3.12全量417项再跑通过。浏览器发现切模板节点已呈现但目录未加载完，等待目标模板按钮已启用再实际双击，原断言保持（3轮通过）；冲突提示恢复旧文案“另一个窗口”同时重新读取。最终19正常真实Chromium+timing/transform+2丢ACK+3无Blender预检、canvas-frame、Qt6五组、46+4清单及最终Web包97248字节6文件通过。新增progress浏览器入CI。未实测新版Windows Edge/Maya/Tauri，未改Kit/原生EXE、实际安装或生产场景。

## Unreleased · P0 报告概要 / P1 展开复合节点（0.1.48-dev）

- P0 成功运行的固定场景/动画范围/对象变换报告可在当前与历史界面查看结构化只读概要。任务原生回执通过的轮次观察报告身份、SHA256，成功终态封存与运行账本/索引、授权根及精确节点输出绑定的独立预览凭据，最多8份、每份256KiB；查看时再次核对，不接收用户任意路径、不返回原文或名称、不重执行。旧运行无预览凭据、未知/失败、输出缺失/改变、越界/超限、坏结构等明确拒绝且不改变原运行状态。此为本机可信工作目录中已观测文件的一致性检查，不是对同用户任意篡改执行账本的防护。独审发现单凭错误样本长度会误报有效，最终复核对象名称唯一性、矩阵与各宿主变换通道、帧区间、scene已保存时间范围及timing/NLA语义等；3项畸形投影测试、3项独立真实HTTP（用户自有临时合成场景）通过。实际 Blender4.3.2 三类报告、单次和重启后队列，真实Chromium三种模式包含当前概要、历史再查看、缺失凭据/修改文件明确拒绝并清掉旧显示、一次运行不重放及源 SHA 不变。Maya 格式投影测试通过，未实机。
- P1 当前图式复合节点实例展开一层：以固定模块精确参数投影生成独立新 ID 的子节点、映射边界输入输出与内部连接、保留嵌套固定引用（可逐层展开）、原模块清单/摘要及其他实例不改。现有分组替换成员、注释保留，超限/不可验证/无可撤销空间拒绝，CAS一次保存即可整体回退。此操作不是直接在只读嵌套视图里编辑共享模块；重新封装可形成独立模块。真实HTTP独测包含编译语义与连接参数验证、嵌套、其他实例、非法请求零保存、双客户端单赢家和409保全、布局/撤销重做；真实 Chromium 独测和最终回归通过实际属性面板展开、只读子图隔离、刷新保留、只一次请求、撤销重做，未执行DCC。
- 前版CI 52699282843/52699282824均成功。五位Astra内部开发、独测、审查；Python3.12全量415项通过、真实Blender4.3.2场景/动画范围/对象变换以及FBX/OBJ/队列回归、18组正常Chromium+实际timing/transform+2丢ACK+3无Blender报告预检、canvas-frame契约、Qt6五组、46+4固定清单及Web包96232字节6文件通过。expand浏览器入CI；Maya/Windows新版Edge/Tauri未实机；未改Kit、原生EXE、用户安装和生产场景。未改指针算法、不重报大图性能。

## Unreleased · P0 对象变换采样 / P1 键盘微移与选区聚焦（0.1.47-dev）

- P0 固定两宿主 `inspect.transform@1.0.0` → `export.cli/transform-report` 白名单，已展开图与编译计划双层检查，明确不重复对象、整数范围±1000000、最多20000对象帧，空options/无ZIP；保留固定可信宿主、源/输出授权根、源身份、已有文件拒绝、显式确认、队列回执，不新增任意命令和脚本。四项独立实际 HTTP/Blender4.3.2 测试覆盖合法逐帧父子局部TRS、求值世界矩阵、目标排他、帧号与报告数据、单次及重启后队列、源SHA、既有产物保护与无重放；错ref、额外options、根外、超限/无选择/范围及源变化拒绝。真实 Chromium 有 Blender 真实生成与无Blender预检/放弃均通过。Maya 对应既有适配器源码契约，未实机。
- P1 方向键 1 单位/Shift×10，按住累计位移、显示本地待提交数值（不是逐帧移动节点），释放最后方向键仅一次 translate CAS；Esc、失焦/切换、revision/手势变化清理，文本、端口、按钮、弹窗和只读子图不抢键盘。实际测试发现 Kit 节点 click.stop 阻断了节点选中后的画布 focus，改为捕获阶段且排除交互控件；真实浏览器独立构建和冻结资源均复验通过。F/聚焦选区以选中实际外框计算 camera，改变 pan/zoom 不落草稿。测试多键交叠/重复、Shift、无写入取消、选择和非选/连接/注释不变、撤销重做刷新、双客户端 CAS409保留、焦点正确、不同倍率居中；不修改原指针拖动算法，未重报大图性能。
- 上版远端CI 52695714304 / 52695714288 全绿。五位 Astra 内部分工开发、独测、审查。Python3.12全量408项通过（最终纯UI焦点修改前；相同后端和测试，最终dist重新构建并完成真实浏览器）。Chromium17组正常+实际timing/transform+2丢ACK+3无Blender报告预检、canvas-frame、Qt6五组、46+4固定清单与最终Web资源包95302字节6文件通过。新增键盘/transform浏览器用例入CI。未修改Kit/原生EXE、用户安装和生产场景；未实测Windows新版Edge、Maya、Tauri。

## Unreleased · P0 动画范围检查 / P1 选区排列（0.1.46-dev）

- P0 两宿主固定 `inspect.timing@1.0.0` → `export.cli/timing-report` 白名单；空 options、无 ZIP/对象过滤、可选有序整数范围（±1000000），保持源与输出授权根、现有产物拒绝、确认和队列/回执，不加任意执行入口。真实 Blender4.3.2 场景保存范围101–104、FPS=30/1.001、Action局部范围2–8、显式比较范围100–102、真实 NLA 偏移和变速分别核验；不把Action局部范围视作场景时间越界。独测发现真实4.3.2 Action 没有 is_empty 属性导致报告失败，修复保留新版属性优先、旧版通过真实 FCurve.is_empty 判断，独立实测空Action/空FCurve排除。3项真实HTTP测试含单次、队列重开、错ref/授权根/已有产物/源变更/越界拒绝，源SHA和成功产物不变。真实Chromium有Blender实际执行报告及无Blender预检放弃均通过；真实Blender旧原生OBJ/时间范围烟测通过。Maya/Blender5未实机复验。
- P1 选区提供左/右/顶/底对齐及水平/垂直等间距，测量真实 DOM 外框并去除缩放，稳定ID排序、首尾保留，间距不足/超64项提示/拒绝。单批现有move操作CAS、无变化零提交、不写非选节点/图边/注释，撤销重做整体生效。选区活动手势、复合只读子图及编辑对话框隔离，修复中键平移丢失指针捕获时状态滞留。独立真实 Chromium + Python authoring 两轮通过六种排列、不同节点几何/缩放、单次CAS、无变化、撤销/重做/重开、真实双客户端冲突409保留、注释和连线及非选节点不变、错指针与丢捕获、只读子图隔离。没有修改拖动位置计算算法；未重新宣称大图P95达标。
- 上版0.1.45 GitHub Actions 52689952198 / 52689952195 两条成功，包括四Python/Windows Edge库和报告/Qt。五位Astra内部子智能体开发、独测、审查。新版Windows/Maya/Tauri实机待复验；未改UI Kit、原生EXE、用户安装和生产场景。

- 最终冻结 Python3.12 全量404项通过、真实 Blender4.3.2 FBX/OBJ/报告/重试通过；首轮并发重负载发现既有启动测试在标志文件空字节阶段提前读取，改为有界等待实际写入，保留精确单次启动和取消断言，5轮双竞争专项10/10通过后完整重跑404项全绿。Chromium16组正常（含排列）、额外timing报告、2组丢ACK与2组无Blender报告预检、canvas-frame契约、Qt6五组、46+4清单摘要、Web包94377字节6文件均通过。

## Unreleased · P0 场景检查报告 / P1 节点库分类与收藏（0.1.45-dev）

- P0 保持原有 Web FBX/指定帧 OBJ 受限执行契约，增加两宿主固定 `inspect.scene@1.1.0` → `export.cli/scene-report` 白名单；图展开及编译后双层校验，空 options、无 ZIP、无对象/帧范围，固定宿主、已有输出拒绝、源/输出授权根检查和显式确认，复用原生既有报告适配器、回执与队列，不增加任意脚本或命令。真实 Blender4.3.2 合成 .blend 的单次运行与重启后队列分别得到两份 JSON，30fps、101–104、网格/相机各1、精确回执、源 SHA、不覆盖与不重放均验证。3项独立HTTP专项（旧ref/非空options/路径/跨宿主/已有产物/源变化拒绝）通过。真实 Chromium 既验证无宿主仅预检JSON/放弃不落盘，也实际显式确认 Blender 生成报告、切换面板后核对内容和单次请求。Maya 对应路径源码核验，未实机。
- P1 分类筛选叠加搜索、收藏星标、只看收藏；当前 DCC/来源/固定版本/动态 SHA 四维绑定，改摘要或版本不串收藏、不复活已移除模块。最初本地浏览器方案发现服务动态端口不能跨重启，改为作者服务权威独立 `preferences/node-favorites.json`（1000项/512KiB）固定文件/API，输入约束、线程锁与跨进程锁、幂等单项写入/原子替换、坏数据拒绝覆盖；不读写工作流草稿或CAS版本。预览仍为同源 localStorage，无跨设备承诺。4项独立测试含24并发、版本/摘要/来源/DCC隔离、重启、损坏/过大/非法输入/模拟写失败。真实 Chromium 初候选3轮及最终候选完整通过：不同端口重开、两独立浏览器并发、真实库替换同ref不同SHA、删除收藏、DCC切换、损坏文件原样、预览存储失败不阻塞、零草稿变更与正常添加一次精确CAS。未宣称多窗口实时推送。
- 前版GitHub Actions 52686068412 / 52686068414 全绿；Linux/Windows Python3.8与3.12、Qt、Windows Edge 插线/重试/合帧均通过。五位 Astra Dot 云端分工开发、独立测试与审查；最终冻结 Python3.12 全量400项通过，实际 Linux CPython3.8.20 报告3项（含Blender）和收藏4项通过；Chromium15组正常+2组丢ACK+无Blender报告预检、canvas-frame确定性契约、Qt6五组、46+4清单摘要与 Web 资源构建（93209字节6文件）通过。新增报告和库浏览器用例纳入Windows CI。未修改UI Kit/原生EXE、用户安装和生产场景；未重测大图性能（本轮不改画布算法）、未实测 Maya/Windows GUI/Tauri。

## Unreleased · P0 失败/取消任务重预检 / P1 精确连线与合帧（0.1.44-dev）

- 五位 Astra 在 Dot 云端独立开发、测试及审查。P0 新增失败/取消队列项「重新预检」与独立限时一次性确认（120 秒）。按原冻结图和审批摘要重新核对源身份、宿主、授权目录及输出；队列修订、容量、同目标待项、活动/未知/待核实状态和原输出保护全部复检。确认只原子追加新 pending 行，原记录和日志不变、不运行或自动续跑。队列满时预检前拒绝，已有文件绝不覆盖，过期或重启票据拒绝。9 项独立实际 HTTP/子进程测试：明确失败和取消、原图、新旧审批和并发、源/宿主/输出/目录变化、过期和满队列均通过。真实 Blender4.3.2 合成场景，原尝试通过测试控制子进程明确失败且无输出，之后真实 Blender 重新预检、显式独立入队与启动，FBX回读仅目标网格，源SHA、原失败行及ledger逐文件SHA未变，成功回执验证，重开重复启动不重放，产物mtime/SHA不变。云端实际 CPython3.8.20（含真实 Blender）同9项专项通过。
- 前版 0.1.43 资源包CI 52681997811成功；合约52681997838的 Linux/Windows Python3.8 与3.12四矩阵全部成功，Qt通过；Windows Edge 插线测试在撤销后固定数组序号 edge-0 实际请求 sibling 而非 dst。本版语义四元组作为稳定渲染key，旧连线引用/修订不允许插入；独立实际浏览器用真实事务交换边顺序并检查稳定命中点，仍严格断言业务目标/全量CAS。真实 Chromium 插线连续三轮通过，新版 Windows Edge 待 CI 验证。
- 节点拖动预览按动画帧保留最新位置，释放同步兑现终点，取消/失捕获无晚到修改。直接测试真实 Vue 状态及 useCanvasSelection，64 个同帧输入仅一个绘制回调，缩放、组拖、相邻线段、终点、取消和仅一次提交契约通过；独审三个缩放倍率×三种结束方式通过。实际 100 节点/150 连线 Chromium158 旧/新同脚本各三轮，累计主线程任务中位数单拖 541.02→549.41ms（+1.6%），组拖569.72→547.06ms（-4.0%），平移456.12→443.95ms，缩放334.47→335.31ms，连线220.29→221.72ms。常规逐次输入下无稳定提速，P95 仍约16.7–16.8ms，全部≤16.7ms门槛0/3→0/3；SVG路径单/组960/1180不变。六轮组拖、端点、零写盘取消、一次事务与撤销均通过，保留[原始记录](benchmarks/large-canvas-0.1.44.json)。
## Unreleased · P0 离线资源准备 / P1 拖动增量渲染（0.1.43-dev）

- 五位 Astra 在 Dot 云端独立开发、测试及审查。P0 重新读取专用缓存中三份候选证据，固定公钥/准确版本/API重验后按严格清单逐项准备，完整目录原子发布为 `prepared/<version>/<manifest_sha256>/`；同版冲突、损坏或多余内容拒绝覆盖，未激活/执行/联网；写一次不是操作系统只读或防断电承诺。10 项独立测试连续三轮通过（每轮含8次并发）；上一版暂存11项仍通过。实际本版 Web 资源 ZIP 90232 字节/6文件，临时 Ed25519 签名后完整准备并与构建输出逐字节核验。
- 上一版 0.1.42 GitHub CI 资源包 52678146321 成功；合同 52678146332 的 Linux/Windows Python3.8 都因模拟 OS rename 未触达 Path.rename 的真实发布边界导致单项失败，其余 Python3.12、Qt 及 Web 通过。新版本用 Path.rename 注入 ENOSPC，保留真实失败和旧资源/用户数据断言；云端实际 CPython 3.8.20 + cryptography 47.0.0，21 项离线候选/资源测试通过。新版 Windows CI 待验证；可选后端未安装时测试显式跳过，CI 保留安装。
- P1 将每个节点与每条 SVG 边进一步拆分为独立响应式组件，保持原有布局、坐标与事件语义。真实 Chromium158，100节点/150边，1600×1000 DPR1，旧版与候选各三轮同一脚本，不并行重负载。64次鼠标移动的 renderer 主线程任务累计值中位数单拖 987.78→540.98ms（-45.2%），组拖 954.90→513.45ms（-46.2%），连线 210.46→172.59ms（-18.0%）；路径变化单960/组1180、布局读取0不变，五项手势 P95 约16.7–16.8ms，严格全部≤16.7ms门槛 0/3→0/3，仍未达标。该累计值非单帧或CPU占比。组拖并取消零写盘、静止节点未移动、拖动中及最终端点误差≤0.00002158 CSS px、单拖释放/连接/撤销分别一次原子替换。保留六份[原始记录](benchmarks/large-canvas-0.1.43.json)。
- 最终 Python3.12 384 项全量通过，真实 Blender4.3.2 FBX/OBJ及队列恢复回归；Chromium158 12组正常+2组丢启动回包通过，Qt6五组、46+4清单摘要与资源包构建通过。未实测 Maya/Windows GUI/Tauri、正式发布者密钥或在线更新。没有重建原生 EXE、修改 UI Kit、用户安装或生产场景。

## Unreleased · P0 可信资源候选 / P1 百节点画布测量（0.1.42-dev）

- 五位 Astra 在 Dot 云端分工，独立测试与审查。P0 可选标准 `cryptography` Ed25519 后端，由受信部署端提供固定公钥与准确版本/API；先验证清单原始字节的签名，再拒绝非规范、重复键、错误清单版本/路径/包/文件摘要。仅暂存 `manifest.json`、`manifest.sig`、`bundle.zip`，完整写入后原子发布到专用本地缓存，不解压、执行、联网、改变活动版本或用户数据。同版并发复验、冲突及损坏不覆盖，缺 Backend/密钥失败；本地同账户任意写入不在信任边界中，未来激活必须重新验签。11 项独测连跑三轮、旧发布包 5 项、24 次与另 3×12 次并发验证、真实 Web 6 文件包使用临时 Ed25519 密钥离线暂存回读均通过。不配置真实生产公钥，不发布签名包或声称已热更新。
- P1 将节点/连线渲染与画布平移缩放分离，不因相机变换遍历全图重测端口；真实结构/主题/窗口/编辑变化仍更新。实际 Linux 无头 Chromium158（AMD EPYC 7763、9 逻辑处理器、1600×1000、DPR1），合成合法 Maya 图 100 节点 / 150 边，旧/新同脚本各 3 次。P95（ms）旧→新：拖动 16.8/16.7/16.7→16.8/16.8/16.8；平移 33.4/33.37/16.8→16.7/16.7/16.8；缩放 33.3/33.3/33.3→16.8/16.8/16.8；接线 16.7/16.7/16.8→16.8/16.8/16.8。32 次滚轮 DOM Rect 9088→32、SVG path 改写 9600→0；CDP 主线程任务累计中位数缩放 1120.36→317.54ms（-71.7%）、64 次平移 1029.90→480.93ms（-53.3%），不是单帧耗时或 CPU 占比。完整原始数据见 [六轮记录](benchmarks/large-canvas-0.1.42.json)。全手势 P95≤16.7ms 的门槛仍未满足（0/3），单拖未稳定提速，不标记完成。接线/撤销回执和落盘全部正确、端点误差≤0.000022 CSS px；额外 Python 审计钩子复验原子写盘次数，拖动/相机/连线预览期间零新增，节点释放/接线确认/撤销各一次。审查在两种缩放比例额外确认拖动距离和连线端点正确。
- 最终冻结源 Python 3.12 全量 374 项通过（新增 P0 11），Chromium158 原有十二组真实交互与单任务/队列丢ACK两组通过；独立大图、组拖动/注释、连线插入、多缩放点位验收通过。真实 Blender 4.3.2 FBX/OBJ与队列恢复旧能力回归，Linux Qt6 五组、固定46+4清单及 Web 资源包构建通过。
- 0.1.41-dev 两条 GitHub CI（52674471501 / 52674471564）均成功，Linux 与 Windows 四个 Python 矩阵和 Windows Qt/Web 全绿；本版新增验签测试 CI 明确安装后端，真实性能基准不作机器相关 CI 时间门槛。本轮未实测 Windows GUI、Maya、Tauri 原生、生产签名或在线激活；未重建原生 EXE、未修改 UI Kit、用户安装及生产场景。

## Unreleased · P0 独立 Python 侧进程 / P1 现有连线插入（0.1.41-dev）

- 五位 Astra 在 Dot 云端独立开发、测试与审查。P0 固定受信本地解释器及项目入口，私有有界 stdio 握手核对协议/核心版本/随机挑战/端口；父端固定构造回环地址并检查真实首页的编辑会话标志（禁止执行标志），不信任任意地址或程序。子进程仅启用原有 authoring，无 DCC 执行；EOF、超时、非法协议与异常退出回收自有进程，不残留端口、不接受额外控制命令。真实独立浏览器重开恢复草稿而非缓存，过期会话与跨源拒绝。开发者 API 与局限见 [原生桌面](NATIVE_DESKTOP.md)。
- P1 双击/右键实际 SVG 连线或从节点检查器选择原线并使用键盘。依据当前修订及精确原边同时过滤两端端口和 DCC，包含可用内置、草稿固定及本地已安装的精确版本；显示显式端口配对。单 CAS 事务断开原边、添加节点并连接两端，保留原扇出和布局，支持单步撤销/重做。取消、无候选、不可用固定版本、错误端口与并发冲突不写磁盘；Esc 恢复触发按钮焦点。
- 冻结源 Python 3.12 完整 363 项通过（新增侧进程 7、插线 7）。真实子进程专项独测连续两轮通过，12 次并发启动/关闭，硬退出/握手错误/超时及不符首页拒绝与回收；新增真 Chromium 侧进程编辑与重启两轮、实际 SVG 插线三轮；独立审查再次通过、交叉验证侧进程+插线。最终 Chromium158 12 组和单/队列丢回包两组通过，真实 Blender 4.3.2 FBX/OBJ/队列回执旧能力回归通过，Linux Qt6 五组、Web 资源包构建和固定46+4清单摘要通过。
- 0.1.40-dev 的两条 GitHub Actions（52670587819 / 52670587767）均成功，Linux 与 Windows 四个 Python 矩阵及 Windows Qt/Web 全绿；本版追加插线与侧进程浏览器 CI。未实测新 Windows GUI、原生 WebView/Tauri、Maya 或100节点性能；未重建原生 EXE、未修改 UI Kit、用户安装或真实生产场景。

## Unreleased · P0 精确队列回执核对与日志 / P1 可视分组与注释（0.1.40-dev）

- 五位 Astra 在 Dot 自带云端电脑独立开发、测试及审查。P0 仅在可信运行器确认子进程已退出且终态已验证后，封存队列项、runId、修订号、审批摘要、原生 ledger、宿主与授权根及产物文件身份。恢复持有单一协调器租约，核对终态并先写队列、再移除精确旧活动标记；缺失、冲突、仍存活协调器、旧版无凭据或产物变化拒绝，不重新运行、不释放未知任务、不继续未明确启动的队列。修复终态已写但标记未清理时误移除记录的问题。日志仅按 runId 读取固定 worker.log 最多 16 KiB 的纯文本尾部。
- P1 Web 工作区独立布局：从多选创建组框、改名/移除，组框跟随节点；纯文本注释可编辑、拖移、取消；CAS 和历史原子保存，旧草稿仅有效标注时迁移 schema 3，保留旧图与未应用参数。删节点、收缩组、撤销和重做为同一事务，导出图及执行计划不变。真实 Chromium 复现并修复标注弹窗按钮焦点的 Ctrl+Z/Y 误触底层撤销与浏览器默认撤销未提交文本；保留文本框内原生编辑操作。
- 最终冻结源 Python 3.12 完整 349 项通过（新增 P0 9、P1 8）；真实 Blender 4.3.2 FBX 导出、模拟队列提交中断后核对、产物 SHA/mtime 不变、重新导入仅目标网格、源 SHA 不变；跨进程协调租约、失败/取消、终态写入间断和 CAS 回归通过。最终 Chromium 158 十组（预览、作者、连线、搜索、历史、成组、标注、回执、单任务、队列）及单/队列丢启动回包两组通过；独立标注两轮通过。Linux Qt6 五组、Web 资源包构建及固定 46+4 清单摘要通过。
- 0.1.39-dev 的两条 GitHub Actions（52666661018 / 52666660878）均成功，Linux 与 Windows 四个 Python 矩阵、Windows Qt/Web 浏览器测试全绿。本版新增注释及核对回执浏览器 CI。未实测 Windows GUI、Maya、Tauri 原生或100节点性能目标；不改原生 EXE、UI Kit、用户安装及真实生产场景。

## Unreleased · P0 持久队列 / P1 成组操作（0.1.39-dev）

- 五位 Astra Dot 云端分工开发、独立测试与审查。P0 队列有界保存经预检的固定工作流、计划摘要及状态，确认时固定批次，串行启动并逐项重验；后加任务不被自动执行，取消/失败/未知停队，重启待项保留但须再确认。批次 ID 防止迟到暂停误停新批；整档 SHA 校验防意外文件损坏（不是抵抗有本地写权的恶意编辑），变更前全量图结构复核。
- P1 Ctrl/Shift 增减选、Shift 框选、Ctrl+A/D、成组拖动预览和复制内部边，精确 ref 与实例参数保留；单次 CAS / 撤销，失焦、取消、捕获丢失或修订冲突恢复。拖动不逐帧写盘，局部更新相关连线；未完成大图性能目标。
- 最终 Python 3.12 完整 332 项通过（新增 P0 9、P1 6）；真实 Blender 4.3.2 双场景按确认顺序 FBX 导出/重新导入，只有各自目标网格，原场景 SHA 不变；OBJ 回归通过。Chromium 158 预览/作者/连线/快速搜索/历史/单任务/成组/队列八组实际交互通过，额外单任务及队列丢启动回包复验通过；Linux Qt6 五组通过。46+4 固定清单摘要不变。
- 0.1.38-dev 的 Linux 与 Windows 两套 Python 矩阵、Qt 及 Web 资源 CI 通过（之前 Windows 路径身份断言问题已闭合）；Windows web-preview 仅新增搜索测试在初始目录加载仍禁用期间触发手势导致超时，已改为等待真实刷新按钮可用，分组测试同样等待；历史面板新增只读 queue 请求允许列表。待新版Windows CI再次复验。未验 Maya/Windows/Tauri 实机、不改原生EXE、UI Kit或用户安装。

## Unreleased · P0 指定帧 OBJ 与历史 / P1 节点快速搜索（0.1.38-dev）

- 五位 Astra 内部子智能体分工、独立测试与审查；P0 仅扩展固定内置指定帧 OBJ，须提供所选网格与单帧范围。历史最近100条、单页最多20条，旧记录查看不影响活动状态、取消或票据；坏单项隔离，矛盾成功回执降级 unknown，运行记录读取采用既有安全路径/限长校验，拒绝符号链接与重解析点。旧版 latest 索引默认迁移，早期未索引记录不被删除。
- P1 空白双击/右键快速搜索、中文输入法 Esc/Enter 和平移后立即双击回归；兼容候选扩展到实际已安装模块，ref+SHA 固定、DCC/端口过滤、库损坏保留基础候选，精确安装+连线一次 CAS/撤销；新旧候选冲突不写入磁盘。
- 最终 Python 3.12 完整 317 项通过（新增 P0 5、P1 6），云端 Blender 4.3.2 真 OBJ 指定第4帧、目标网格/顶点位置回读、源 SHA 不变，FBX 回归继续通过；Chromium 158 真实预览、作者、连线、搜索、历史、后台运行 6 组通过，额外丢启动回执测试通过；Linux Qt6 5 组通过。46+4 固定清单摘要不变。
- 0.1.37-dev Web 资源 CI 成功；契约 CI 中 Linux 两矩阵、Windows Qt/浏览器通过，Windows 两 Python 矩阵仅临时目录长短路径字符串比较失败。已改用 samefile 验证真实目录身份，云端回归通过，待本版 Windows CI 复验。云端 Blender 构建不包含 Alembic，不开放 ABC；Maya/Windows/Tauri 实机仍未验收，不重建 EXE，不改 UI Kit。

## Unreleased · P0 基础后台 FBX / P1 智能连线（0.1.37-dev）

- 五位 Astra 子智能体分工（P0、P1 开发、各自独立测试、独立审查），全部在 Dot 云端。显式 Web 执行模式先验证固定节点白名单及输入/输出根，再编译计划并签发一次性确认票据；锁定草稿修订与源身份，固定宿主程序，单运行、取消、逐节点状态、持久记录与重启回读。异常遗留活动记录阻断重发，未开放其他格式、在线宿主和队列。
- P1 真实双向拖线、空白兼容筛选、键盘选择、明确替换和一次撤销。中止、失焦、过期修订、失捕或无效释放不写草稿，保留旧连线。候选只覆盖内置和草稿内固定节点；未完成整条 P1 或大图性能目标。
- 最终 Python 3.12 完整 306 项通过（新增 P0 12 项 HTTP 与 P1 4 项；真实 Blender 4.3.2 FBX 导出重导入，只有 Body 未导出 Exclude，源哈希不变）。Linux Qt6 五组及 Chromium 158 实际静态预览/作者编辑/连线/后台运行四组通过，额外丢失启动 ACK 真实 Blender 浏览器回归通过：一次启动，一份 FBX，状态对账成功。46+4 清单摘要未变；0.1.35 和 0.1.36 两条 CI 各通过。
- 仍未验证 Maya/Windows/Tauri 主窗口、其他执行格式或当前场景在线执行；不重建 EXE，不改 UI Kit、用户电脑或正式场景。

## Unreleased · ComfyUI 对标路线图（0.1.36-dev）

- 仅 README、更新日志、版本字段和 Web 构建快照同步；未改运行时逻辑。README 本地链接、版本一致性验证通过，云端 authoring 31 项、Chromium 158 预览及编辑两组通过，46+4 清单摘要不变。未重建原生 EXE，无新增 Maya/Blender 执行宣称。

## Unreleased · Web 复合模块入库与跨工作流复用（0.1.35-dev）

- 通过显式 `save-embedded` 请求绑定工作区、修订、ref 与 SHA；在草稿快照锁期间验证所选私有复合模块及精确依赖，复用标准 ModuleLibrary 的 CAS。保存不写草稿、历史或实例私参，不发布或执行。不同摘要冲突、过期修订、库竞争和写失败均拒绝或可重试；已保存模板不因撤销草稿被删除。
- Dot 云端独立代码、测试、审查三角色。最终 Python 3.12 完整 290 项回归通过；新增专项 9/9 在 CPython 及真实 Blender 4.3.2 后台进程各通过。Linux PySide6 6.8.3 五组隔离 Qt 场景通过，真实 Chromium 158 预览及编辑两组通过（实际入库、刷新、另一工作流添加、子图及撤销）。CI 覆盖全部 authoring 专项。46+4 清单摘要不变。
- 0.1.34-dev 两条 CI 成功；当前仅云端，未运行 Maya/Windows 主界面、Blender 交互界面或 DCC 导出。未改原生 EXE、UI Kit 固定版本或用户安装。

## Unreleased · Web 复合节点封装与草稿复用（0.1.34-dev）

- 真实 Web 多节点勾选、命名、一次封装事务复用 `compose_graph`，以当前修订校验节点 ID；映射外部输入输出及私有实例参数，清单中私有值归零。草稿目录允许同一固定清单添加新实例，嵌套可进入只读子图。取消或非法收缩、旧修订、跨宿主引用均不写原草稿，不安装模块。
- 新增 5 项专项验证：真实编译器封装前后输出一致、原始实例值保留与清单隔离、单次撤销/重做/重启、非凸选区导致循环时拒绝、Maya/Blender 嵌套及错误模块目录独立。Maya 2024/2025 各 281 项完整回归通过，真实 Edge Web 编辑全链路最终 2 轮及预览 1 轮通过；46+4 模块清单摘要不变。
- 0.1.33-dev 两条 CI 成功（52637582003/52637581968）；未改 UI Kit、原生 EXE 或用户实际安装，未新增真实 DCC 执行能力。

## Unreleased · Web 真实已安装模块库（0.1.33-dev）

- 旧版真实 ModuleLibrary 中的 Maya/Blender 复合模块无法进入 Web 画布；新增目录读取、手动刷新、DCC 过滤和精确 ref/SHA 的添加事务。使用真实目录与标准清单测试；仅嵌入所用依赖，禁止隐式升级；多版本并存，原图固定版本。
- 新增 3 项专项覆盖空库只读、Maya/Blender 隔离、错误摘要、真实安装依赖、同 ID 多版本、索引及 manifest 损坏后现有草稿依然可查看和修改。实际 Edge Web/Python 入口连续 2 轮完整通过（含安装目录不变、刷新损坏目录、钻取已保存复合节点），静态预览通过；初次浏览器用例因返回按钮文本写错失败，修订为实际标签后通过。
- Maya 2024/2025 各 276 项全量单测通过；46 项内置及 4 项示例清单摘要不变；0.1.32-dev 两条 CI 均成功（52609750283/52609750621）。未修改 UI Kit、原生 EXE、实际用户安装或工作区；无新的 DCC 执行实测。

## Unreleased · Web 复合节点多层只读钻取（0.1.32-dev）

- 基于实际固定版本清单与 `project_composite` 逐层映射实例参数，使用当前草稿修订号校验实例路径；未知/非复合/过期路径拒绝。返回父图保留选择、缩放、平移，子画布屏蔽编辑、预检、导出和撤销重做；验证前后草稿原始字节一致。
- 复用图模型和 Registry，不新增脚本执行，不改变 DCC 运行能力；原生 EXE、UI Kit、用户安装未改动。

- 另复现了输入路径时因画布重绘把尚未提交的值还原为空（滚轮缩放触发，旧版用例失败）；字段独立保存临时输入，失焦保持真实事务校验。双 Maya 2024/2025 各 273 项全量通过；Edge 实际 Web 工作流浏览、编辑、双层钻取、非默认实例参数及缩放回退重复 3 轮通过，静态预览通过；0.1.31-dev 的两条 CI 均已通过（52576734451/52576734536）。未实测新的 DCC 执行。

## Unreleased · Web 工作流持久化撤销与重做（0.1.31-dev）

- 在旧 Web 草稿上复现撤销/重做请求不受支持；新增同文件原子历史、唯一事务代号，防止撤销回相同内容时旧请求再次被接受；无效批次、无变化编辑、写入失败保持原草稿及历史。旧 schema 1 草稿按需迁移，Qt 工作区不变。48 节点大图实测历史容量约束和 40 步上限。
- Maya 2024/2025 隔离解释器各 272 项全量单测通过；Edge Chromium 实际 Web 预览通过，Web/Python 编辑入口两轮验证参数、连线、撤销、重做和刷新后恢复，12 项作者服务专项测试通过。0.1.30-dev 的两条 GitHub CI 均通过。未修改原生 EXE、UI Kit 或用户工作区；本轮未运行真实 DCC 任务。

## Unreleased · 独立工作台只读宿主连接（0.1.25-dev）

- 纯本机协议测试：长度/类型/未知操作/重复 JSON 及请求拒绝、挑战认证与篡改拒绝、旧会话失效、非主线程读取拒绝、超时后恢复、选择数量上限、断线与桥接生命周期保护。独立连接登记支持同时配对两个宿主；不自动执行任何操作。
- 独立普通 Python 客户端分别同时配对 Maya 2024 + Blender 5.0、Maya 2025 + Blender 5.2 的真实独立 SDK 进程；准确读取未保存场景、同名/新建场景身份、选择与小数帧、30fps 及播放范围，关闭后返回断开，前后原场景上下文未改动。使用原生主线程测试泵，非生产 GUI；交互窗口 Maya idle/Blender timer 接入待用户实机验收。两版 Blender 原生面板注册/卸载清理、背景显式启动拒绝通过。
- Qt5/Qt6 独立客户端面板三轮：多宿主配对、刷新、凭据输入清除、断线清除旧状态、客户端断开；既有统一窗口、热重载、复合节点、兼容连线、当前场景及模板等 9 组回归和每版 251 项全量单测通过。Blender Add-on 打包清单包含独立 bridge_panel.py；内置模块及示例摘要保持原值。
- 文件结构和命名契约明确：[架构规范](ARCHITECTURE.md)、[桥接协议](BRIDGE_PROTOCOL.md)。桥接仅只读，在线执行与 Tauri 界面仍未完成。

## Unreleased · 线上 UI Kit 缓存的热重载修正（0.1.24-dev）

- 根因：热重载将实际在线缓存版本同时与内置回退版本比较，导致启用新版缓存后一直拒绝，即使已经重启宿主。改为核对当前进程实际加载包的源版本、下一次启动的完整校验选择和路径。
- Maya 2024 / 2025 各两轮离线合成缓存 1.6.2 与实际已验证的 1.12.5 官方缓存副本（内置 1.6.1）热重载通过；原 Qt/UI Kit 对象身份不变、草稿保留。切换激活到另一版本、缓存同版本文件修改均拒绝，旧窗口不关闭；恢复原激活后可继续。
- 双 Maya 的既有热重载/运行中拒绝/同时间戳源代码更新、复合节点实拍回归及完整 244 项单测通过。未修改实际安装、在线激活文件及生产场景。

## Unreleased · 四套内置实用复合节点（0.1.23-dev）

- 固定摘要的 Maya 动画 FBX+时间报告、精确 ABC+场景报告、Hair FBX+CSV，Blender ABC+FBX 四套示例可直接拖入、修改独立实例参数、继续嵌套。原基础命令索引/46 项摘要完全不变，示例不隐式占用私有库容量或写入用户模块目录；确定性生成校验通过。
- 双 Maya Qt5/Qt6 样例真实拖入、Hair/CSV 必填控件、快速运行参数覆盖隔离、本地草稿恢复各三轮通过；每版 244 项完整单测及 17 组离屏 Qt 回归通过，MCP 可构建固定清单、展开静态缺项并保留子节点路径。新增 6 项纯核心测试覆盖索引篡改、64 个私有模块容量、重复使用、双样例进一步封装及缺失必填参数。
- Maya 2024 + Blender 5.0、Maya 2025 + Blender 5.2 各 8 项真实后台任务，共16项通过：Maya 精确 ABC/完整场景 FBX/Hair FBX 动画原生回读，CSV 1001/1002/1003 帧属性值 1/3/5，动画范围和场景报告检查，Blender 精确 ABC/FBX 双回读，源场景 SHA256 与已有输出保护通过。测试仅使用临时合成文件，不接触实际用户场景。

## Unreleased · 嵌套模块与兼容连线搜索（0.1.22-dev）

- 双 Maya Qt5/Qt6 各三轮：封装后单节点可再次拖入/嵌套，原图元复用与封装撤销、实际实例参数映射、只读子画布、逐层返回与原视图历史、编辑结构副本的新版本、浏览中关闭后恢复父工作流。新增两层实际界面截图。
- 双向拖线空白释放过滤类型、方向与宿主（含图式组合端口的递归范围），真实键盘选择、原子化建节点+连线、逆向替换、撤销、Esc 和过期起点保护通过；未选择不修改图。纯核心候选与执行参数投影有独立测试。
- 双 Maya 各 238 项完整单测、13 组离屏 Qt 回归通过；4 个 DCC 版本组合执行共 8 个真实产物并精确回读，Blender 两版本原生面板各执行 2 项，原文件 SHA256 保持不变。固定内置模块索引未变。
- 独立软件在线连接 Maya / Blender 的路线明确为 [宿主桥接架构](HOST_BRIDGE_DESIGN.md)，本版只完成设计与可复用的核心投影/端口查询，不宣称在线连接已经实现。

## Unreleased · 双向连线、无损换线与初始适配（0.1.21-dev）

- Qt5/Qt6 实际鼠标输入端与输出端双向拖线、已占用端口金色替换、错类型、重复、循环和空白取消；替换前保留旧线，释放后单步撤销/重做，其余图元复用。双端各三轮；每轮含 100 次取消/弹窗交错手势及 30 次跨方向旧图元释放。
- 复现打开模板后 viewport 晚于初次 fit 缩小造成的裁切。首次适配覆盖短暂布局变化，用户主动缩放/平移即取消延迟适配。真实工作流库打开/追加、窗口缩小、手动缩放后保持位置，双端各三轮通过。
- 每版 236 项完整单测及 10 组离屏图形回归通过，旧模块摘要、执行计划与 UI Kit 不变。只使用隔离配置和合成图，未操作用户场景。

## Unreleased · 节点属性自动应用（0.1.20-dev）

- 节点属性停止输入 250ms 后自动应用；直接切换节点、连线、复制、撤销、预检或运行时先即时校验并应用，普通表单字段不重建，保留输入焦点与光标。
- 双 Maya 自带 Qt5/Qt6 的实际键盘、节点选择、复制、撤销、时间模式、倒序/非法 JSON、关闭前即时提交、草稿重开及已保存快照隔离回归各三轮通过。连续快速输入为单步撤销；无效参数保留最后有效值，仅提示修正或恢复，有效参数不再要求点击应用。
- 每版 236 项完整单测与 11 组离屏图形回归通过，真实 Maya 当前场景及后台快速运行的 Qt 入口各两版通过。更新了真实界面截图；原内置模块/工作流摘要不变，不改变后台或当前场景执行合同。

## Unreleased · 中文节点属性与时间模式（0.1.19-dev）

- Qt5/Qt6 画布和快速运行共用时间范围控件：场景时间 null、自定义负帧、帧数与倒序提示、应用、撤销、持久草稿重开以及后台/当前场景计划均通过。宿主选项测试默认不写入、显式覆盖、需填写项、原高级 JSON 及高精度数值保留。
- Maya 2024/2025、Blender 5.0/5.2 真实合成动画 ABC 导出并回读：每宿主四种情形（后台保存时间 101–106、自定义 102–104、当前场景时间 201–204、自定义 202–203），共 16 个输出的动画范围准确，原文件 SHA256 不变。仅使用隔离合成文件，未触碰用户安装与生产工程。
- 原 46 项内置模块及 15 套模板固定摘要不变；仅调整属性呈现及前置错误提示。单帧/采样/镜头预览保留已有执行限制，不把不支持的场景时间模式标记为已实现。

## Unreleased · 画布编辑与增量性能（0.1.18-dev）

- Maya 2024 Qt5、Maya 2025 Qt6 离屏真实鼠标和键盘事件：新增、内部连线复制、参数应用、连线删除、一次拖动单步撤销/重做、历史分支截断、切换文档清空历史、未应用 JSON 保持正确节点，以及增删节点/连线的旧图元身份复用均通过。
- 50 节点 / 70 连线的 7 次等价场景更新，增量更新 vs 整图重建中位数：Qt5 3.09 vs 39.47ms；Qt6 4.54 vs 55.45ms（包含离屏 Qt 事件处理，不含业务预检和保存，不代表实际 Maya 主窗口 FPS）。
- 画布历史仅在当前编辑器会话内保存，最大 40 步，不是 DCC 场景撤销，也不会撤销已发布文件、模块安装或执行任务。未改动 UI Kit、用户场景与配置。

## Unreleased · 工作区图标与对象变换采样（0.1.16-dev）

- 工作区节点、资源卡片、搜索及工具栏共享 24 单位原创圆角线性图标；主题色、DCC 色、主按钮反差和禁用状态分离，Qt 图标缓存支持 1x/2x。三主题离屏实拍核对，README 的画布截图已更新。未改动 UI Kit。
- 双 Maya 2024/2025 各 236 项单测，七组 Qt 回归通过（图标、窄/高窗口、模块卡片、画布拖拽、工作流库、热重载、双执行模式）；48 节点 60 连线 120 次拖动的离屏 p95 分别约 2.87ms / 3.47ms，不等同实际 Maya 主窗口帧率。
- 新命令在 Maya 2024/2025 和 Blender 5.0/5.2 合成场景验证当前场景与独立文件读取：三帧局部位移 1/2/3、父节点位移 10 或未保存的 20，世界矩阵分别 11/12/13 与 21/22/23；原文件 SHA256 保持、当前时间与选择恢复。46 项内置模块、15 套工作流固定摘要通过；大于 20,000 对象帧、缺失时间与选择、混合格式拒绝。

## Unreleased · 当前场景精确 ABC（0.1.15-dev）

- Maya 2024/2025、Blender 5.0/5.2 合成场景：未保存模型直接导出 ABC，重导入后核对 12、15 帧的位移，排除未选中的场景模型及子模型，源文件 SHA256 不变，当前选择、时间和播放范围恢复。
- 双 Maya 各 235 项单测；真实 Qt5/Qt6 画布运行当前 ABC、快速运行 OBJ、后台精确 ABC 回读回归均通过。Blender 通过原生侧栏预检与运行，未测试真实生产大文件。
- 当前场景不支持预热、引用替换等高级选项及 ZIP，不支持实例化 Maya 几何、空间估算或中途取消；长任务仍推荐后台队列。未改动用户安装、配置、场景及 UI Kit。

## Unreleased · 独立预检修复（0.1.10-dev）

- 0.1.9-dev CI 的无宿主 Windows Qt 测试暴露静态预检被执行程序检查阻塞。拆分验证：可返回静态计划并提醒宿主配置，实际运行前严查宿主路径。新增显式无效执行程序的 Qt 回归，旧已保存工作流开关与真实运行保护保持。

## Unreleased · 快速运行闭环与画布优先（0.1.9-dev）

- 实际用户反馈：本地草稿源场景和输出位置未填、无已保存快照，旧快速运行内置项禁用，执行程序已配置。新快速运行允许直接加载只读内置工作流，填写本次参数后执行；已保存工作流使用独立覆盖副本，并在执行前复查快照摘要。
- Windows Maya2024/2025 原生后台子进程：每套通过真实 Qt 快速运行按钮启动内置 FBX、已保存快照覆盖输出名、画布顶部运行共三个任务；实际产物存在、源场景 SHA256 和保存快照摘要不变，空路径、输出冲突均阻止运行并显示明确提示。测试 tests/quick_run_native_smoke.py；未使用用户生产场景。
- 双 Maya 各 223 项单测、13 组隔离 Qt UI 回归通过；真实双击画布空白搜索、节点属性按需展开、资源折叠、顶部运行、窗口缩放与同进程热重载。48节点/60连线本轮更大画布节点拖动 p95 Qt5 3.80ms、Qt6 5.10ms（非真实 Maya 主窗口帧率）。
- 参考 ComfyUI 官方文档的画布优先和快捷节点搜索，保留 Studio 独立模块、版本、工作流与宿主适配。未修改 UI Kit。本次运行参数不自动写回用户保存库，原有预检、源保护、输出冲突和回执边界不变。


## Unreleased · 工作流库、统一弹窗与画布性能（0.1.8-dev）

- 双 Maya 所带 Qt5/Qt6：各 222 项单测及 12 组隔离 UI 回归通过。实际左侧工作流库操作验证内置/已保存分类、打开、追加、取消替换、确认替换及快速运行；追加副本 ID 重映射、旧坐标/边及保存快照均不变。内置资源 6 份按 DCC / ID / version 独立 JSON，目录摘要与 manifest/graph 摘要逐层核对，篡改拒绝。
- 使用 Studio 自己的主题中文确认/信息弹窗，替换原生 QMessageBox 调用（系统文件选择器保持原生）；快照中取消、确认和关闭可见且原有安全确认保留，不修改 UI Kit。用户实际 Maya 主窗口外观仍待验收。
- 48 节点、60 连线，120 次中键平移和 120 次真实鼠标节点拖动，离屏 Qt dispatch + viewport repaint + event processing；同机原 0.1.7-dev p95：Qt5 拖动 8.69ms / 平移 7.68ms、Qt6 拖动 7.81ms / 平移 6.44ms；0.1.8-dev 最后三轮 Qt5 拖动 2.33–3.04ms / 平移 2.27–3.47ms、Qt6 拖动 3.48–4.43ms / 平移 2.76–3.57ms。不是生产 Maya 真实帧率；实机拖动仍待复验。复现工具 tests/canvas_performance_probe.py。
- 节点拖动 650ms 暂停草稿自动写入，释放后恢复；只更新相邻连线，避免拖动途中的端口查找、重复背景/文字绘制。原始源场景和用户配置未触碰。


## Unreleased · 内置示例与通用 FBX（0.1.7-dev）

- Maya2024/2025 自带 Qt 双端各 220 项单测通过，9 组离屏 UI 回归，包括图形手势、菜单箭头、版本显示、模板筛选、热重载、几何缩放及三个工作层。示例不自动写入保存库，未填参数预检拒绝。
- 六个 DCC 模板全数通过编译预检（提供合成输入时），37 个内置清单摘要验证通过，已有锁定模块摘要不变。
- 双 Maya 实际合成场景：全量 FBX 后再次导入，确认两模型、NTSC 1001–1003 帧和位移值 1/3/5；同一示例的指定相机 PNG ZIP 有三张不同且解码验证的图像，源文件 SHA256 始终不变。此次新模板的 Blender 执行路径仅做编译预检，未运行原生 Blender。
- 本地源文件与运行时均为隔离副本；交互式 Maya 主窗口的真实视觉验收仍待用户确认，不改 UI Kit 源码。


## Unreleased · 画布视觉与手势（0.1.6-dev）

- 两套实际 Maya 自带 Qt（2024/PySide2、2025/PySide6）离屏：215 项单测各通过；图形对象生命周期、真实拖放/连线、组合模块、垂直几何与热重载回归通过。
- 画布单独回归：每套 Qt 20 次中键平移、100 次取消与下拉交替手势，匹配/错类型/已占用拒绝、鼠标滚轮锚点、三主题绘制，均检查原节点坐标与连接不被导航改写。
- 用户新增 QListView.paintEvent(QGraphicsSceneMouseEvent) 堆栈指向 UI Kit 1.6.1 的 liquid.py:528。端口拖线已迁移至 QGraphicsView 的原生鼠标事件入口，未修改 vendored Kit 或屏蔽异常；同进程热重载前后各 8 次下拉显示、点击画布、拖线、重新显示的隔离 Qt 回归无异常。原始 Maya 主窗口事件错配未能独立重现，尚不能认定已修复；真实宿主仍需验收。


## Unreleased · 垂直窗口与连线生命周期

- 已确认用户源码 v0.1.4-dev；日志所示 QGraphicsPathItem 已删除异常，在旧 Qt5 合成删除场景三次复现。新版本采用值类型路径绘制，双 Qt 各 120 次移动、真实鼠标点击/拖线、15 次旧端口释放、Escape/隐藏/清除通过。
- 双 Qt 纵向压力：1095×1254 尺寸逐步缩至 600/500/440，模块列表和属性区高内容仍通过滚动到达，底部执行和属性应用保持可用；窗口超高守卫与恢复大小入口验证通过。双 Qt 各 100%/125%/150% 隐藏原生窗口缩放移动通过。
- 实际可见用户 Maya 标题栏拖动的完整触发顺序仍待实机确认，可通过工具菜单复制窗口诊断。
- 双 Maya 各 215 项单测；原图式、模块封装、快速运行和开发热重载等 Qt 回归通过。

## Unreleased · Maya 开发者重载

- 双 Maya Qt5/Qt6 隔离窗口验证：执行中拒绝重载，关闭后释放旧 Qt 窗口，同进程重新导入核心并恢复草稿，UI Kit 实例保持不变；切换目录、Kit 变化时失败保护。同进程模拟修订号文件更新、保留旧字节码时间戳与长度后，仍重新导入新代码；生产 Maya 主窗口拖拽重载待实机验证。

## Unreleased · 三层编排与移动尺寸

- Windows Maya2024/2025 各 215 项单测及 11 个隔离 Qt 脚本通过；包括已保存工作流并发核对、模块工坊、真实节点连接、快速运行预检和草稿恢复。
- 双 Maya 实际子进程：将基础命令封装成场景预处理和资产导出两个模块，连接四类端口，保存工作流、从运行库执行，ABC/CSV 两份产物核对成功，源场景 SHA 不变；重复运行时识别输出冲突。
- 真实隐蔽 Win32 窗口移动测试：双 Qt 各 100%/125%/150% 模拟均匀缩放，稳定移动、长状态与隐藏页面压力验证；实际可见 Maya 标题栏及混合 DPI 显示器尚待实机。详见 [尺寸回归](WINDOW_GEOMETRY.md)。
- 不修改用户正式安装、配置或场景。

## Unreleased · 单窗口与纯色主题

- Maya2024/2025，双 Qt 各 213 项单测通过；各 9 个实际 Qt 脚本通过，包括原生入口单例、三主题切换、节点/顺序草稿独立保存、日志、拖放、模块中心、引用选择与批量队列。
- 新单窗口 960×680 与 800×580 合成布局验证通过；真实生产 Maya 主窗口尚待用户视觉确认。
- 内置 UI Kit 1.6.1 使用独立 Release ZIP 的包内容（不修改安装中的配置）。

## Unreleased · 运行时目录规范化

- Windows Maya 2024 / Maya 2025：各 212 项单测通过。Qt5 / Qt6 隔离宿主窗口、模块中心、精确选择、队列拖放和持久化验证通过。
- Maya 2024 + Blender 5.2、Maya 2025 + Blender 5.0：实际 Qt 队列各六项导出，暂停、回执恢复、取消、源文件摘要保护通过；Blender 原生批处理各四项实际任务。
- 两版 Maya：合成 MA/MB 场景引用替换、精确 ABC 回读和帧时间验证通过。
- 两套 DCC 组合：后台相机预览 ZIP、移动帧回读、帧率与 MP4 验证通过；不是交互式真实视口拍屏。
- 内置 36 项模块清单及索引摘要不变；旧开发快照产生的队列、流程和模块数据在隔离副本中验证未被改写。开发阶段不承诺旧 CLI 或 Add-on 兼容。
- 当前 Add-on ZIP 构建与完整性检查通过。生产主窗口、真实绑定、生产网络盘及超大文件负载仍待实测。

# 验证记录 · v1.10.0

> Historical validation / candidate record. The old standalone ABC UI, single-job Qt editor and old launch/installer files were later removed; see [current architecture](ARCHITECTURE.md) and [migration](STRUCTURE_MIGRATION.md). Historical commands refer to their original release, not the current tree.


测试源为新建合成场景和临时目录，不访问实际项目资产、生产 Maya 主窗口或个人配置。

## 已验证

| 场景 | 环境 | 结果 |
| --- | --- | --- |
| 全部导出/配置/队列/安装/更新与通用契约 | Windows Maya2024 mayapy（Python 3.10.8 / PySide2 5.15） | 221 项 × 3 轮通过 |
| 同一套回归 | Windows Maya2025 mayapy（Python 3.11.4 / PySide6 6.5） | 221 项 × 3 轮通过 |
| 原 Maya Qt 界面布局、窄屏 8 页、精确选择持久化、拖拽队列、工具架与回调 | 两套真实 Qt，offscreen | 通过 |
| UI Kit 内置 1.5.4、REST/备用清单、下载、验证、激活、重启、损坏回退、内置回退和配置哨兵 | 两套真实 Qt，受控 HTTP | 通过 |
| 原 Maya 精确 Alembic 选择、CSV 前后台、引用替换与源 SHA | Maya2024/2025 独立 mayapy | 通过 |
| 新通用 Maya CLI：独立 mayapy 子进程，ABC/Hair FBX/CSV/ZIP，文件回读 | Maya2024/2025 | 通过；ABC 仅指定模型，CSV 1001–1003 逐帧值，Hair FBX 含指定关键帧范围，ZIP 完整，源文件摘要不变 |
| 新通用 Blender CLI：独立 Blender 子进程，ABC/FBX/ZIP，文件回读 | Blender 5.0.0、5.2.0 LTS | 通过；父节点位移 10，目标世界位移 101–103 帧为 [11, 14]，同父非选兄弟 mesh 不进入结果，ZIP 完整、源 SHA 不变、重名拒绝、缺失目标不输出 |
| 无 DCC/Qt 的任务契约、扩展适配器、无覆盖及发布冲突/不支持硬链接失败保护 | 普通 Python | 8 项通过 |

Blender FBX 导入器默认带 1 帧偏移。测试显式 `anim_offset=0.0` 回读源时间轴，避免将导入器偏移误当成导出错误；两版 Blender 均通过非零起始帧回读。

内置 UI Kit 是公开 v1.5.4 正式 ZIP，提交 `a1720f5e7149b289f72762ac41c06e07e52465a4`，SHA256 `9efe4a61443fe569b67d2011145ea1bd7489ff6758c90d35bb1532af08d00d0d`。下载后通过原工作台更新器的双 Qt 清单规则与包接口/摘要检查，未修改 vendored 内容。

## 复现

普通 Python：`python -m unittest discover -s tests -p test_runtime.py`。

使用独立 mayapy，设置隔离的 MAYA_APP_DIR 与 QT_QPA_PLATFORM=offscreen，在项目目录运行：

```bash
mayapy -m unittest discover -s tests -p "test_*.py"
mayapy tests/qt_layout_smoke.py
mayapy tests/qt_adapter_smoke.py
mayapy tests/qt_queue_drop_smoke.py
mayapy tests/qt_style_smoke.py
mayapy tests/ui_wiring_smoke.py
mayapy tests/kit_update_qt_smoke.py
mayapy tests/maya_abc_selection_smoke.py
mayapy tests/maya_csv_smoke.py
mayapy tests/maya_reference_swap_smoke.py
mayapy tests/maya_runtime_smoke.py
```

另设置 `ABC_TEST_FALLBACK=1` 重跑 kit_update_qt_smoke，验证备用清单路径。

```bash
blender --background --factory-startup --disable-autoexec --python-exit-code 17 --python tests/blender_runtime_smoke.py
```

## 尚未验证

- 生产 Maya docked 窗口、真实绑定与 40GB 级输出压力测试。
- 真实网络盘是否支持硬链接；通用任务必须在支持独占硬链接的输出文件系统工作，不支持时明确拒绝。原 Maya 工作台行为未改。
- macOS/Linux 原生 Maya、Blender 实际宿主运行及其他版本（跨平台契约 CI 独立运行，首次远端 CI 状态待观察）。
- Blender 复杂骨架/毛发/粒子与生产资产；当前已验证普通 mesh 动画的 ABC/FBX 和层级位置。
- Blender 原生界面、跨宿主队列/进度/断点与通用引用替换尚未实现；不能将 Maya 原界面能力等同于所有宿主能力。

## 0.1.63-dev 候选性能对照（未采用）

在 0.1.62-dev 核心与相同官方 Web Kit 1.19.1 上，单独试验 camera transform 从 App 响应式模板剥离：
post-flush 的 DOM 共享 transform 与固定 readPan getter，保留图逻辑和端点坐标。实际 Chromium 158，
100 节点/150 边、1600×1000、B 默认队列，旧/候选独占顺序 O1/N1/N2/O2/O3/N3，全部 6 轮
交互/15 次原子替换/独立四步撤销重做正确，最差端点误差小于 0.00004px。候选浏览器 camera、connection、
keyboard、group、annotation、三主题 toolbar、preview 功能均通过；但 **性能未达标，不合入 UI 候选**。

[六轮原始对照数据](benchmarks/large-canvas-0.1.63-pan-render-rejected.json)：
平移中位 P95 33.4→50ms，平移 renderer TaskDuration 中位 1000.83→1127.88ms，
所有六种交互 renderer TaskDuration 和的中位 4721.50→5963.41ms（+26.3%），积压解锁后中位
1094.10→1401.43ms。全交互严格 ≤16.7ms 旧/新皆 0/3。运行环境抖动较大，候选也使非平移手势变慢；
不能将此单次对照解释为某一 JS 机制的因果结论。保留原 .62 UI 逻辑，不通过隐藏节点或禁用效果追求虚假改善。

另取真实 CDP trace 各 1 次，共 167,541 / 171,738 events，实际功能断言全部通过。启用追踪有开销，
不与上述未追踪数据混为一谈。[追踪汇总](benchmarks/large-canvas-0.1.63-paint-trace.json)：
旧版平移区间主线程 eventDispatch/FunctionCall 类别 union 40.0ms、style/layout 24.617ms、
paint/prepaint 52.748ms、composite/layerize/commit 539.769ms；多个栅格 worker 并行各自
约 152–177ms。不同类别可嵌套重叠，不能相加作为 CPU 时间，RunTask 未捕获。候选平移 composite
469.514ms 但真实交互未更快。下一阶段优先实际图层/栅格失效分析，而非继续盲目拆响应式状态。
复验：在 synthetic benchmark 设置 `STUDIO_BENCH_TRACE=/tmp/canvas-trace.json`；
`python tools/summarize_canvas_trace.py /tmp/canvas-trace.json`。诊断原始 trace 不入仓库。

### 0.1.63-dev 冻结集成验收

- 实际 0.1.62 Windows native CI [52771801851](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52771801851)
  3/3 成功；contracts [52771801877](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52771801877)
  7/7 成功（原失败 Windows2022 Python3.8 authoring 264 项，9 skip，0 failure/error）；
  普通 Web [52771801813](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52771801813)
  成功，独立 unsigned 手动 job 正常跳过。原始 Windows 审核 ZIP、旧固定 ZIP 和独立历史依赖清单
  已分别核对，详见 [发行门禁](NATIVE_DISTRIBUTION_GATE.md)。
- 冻结 0.1.63 全量 Python 3.12：实际 546 项运行、545 pass、1 Windows 专项 skip、0 failure/error（342.553s，
  真实 Blender 4.3.2 隔离合成场景）。其中新增 native-close 5 组真实隔离 HTTP/admission/graph checkpoint，
  无生产 HTTP/IPC/窗口暴露；新增 3 组来源补充、2 组 trace 摘要合成测试。
- 冻结 Web 实际 Chromium 158 / Node 合同共 21 入口全部成功：camera-motion、canvas-frame、camera、connection、
  annotation、group、keyboard、gesture-toolbar 三主题、B/C queue 合同、native-close-barrier 纯控制器、
  C 与 B 实际 authoring、kit-identity、preview、native-project-dom-fallback、native-resource-protocol、
  signed-resource、普通与 native resource-manager、native-project sidecar。纯 controller/actor/确定性输入测试
  不冒称 Windows 窗口实机关闭。生产 App/Rust/固定 EXE 未改变；本轮未重新编译 Rust 或替换固定壳。
- 实际官方锁定 Kit 1.19.1 完整 build、snapshot 0.1.63-dev，dist JS `index-DKKczXWX.js` /
  CSS `index-DYfprLJG.css`（CSS 与 .62 一致）；普通完整 6 文件 ZIP 128,722B（SHA256
  `47027b4544b9a1ba63737c25cfe751e253fd41ec559147b21bfc5d2ef2de3e11`）。46 内置模块及4 bundled
  composite 摘要核对通过。固定壳0.1.51 PE SHA不变，普通源码版本递增，不创建 tag/release。
- 独立终审抓到新增 Node CI 工作目录遗漏，已修复并重新解析/逐条核对 cwd；诊断和许可合成测试也明确加入 CI。
  无剩余阻塞提交问题。**原生 CloseRequested 尚未接入、正式发行者尚未启用、签名资源正式分发仍待授权和审核。**
  新 .63 Windows CI 需推送后独立复验；不能把 .62 CI 结果称为 .63 的实机验收。
