# 原生壳更新与退出生命周期（实施路线，尚未交付）

## 0.1.61-dev 真实 DOM 启动失败的回退源码

0.1.60 实际 Windows [52761113734](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52761113734)
两原生任务、独立 P3 持续验签 manager 和签名/坏签 WebView2 门禁均通过。0.1.61 新增一次受限重试：
已签候选 HTTP ready 而实际 DOM 未确认时，隐藏候选按独立状态机 retire，销毁并确认旧 WebView、回收自有
子进程（确认实际退出）后，才允许启用新 nonce/不同环回端口的 `project-only` P3 hello，publisherKey=null。
回退只认 `project_requested`、无签名资源/验签或 manager capability，pending 和草稿不改；未能确认销毁/回收、
再次失败或不属于已验签候选时不再重试，使用明确离线保底。旧或迟到 marker 不确认新窗口，ready 后服务断开
仍保留当前页面，不自动销毁或重启。真实 Windows CI 加入全签名、HTTP有效却不挂载DOM的隔离 fixture，要求首次
退出路径为实际 DOM timeout，随后真实普通项目 DOM ready、pending/draft SHA 不变。实际 Chromium 与隔离 Python
子进程项目重试另行验证。真实 Windows [52766409972](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52766409972) 普通与独立签名 DOM 故障回退均通过。正式公钥与资源发布未启用，固定 EXE 不换，非热切换。

## 0.1.60-dev 持续验签源码切片

新源壳使用 protocol3：启动声明与旧 protocol2 相同的严格形状，并在真实 ready 后由
专有父端 broker 保留固定编译发行者的验签功能；同 session nonce/唯一ID/原始 manifest
SHA、128 KiB清单、有界管道、原64字节签名，启动最多8次、每会话总4096次。合法拒签
仅拒绝该候选；错误回复、身份、帧、超时或断开为终止错误；无任意 IPC、命令、路径或 URL。
Python 保留 `-I -S -B`、单读取所有者及串行交换；明确 verifier 贯穿固定官方索引、下载、
暂存、准备、待选与复验。不回退其它验签器。仅新协议+固定 issuer 的 authoring-only
会话由可信服务注入双资源管理能力标记；旧 protocol1/2、未配置 issuer/普通模式不显示安装。
当前只支持可信检查、下载准备、明确下次启动；离线本地已准备目录最多扫描128、返回8，
每项签名/完整ZIP/HTML/准备树独立验证；同ID已观测异SHA冲突保持至会话结束，选择不强制覆盖
损坏待选记录。运行中断保留已加载 WebView，停止自有 sidecar，不自动销毁未确认投影。
真正资源热切换、原生关闭持久屏障、正式发行者与线上资源仍未交付；固定EXE仍0.1.51。

## 0.1.59-dev Windows 签名启动回归修订

0.1.58 的实际 Windows CI [52751567529](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52751567529)
普通无公钥新壳编译、嵌入 WebView2 与实际项目首启/重启通过；独立签名 fixture
同样编译成功，但 signed smoke 退出码 4（原来多个失败阶段共用），未验收。
Rust Windows canonicalize 产生的本地 `\\?\D:\...` 路径可能保留到 Python 可信
checkout，通用缓存严禁 UNC/device namespace，因而签名路径被拒。修订仅对原生
可信 checkout 的本地驱动器别名做转换，且须 samefile 同一物理目录，仍以原缓存
完整祖先 reparse/link 验证，不改变普通缓存或 UNC/device 的拒绝规则。
新增真实 Windows verbatim 子进程回归、fixture 编译发行公钥的 Rust/Python 私有
pipe 正签/坏签独立验收，再跑真实 WebView2；以 4/5/6/7/8 分别标记握手、资源
状态、窗口建立、子进程退出、DOM 超时，不输出原始路径、token 或密钥。
0.1.59 实际 Windows [52754828254](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52754828254) 普通及隔离签名两任务全部通过，实际正签和坏签回退已闭合。
固定 EXE 不变化，生产发行仍禁用。

## 0.1.58-dev 源码切片状态

此版本新增 Rust `zgy-native-protocol` 私有验签库（固定 Ed25519-dalek 锁）及真实
Python protocol 2 startup 集成；父端绑定随机 nonce、原 bytes/SHA256、唯一 requestId、
固定编译发行公钥以及签名声明的资源/core/API/Kit 精确身份。Python 保留
`-I -S -B`，通过受信私有父端验签，独立检查原始完整包、文件路径、HTML与资源；
已签资源 startup HTTP 就绪失败回原项目，坏签名或无公钥也不用其他 verifier。
源级原生 DOM readiness 探针核对资源/核心/Kit/manifest/API 和实际已连接图。
新的源码壳版本为 0.1.58-dev，仓库固定已交付 EXE 仍是 0.1.51-dev，不换 binary、
不更改 BUILD_INFO；本轮未配置生产发行公钥（编译常量为空，测试公钥仅隔离测试）。

这只是启动切片：ready 后没有持续验签/命令接口，实际已选资源 DOM 启动失败仍使用
原有明确离线保底（尚未实现安全重新启动原项目窗口）；真正原生热切换、签名生产通道、
可信 native 下载管理和 CloseRequested 持久关闭皆待后续。Windows CI 对源码候选
做真实编译和无公钥 WebView2 验收之前，不能宣称新壳已可用。真实签名 Windows
WebView2 的测试也必须采用单独临时签名 fixture，绝不将 fixture key/EXE 当发布包。

## 现有边界

固定原生 EXE 0.1.51-dev 已经能从可信 checkout 启动固定项目解释器，使用
`-I -S -B tools/studio_native_authoring.py`。Rust `project.rs` 只认固定相对
路径、随机 nonce、私有 stdin/stdout、协议 1、准确 Python core 版本和环回端口。
`desktop_sidecar.py` 启动 authoring-only HTTP，并验证实际首页 product/core 标记；
原生 `initialization_script` 再检查真实 DOM（品牌版本、编辑状态、工作区等），
通过一次性导航确认。项目 WebView 无 Tauri 本机权限，禁止外部导航和新窗口。

这个壳可以继续消费与当前核心匹配的项目源码及 dist；普通 Web/Core 修改仍无需重建。
源码中的 `launch_verified_web_studio.py` 与 `stage_verified_web_resource.py` 是另一条
显式、可信本机部署入口，当前仅有签名候选准备和新会话 HTTP readiness，不代表 EXE
已经接入它。它们不应被混入旧原生 handshake；`-S` 下普通 site-packages 中的
cryptography 通常不可见，这是安全隔离的正确结果，而不是需要解除的限制。
此外，当前原生窗口 `Destroyed` 才退出、stdin EOF 后约两秒强制回收子进程；
这不能保证新的 FIFO 中未持久化意图安全退出。

## 一次性壳迁移（推荐）

**保留 Python 隔离；由 Rust 壳提供固定 Ed25519 验签能力。**

1. 新 Rust 版本在 Cargo.lock 中钉住审阅过的 Ed25519 实现及依赖，内置维护者批准的
   独立发行公钥/发行者 ID，默认无正式公钥时关闭正式更新。私钥只在发布者的签名
   环境，不上传仓库或客户端；密钥轮换/吊销须独立审阅和验证，不接受网页、GitHub
   元数据、本机工作流文件提供新公钥。
2. 保持固定 checkout、固定解释器、`-I -S -B`、禁止任意程序/路径/命令。将私有协议
   升至版本 2；增加唯一类型的 `verify-resource-manifest` 帧，传入受限原始 manifest
   字节与 64 字节签名、session nonce/请求 ID。只允许固定发行者公钥；原始 manifest
   上限 128 KiB，编码后帧独立有界，非法字段/重复/超时/多余帧拒绝。
   Rust 返回固定结构的确认/拒绝（绑定请求 ID、nonce、原始字节 SHA256）；不输出密钥、
   不取任意路径、不联网、不执行命令。保留严格的小型 hello/ready 帧及序号约束。
3. Python 侧将 manifest 验签由固定可信私有协议代理提供；不把 `sys.path` 指向
   site-packages、环境变量或任意 wheel，不动态导入下载代码。它必须在同一已确认的
   manifest bytes 上继续完成 canonical JSON、schema2、exact core/native API、
   resource ID、Kit version/commit、归档大小、每个文件 SHA、路径/HTML 身份验证，
   再从已认证 ZIP 建立不可变资源字节映射。仅验证成功响应不能替代数据完整性核验。
   常规非原生可信 launcher 可继续使用它的受审 cryptography 依赖；不能静默降级。
4. 若需要轮换密钥，优先采用维护者批准的新版壳或正式受现有固定根签名的轮换记录，
   单独制定回滚/撤销和固定 issuer 的验证规则；不可临时信任网页输入的公钥。
   不直接在旧壳上添加任意 DLL 搜索目录或临时放宽 site.py。

替代路线为由发行方构建、固定路径、完整摘要校验、与每个支持的 Windows Python ABI
匹配的验签专用依赖包，再显式加载这一个可信位置；其二进制、版本与依赖面需审阅。
不能安装任意在线 pip 包后用普通 import、不能移除 `-I/-S`。Rust 代理避免频繁
处理不同 Python ABI/环境，也不要求每次资源更新重建壳。

## 完整资源发布与原生握手

维护者恢复正式发布后，仅由固定官方 `zgy-team/Zgy_Workflow_Studio` HTTPS 发布完整
独立 Web 资源（schema2 manifest、签名、ZIP）；UI Kit 上游 tgz/Qt ZIP 仍只是构建依赖。
旧 schema1 仅原 product/core 精确匹配，不转成任意跨 core 兼容。独立 web-N 可以在
同一准确核心版本内更换 Kit 版本。正式资源的选择与下载由可信本机代理做固定版本
请求、有界传输、签名、完整摘要校验；网页只提交固定身份，不能给 URL、文件路径、公钥
或代码。所有候选继续独立存入专用缓存，不修改 workspace、队列、用户模块或原生 EXE。

协议 2 ready 帧和实际 DOM 共同核对：
- 由壳生成的随机 nonce、明确协议、准确 core/product、固定 native API；
- 当前资源版本、manifest SHA、实际 Kit version/commit；
- 当前资源出处：项目 dist、已校验签名候选、显式旧资源回退；字段及状态互相校验；
- 仅 127.0.0.1 由父进程自行构造 URL；私有 pipe 不接收 URL；源码仍须由可信用户维护。
- Python 实际 HTTP 首页核对真实 session、上述静态签名身份与运行态元数据（禁止重复、
  候选伪造的 session/host/实际运行状态），并保留 authoring-only 及固定 CSP。
  原生壳实际 WebView2 需证明页面挂载成功、看到准确身份、完成初始工作区
  authoring load/含真实节点的 smoke，而非只监听端口或读取 meta。
- 每代窗口使用不同随机 readiness marker；旧窗口/旧端口/重复、跨 origin 或意外
  导航上的 marker 均拒绝。不可把 nonce 当成能执行任意 Tauri IPC 的权限。

## 切换及故障回退

第一原生切片建议只支持受控资源切换（同 core 的新、本地已准备资源）；下载/浏览
发布列表已独立，但未批准发行签名服务与生产公钥时按钮仅显示状态，不允许激活。
必须把「待选」「验证」「临时试载」「就绪并确认」「回退」记录分离；pending 指针本身
永远不证明窗口加载成功。当前编辑窗口完成位置 FIFO 屏障，未确认手势已纳入可信
恢复日志（下一节），再允许切换，否则保留编辑窗口不切换。

先保持原有已确认资源和可用编辑窗口，冻结其变更权限，而非直接销毁旧窗。以独立受控
loopback 会话/窗口试载候选，候选处于只读 readiness 阶段，禁止图写入和执行，
不同时运行两个可写编辑窗口。确认候选真实 DOM 成功及完整身份后，由可信本机端
一次性确认运行资源身份，才开放新窗口写入、退出旧会话。或实现同一 sidecar 内
双资源映射（每代 URL/token/权限分离）达到等价条件；不能把未核验文件路径直接
指向现有 authoring token。原未变用户数据仍由正式 graph CAS 管理，不复制/覆盖。
候选超时、缺资源、错误身份/动态异常则撤回候选，恢复原窗口及权限，不修改活动身份；
旧资源不可用时明确按已核验项目 dist、最后内置离线预览回退，不能假装启用新版。
已运行 DCC 作业仍不属于本切片，不宣称服务切换可无损续接 DCC。

## 原生关闭、恢复与后台保存

在真正的 `WindowEvent::CloseRequested` 拦截并使用 prevent_close，而非等待 Destroyed。
仅允许一次关闭请求/nonce，重复关闭不重复写入或重放；在未退出的可信 WebView 里触发
固定的关闭屏障事件，旧页其它 edit/结构请求停止。双向反馈通过固定类型的私有
协议及一次性导航 marker，禁止任意脚本或 URL；不暴露通用 Tauri 能力。

关闭屏障必须以真实持久化事实核对：正常情况下等待有限 FIFO drain、准确收据及
权威 load；无法确认时保持未决原操作与准确基准，可信本机 journal 的所有已接受项
需要原子写入、身份及内容校验，读取确认后才标为已恢复。尚未 durable 的项不能被
「保存成功」覆盖。Native 待 C 阶段真正接入 journal 的写/回读/status，再允许
以 durable journal 的明确状态关闭；未知、损坏、冲突、权限失败不自动重放、
不改原图、不给新 base。关闭确认标记须绑定当前 window generation/nonce，
并由 sidecar 回报确认的队列/日志状态（不能仅凭 DOM 文字或 JS 声称干净）。
超时/异常提供“继续等待 / 返回工作台 / 明确仍退出”，后者告知未确认范围及最后保证点，
保留可恢复日志；不依靠 JS beforeunload 的异步请求。只有已确认关闭或用户明确
选择仍退出后才销毁窗口、关闭私有 stdin、回收自己启动的子进程。强制杀进程/
断电仍只能承诺 journal 中已 durable 的意图，不能保证所有释放手势均已落盘。

## 实施与 Windows 验收门禁

当前 0.1.51 固定 EXE 不变；上述为经过评审后的一次性新壳工程，不是已实现功能。
先在隔离源码、合成场景和临时 signer 中完成 Python 及 Rust 合同，之后真实 Windows
WebView2 CI 必须验证：

1. 保底 0.1.28 窗口、原项目模式和新协议分别真实渲染，原 -I/-S 环境无全局依赖；
   错误/缺失 key、坏 signature/manifest、过大帧、错 nonce/协议/版本、拒绝任意程序
   或路径、非法 origin、错误 Kit/资源身份；无网络正式签名资源时不误报可升级。
2. 同 core 两个独立资源（不同 Kit）通过真实 WebView2 DOM 及工作区启动确认，
   操作修改均落在原用户草稿 CAS；原生 EXE hash 在后续纯 Web 发布不再改变。
   人工破坏候选、错误首页/资源、重载超时、旧窗口迟 ACK，原窗口保留与回退可复验。
3. 真实 CloseRequested：正常清空、长 ACK、丢失 ACK、异常、显式取消关闭、多次关闭、
   退出中收到新手势、journal flush/replace 故障、强制杀进程重启。逐个核对磁盘
   graph/history、原意图、恢复日志状态及没有重复位移；不同 workspace 不交叉。
4. 真实 Windows artifact 校验来源提交/树、PE GUI、版本、SHA 与 CI 日志后才替换
   固定路径。新壳版本独立于 Web/resource/Python 修订，随后普通前端资源发布不重建。
   无真实 Windows 证据时明确标记未验收。
