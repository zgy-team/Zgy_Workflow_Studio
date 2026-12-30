# Web 资源独立更新契约

批准路线：Tauri 原生 EXE 内置可离线运行的保底界面；Web 资源单独构建和版本化。Python 执行核心、工作流草稿、模块库、队列及应用更新互相独立。

## 发布单元

`tools/build_web_release.py --output <目录>` 生成完整前端 ZIP、JSON 清单、清单 SHA-256。包括独立的 frontend version、UI Kit version、native API、源提交、ZIP 大小/摘要及每个文件的大小/摘要。Web Kit 的单独 Vue 包是构建依赖，不能作为运行期替换包。开发阶段仅生成 CI artifact，不创建 Tag 或 Release。

清单 SHA-256 必须从可信独立渠道取得；正式更新须通过签名清单和固定公钥验证；当前已具备下述离线候选验证与暂存切片。校验 ZIP 与清单之间的一致性不等于证明发布者身份。禁止仅凭任意 URL 或用户手填摘要自动执行新 JS。

## 已实现：可信签名与离线候选暂存

`workflow_studio.runtime.web_candidate.stage_signed_candidate(...)` 接收原始 canonical UTF-8 清单、ZIP 与 64 字节 Ed25519 签名。调用方必须由可信部署端提供独立固定的 32 字节公钥、准确前端版本、目标 native API 与专用绝对缓存目录；没有默认生产公钥、签名服务、在线下载或浏览器路由。使用标准 `cryptography` Ed25519 后端，缺失时禁用候选暂存，绝不回退到仅哈希校验。

先验证清单原始字节的签名，再复用版本/API、大小、完整文件列表、路径与摘要验证。合格候选仅以 `manifest.json`、`manifest.sig`、`bundle.zip` 三份不可变证据存于缓存 `candidates/<version>/`；同版本重复操作核对全部文件内容，不覆盖冲突/损坏候选。暂存目录与最终目录位于同一文件系统；完整写入后原子重命名，不解压或执行资源，不更改活动版本、原生 EXE、草稿、模块库、队列。后续激活之前仍须重新验证缓存；本地同用户越权写入不属于该缓存的安全边界。当前只用临时合成密钥完成开发验证。

## 已实现：离线候选重验与资源准备

`workflow_studio.runtime.web_candidate.prepare_signed_candidate(...)` 重新读取固定专用缓存中的三份候选证据，独立重验固定公钥、准确版本、native API、清单及 ZIP。只将清单中验证过的资源写入临时目录，再原子发布在 `prepared/<version>/<manifest_sha256>/`，返回该目录；同版不同摘要、缺失、额外文件、链接或内容变更拒绝，不覆盖已准备目录。读取和发布仅限可信调用方专用本地缓存。写一次的语义不是 OS 只读权限或断电持久化保证；实际加载前仍需重新验证。没有联网、更新指针切换、激活或资源执行，不修改工作流配置或原生壳。

## 已实现：本地已准备版本的待选记录

`workflow_studio.runtime.web_selection.select_prepared_version(...)` 只接受已有准备目录的准确前端版本、清单 SHA-256、固定受信公钥与 native API。重新验证签名、原始候选清单和 ZIP 以及已准备的完整资源树，验证已有待选记录后在专用缓存 `selection/pending.json` 原子写入严格 schema 1 的纯数据记录。相同选择幂等；选择其他已验证版本可替换记录；读取 `read_selected_version(...)` 仍重验完整证据，仅不存在记录时返回 None，错误显式失败。写入失败保留上一记录；合作的并发写入采用最后成功发布者语义。不提供路径、资源路由、自动降级或已启用声明；不承担断电持久化或同用户任意写入的防护。

这是待选偏好，不是原生激活或更新管理器。原生启动器需后续独立接入固定生产信任根、验证并确认实际加载，才可以切换活动版本。

## 已实现：严格待选状态投影

`workflow_studio.runtime.web_update_status.inspect_selected_update(...)` 仅由可信本机启动者提供固定公钥、缓存、准确核心版本和 native API；未配置公钥不读取缓存。仅重验签名、清单、ZIP 和已准备完整树后才返回待选身份，不把本机待选误称为已启用；核心版本不同明确不兼容，证据损坏或验证不可用区分状态，不返回本机路径或原始错误。当前没有生产公钥、没有接通激活。

构建时核对固定 Kit 源提交、包版本和官方发布运行时 JS/CSS 的逐文件摘要；发布工具核对 dist 中实际构建的 Web/Kit 版本和 Kit 提交，防止旧 dist 被重新标记为新版。这是构建一致性门禁，不代替发行签名。

工作台 Web 资源现在使用固定的 UI Kit 1.18.2；更新管理只显示上游发版说明，不把组件库 tgz/Qt ZIP 当作完整应用。现阶段项目模式从完整最新源码及 dist 加载，不需要重建 0.1.51 原生壳。

## 已实现：可信本机选中快照（0.1.55-dev）

`runtime/web_resource_snapshot.py` 仅由可信本机启动者传入固定缓存、公钥、
本机 native API 和实际核心版本，重验选中身份、原签名清单、ZIP 内容以及 prepared 全树。
签名清单和 HTML 构建身份须匹配当前核心/Kit 版本；真正 Kit commit 作为受签名文件摘要
保护的 HTML 40 位身份，不能误用清单的 Studio 源码 commit。拒绝重复/额外
Studio session/host/core 等标记、head 闭合歧义、外部 script/link、未声明引用、base
与 refresh。最终从已验签 ZIP 原始 bytes 构建不可变内存映射，后续缓存修改不会改变已
冻结页面。属于信任发行者的可执行 Web 资源，不承诺对受信签名 JS 的行为作沙盒隔离。

`launch_web_studio.server_for(...,native_project=True,signed_resources=...)` 仅内部
显式可信配置可用；签名候选和原项目资源不混用，未配置/未选/不兼容/损坏时使用原项目
dist。HTTP 仍保持固定 localhost host、session/Origin 校验、现有 CSP、禁止任意路径、
未授权执行和动态代码路由。状态为本机服务诊断，尚无生产公钥、网络下载、用户可点击
的安装或正在运行的原生窗口热切换，不修改永久选择、不假称已发布签名资源。

## 已实现：独立资源编号与可信启动（0.1.56-dev）

同一个 Python 核心可以缓存多套完整前端资源，不再把产品修订号当作唯一资源 ID。
Schema 2 清单中的 `version` 是独立 `web-N` 资源版本；`core_version` 是严格对应的
产品版本，`kit_version`、`kit_commit` 与 native API、工作台源提交和完整资源摘要
独立绑定。原 schema 1 只在产品版本完全一致时读取，不可降级 schema 2 来绕过身份核对。
资源 ID 必须唯一；同一 ID 的不同内容即使签名正确也不可覆盖已存版本。

开发或受信发行者构建时显式设置 `STUDIO_WEB_RESOURCE_VERSION=web-N`，运行
`tools/build_web_studio.py`，再调用
`tools/build_web_release.py --resource-version web-N --output <目录>`；实际 Vite 生成
的资源、产品及 Kit 身份必须与打包参数一致，旧 dist 不能重新贴标签。普通项目构建不设置
该变量，保持原 EXE 项目模式及 CI 传统包。签名、暂存、准备与选择仍需受信发行者提供
固定公钥；选择 schema 2 时额外要求准确的当前核心版本。签名覆盖清单原始 bytes，
并验证所有文件，签名完整的 Web 代码属于受信发行者执行内容。

受信本机部署另有显式浏览器入口：
`<可信已安装 Python> -I launch_verified_web_studio.py`。部署者在项目根目录私有
`.studio-publisher/trust.json` 提供经过独立核验的公钥（严格 schema 1，
仅 `schema` 与 `publicKey` 两字段；canonical JSON 与64位小写十六进制），固定资源
缓存位于 `config/workflow_studio/web_resource_cache`。不允许浏览器提供公钥、缓存路径
或切换信任根，不将公钥来源或测试签名冒称正式发布者。签名库不可用、未部署、待选资源
损坏或不兼容时使用完整项目构建；`--project` 可显式本次回退，保留原待选记录与草稿。
启动器仅在本机 HTTP 就绪检查成功后打开浏览器，不把 HTTP 响应当作真实渲染成功。
更新管理器仅显示实际本机服务状态及已加载的独立资源 ID；没有虚假的在线安装按钮。

另有明确由受信本机部署者触发的准备命令：
`<可信已安装 Python> -I stage_verified_web_resource.py web-N`。仅从
`zgy-team/Zgy_Workflow_Studio/releases/download/web-N/` 取固定的
`studio-web-manifest.json`、`studio-web-manifest.sig` 和清单指定的
`studio-web-web-N.zip`；仅 HTTPS，标准证书检查，重定向限定 GitHub 官方资产域与次数，
不接受输入 URL、凭据或代理。先验证签名、canonical schema 2、资源与精确核心版本、API
和大小，成功后才读取完整 ZIP，继续逐文件验签及准备；每个资产有限额与超时检查。
只返回已准备身份和摘要，不更改 pending、不执行资源、不下载上游组件包替换当前运行代码。
独立命令 `<可信已安装 Python> -I select_verified_web_resource.py web-N <manifest SHA-256>`
允许部署者明确选择刚验证并已准备的版本：再次核对固定信任根、精确核心、摘要及完整树，
仅写待选记录；下次可信浏览器启动才读取。遇旧待选损坏不强制覆盖，保留原文件以供诊断。
当前没有生产签名公钥、正式资源 tag 或包资产，实网下载/发布尚未验收，隔离合成签名
与传输边界已验证。

原 `StartNativeStudio.cmd` 与固定 EXE 不改，不放宽原生隔离或加载任意第三方解释器。
该可信浏览器入口不是已接通原生 WebView 热切换。在配置正式发行信任根、GitHub 完整签名包、
真实下载校验及原生渲染握手之前，普通用户仍通过更新完整项目使用新版界面。

## 已实现：可信浏览器版本管理（0.1.57-dev）

只有受信本机浏览器启动器配置了经独立核对的固定发行者公钥，才会明确提供当前环回
作者会话的资源管理入口；普通项目浏览器、原生固定 EXE、执行模式及未配置公钥的启动
不开放该 API/UI。资源管理动作使用同源 Host/Origin/随机会话、严格 JSON 字段及精确 ID/
清单 SHA；不信任浏览器提交任意公钥、URL、路径或脚本。不与图写/执行入口共享动作。

用户明确点击检查，固定官方 GitHub 公开 release 列表仅作为发现提示，每个候选再独立
验签 schema2 manifest，区分核心/API 不兼容、未验证和声明兼容；不下载 ZIP、不写 cache。
缓存 60 秒，刷新失败旧结果失效；过期提示重新检查，空闲不轮询。下载准备再次验签与
锁定检查到的清单摘要，若变更则不下载 ZIP，严格大小/路径/全包摘要并原子暂存/准备；
只有已准备且本地重验的兼容资源可以显式选择“下次启动”。当前页面仍使用已加载快照，
不自动换资源；过期签名清单不能发起新下载，已准备资源可本地重验后选择。
旧 pending 若签名可验证但核心不兼容，明确显示不能启用；损坏的不强制覆盖。

受信浏览器中实际版本、已检查、已准备、待选、当前已加载身份分别显示。
更新管理器的上游 UI Kit 发布记录仍是说明，不当作可安装的工作台包。
生产发行公钥和正式网上资产均未配置：本轮用受控临时签名/网络传输 fixture 验证完整
可信 API/UI；普通固定 EXE 仍不能一键在线切换。发行者流程与手动 CI 未签名候选
参见 [独立资源发行与发现](WEB_RESOURCE_PUBLISHING.md)；[原生生命周期设计](NATIVE_UPDATE_LIFECYCLE.md)
规定后续一次性安全壳迁移、真实 DOM 握手、旧资源回退及关闭屏障，并非当前实现。

## Windows 原生启动验收修订（0.1.59-dev）

0.1.58 无公钥普通新壳 Windows WebView2 真实验收通过，独立签名 fixture 实际编译
后启动失败；签名路径修订与分阶段私有 pipe/WebView2 门禁见
[原生生命周期](NATIVE_UPDATE_LIFECYCLE.md)。旧固定 EXE 保持原样，仍没有生产签名
公钥、原生在线 manager 或真正热切换；不将隔离测试或普通项目模式当作正式在线更新。

## 原生私有验签启动切片（0.1.58-dev）

独立的 native protocol 2 启动握手仅在可信原生父进程与隔离 Python 子进程私有
stdio 之间，旧固定 EXE 发送 protocol 1 仍走原本项目模式。协议 2 只接收
父进程固定发行者公钥身份（空值禁用验签资源）及随机 nonce，并委托固定类型的验签
请求（原manifest bytes、raw64字节签名、精确digest、requestId）给可信父进程。
Python 保持 `-I -S -B`，不加载 site-packages，不接受 Web/用户动态提供私钥/
公钥/路径/URL/代码，不在验签失败后尝试另一 verifier；父进程验证回执绑定原始
manifest SHA256 和严格布尔值，nonce/requestId不符、超界或拒签即停止该证据。
Python 再独立执行原 schema/core/API/Kit/HTML/ZIP/每文件完整性及 prepared 树检查。

若已有同一核心、真实独立 web-N 签名资源，启动侧进程可冻结选中快照并核对
真实 HTTP 首屏的core/resource/Kit/manifest/API；HTTP失败回退原项目，不改变草稿/
待选。ready只走父子私有通道，ready后不提供持续命令或验签控制面；本切片不提供
原生在线下载/即时热载、真实 DOM 失败的原项目重试或原生关闭 journal 屏障。
现有固定发行的 EXE 尚未替换；正式发行者公钥尚未配置或发布。
见 [原生生命周期设计](NATIVE_UPDATE_LIFECYCLE.md) 与 [验证记录](VALIDATION.md)。

## 激活协议（后续实现）

发布不需要自建服务器：由项目自己的 GitHub 发布完整 Studio Web 包及签名清单；仅在恢复正式发布后采用固定发行公钥和维护者控制的签名流程，私钥不入仓库、不进入客户端。版本号与 GitHub 响应只是展示，不是授权安装依据。

当前 native 项目模式要求实际页面产品修订与 Python 核心严格匹配。现已单独建立资源版本和精确核心兼容声明；下一步接通正式发布、下载及实际渲染确认，才能无重建切换；不能为了允许跨版本下载而取消现有握手。仅更新资源、兼容核心时可局部重载；核心不兼容则提示更新完整项目，不能将更新旧核心的工作台假称为纯界面热更新。

1. 检查官方稳定发布列表；版本下拉展示当前、可用、待启用、回退和兼容性。
2. 在应用独立缓存目录下载、严格校验签名和文件清单；限定路径、条目数量、每个文件及总量，不解压到项目配置或系统目录。
3. 原子暂存不可变版本目录，先持久化真实工作流草稿和 UI 状态；正在运行的 DCC 作业由 Python 核心保持，不重启执行进程。
4. 由原生端切换受控本地资源映射，重新加载 WebView；只允许当前 Web 源访问固定类型化原生 API，不加载远端脚本。
5. 新前端完成版本/API握手和实际渲染后确认启用，超时或错误立即回退上一版；无法回退时使用 EXE 内置资源，保留用户数据。
6. 原生二进制或 Python 核心的 ABI 变更单独提示重启。若仅更新界面且兼容，不需要退出软件。

当前已完成独立资源构建、候选验签与准备、待选记录及可信浏览器启动快照，尚未配置生产签名公钥及正式线上资源；可信本机 GitHub 下载准备入口已有隔离测试，未开生产安装或真实 WebView 热更新。界面明确报告没有可安装的正式工作台更新包；不得安装未经验证的包。

## 0.1.60-dev 可信原生管理与独立本机目录

固定 issuer、protocol3 及显式 authoring-only 启动具备 `studio-resource-manager` 与
`studio-native-resource-manager` 双能力标记；无生产公钥及旧原生协议仍禁用。
`check-local` 只读枚举固定已准备目录，最多128条目录项、最多8个合法资源ID；签名、
兼容核心/API、完整 ZIP/HTML、准备树全部重验。不联网、不创建或执行资源。
`select-local` 仅精确资源 ID/manifest SHA，选择前重验指定资源和旧待选记录；
网络TTL失效不影响已验证本机选择，已观察同ID不同可信摘要记录本会话内绝不清除；
最多128个可信身份，到限禁止所有选择直到重开。待选并非已加载，不热切换。

## 0.1.61-dev 原生项目回退

P3 私有父进程可在已签资源未实际 DOM ready、旧窗口已销毁且旧进程已回收后，以独立新会话
明确请求固定本机 `project-only`；不携带发行公钥，不读取或改写 pending，不打开资源 manager，
实际加载状态为 `project_requested`。正常 P1/P2/P3 启动行为仍保留。不是热切或自动安装，
故障后的原待选仍可由后续明确信任会话核对。
