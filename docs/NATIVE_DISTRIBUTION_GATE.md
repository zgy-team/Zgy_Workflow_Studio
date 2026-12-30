# 原生 Windows 发行门禁（开发阶段）

此页是发行前的工程核对清单，不是许可已清或正式发行授权。维护者尚未恢复 Tag/Release；
独立签名资源和固定 EXE 均未正式启用新发行者。临时测试公钥仅用于隔离验收，不是生产信任根。

## 当前证据与缺口

0.1.60-dev 新原生源码的普通和独立签名 Windows WebView2 门禁均已通过
（[实际 CI](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52761113734)），
但固定已交付 EXE 仍是 0.1.51-dev（须按其 BUILD_INFO 的旧源码单独核对许可；不能用新源码清单代替）。当前正常开发 CI artifact 的 EXE、Cargo.lock、摘要、提交和
BUILD_INFO 是可追溯构建证据，不等同于完整的第三方许可交付或生产签名资源。

本轮 Cargo.lock 有 402 个 package，其中 400 个 crates.io 项；该数量并非 Windows 最终链接库数量。
需按实际目标/feature解析 normal、build、proc-macro 与开发依赖，分别记录。已核对部分上游许可声明，
例如 [Ed25519-dalek 2.2.0](https://docs.rs/crate/ed25519-dalek/2.2.0/source/Cargo.toml) 的 BSD-3-Clause；
须保留准确版本自带原始许可与必要版权声明，不能只生成通用许可证模板。Tauri/Wry/Tao 等依赖
和其递归依赖仍需读取对应实际 source archive 的许可文件。

WebView2 Runtime 由系统提供不代表本 EXE 没有 WebView2 SDK 组成部分。
[微软单 EXE 说明](https://learn.microsoft.com/en-us/microsoft-edge/webview2/how-to/static)明确区分静态 loader；
[webview2-rs](https://github.com/wravery/webview2-rs) 的绑定包许可不能自动替代实际链接的 SDK loader 许可。
必须从锁定的实际 `webview2-com-sys` 源和 Windows构建链接记录核对 loader文件、SDK版本、SHA、对应许可
与再分发条件。当前未完成此项，不宣称与项目 AGPL 的合规审查已闭合。

## 交付清单（全部完成后才能正式发行）

- [x] 新原生普通及隔离签名真实 Windows WebView2、私有验证链路验收（0.1.60）。
- [ ] 最终新源壳实际 Windows `--release --locked --features custom-protocol` 的固定源提交、树、目标、Cargo.lock、工具链、构建参数和 PE 摘要。
- [ ] Windows 构建依赖清单：同一 CI 环境运行 `cargo metadata --locked --offline --format-version 1 --filter-platform x86_64-pc-windows-msvc --features custom-protocol`，并核对实际目标 `cargo tree --locked --offline --target x86_64-pc-windows-msvc --features custom-protocol --edges normal,build`。区分运行/构建依赖和 dev；不把锁文件所有项当最终链接结果。
- [ ] 逐项校验锁定注册表原始 `.crate` 摘要、原来源、`license`／`license_file` 和实际 LICENSE/COPYING/NOTICE/COPYRIGHT 文本，保留原文及摘要；多许可/缺失/嵌套第三方/不明确声明列人工核查，不能静默跳过。单独核对实际静态 WebView2 loader 的 SDK 条款。
- [ ] 生成可阅读 THIRD_PARTY_NOTICES 索引、原始许可文件及可重复的 inventory JSON，记录版本/来源/锁定摘要/角色/文件 SHA；缺失或待核项使正式发行门禁失败，但不影响开发试验。
- [ ] 内置旧 Web UI 及独立新完整 Web ZIP 的实际依赖、UI Kit/Vue 原始许可与 notice、Studio 自有 AGPL 文本、精确对应源码及构建说明可随交付获取。当前完整 Web ZIP 的资源 allowlist 仅含 Kit/Vue 许可文本，正式发行前核对自有许可与源码随包或独立经核验 companion 的交付方式，不擅自扩大运行时路径。
- [ ] 维护者确认正式发行许可，以及受控发行签名者、公钥固定配置与轮换/撤销预案。
- [ ] 通过真实已签资源选择、启动失败安全回项目、离线回退；未签、坏签、核心不匹配一律不可加载。
- [ ] 一次性原生壳迁移的实际发行产物摘要、对应源码及完整许可清单审核完成；之后普通同核心 Web 资源更新无需重编壳。

## 发行者职责分离

构建环境只产出未签名的官方完整 Web 三件套中的 manifest/ZIP 及摘要。维护者从独立可信渠道
核对构建 SHA、对应源提交、准确核心与 Kit 身份、完整文件列表；签名环境单独受控，私钥不写入
源码、客户端、CI artifact 或聊天记录，亦不使用公开测试 seed。仅发布核验后的原始 canonical manifest、
对应签名及 ZIP，同 ID 不可覆盖。受信客户端公钥必须由维护者通过独立渠道核对后部署，不从下载页面学习。
Web 资源 Ed25519 签名与 Windows Authenticode 代码签名不同，不能互相替代。目前没有在线吊销或自动根轮换契约；若发现生产签名者泄露，应暂停发行，由审核后的新壳或可信部署根替换。是否恢复仅 Web 资源的独立 tag/release、如何保管发行者私钥，等待维护者明确决定。
详见 [资源发行契约](WEB_RESOURCE_PUBLISHING.md) 与 [原生更新生命周期](NATIVE_UPDATE_LIFECYCLE.md)。

## 0.1.62-dev 审核证据采集

`tools/native_license_inventory.py` 仅 Python3.11+（CI 3.12），固定实际 Windows target/feature的
Cargo metadata/tree 投影，按 normal/build/proc-macro传播角色，排除dev路径，核对原 `.crate` 的
锁定SHA、解包manifest及原始许可/notice字节并归档，fresh生成后独立复验整个文件集合。
它不是最终二进制的链接集合或 SPDX 法律兼容判决；`reviewOnly=true, releaseApproved=false`。
本轮真实 Linux Cargo Windows target filter + 实际官方 crate archive/source 投影：247个packages、
436个原始许可/notice文件；5项 archive 缺原始文本（alloc-stdlib 0.3.0、selectors 0.41.0、
webview2-com 0.39.1、webview2-com-macros 0.8.1、webview2-com-sys 0.39.1），均保留人工审阅，
不抓任意同名模板。完整法律条款仍待核对。

`tools/native_webview_loader_evidence.py` 记录实际 Windows Cargo JSON 构建事件中的锁定 crate、
MSVC 静态链接属性、真实 native link search、复制库SHA及PE摘要；对照准确上游
wravery/webview2-rs commit edc2caf886175ccaebe86078c9cfe1ae2a187328 的生成器及原始Rust许可证，
再核对官方 Microsoft.Web.WebView2 SDK 1.0.3800.47 nupkg 摘要
`56c9f26bdd07916a2d1949fb58a5c7e434dfa1173577dca879206050c4e718db`。本轮云端已经实际取得
锁定原crate和官方SDK原包，x64静态loader字节完全相同（10500472B；SHA256
`89c6b872783b8f6c3cedbff618adb42082d455c615453ae10cfc753f1e8f25d8`），SDK原始LICENSE 1487B /
NOTICE 3894B 分别摘要 `0af8f1b807512aae39c2ac1aa4d0cae65cabecb6fd554b8439a5162a0d6eca55` /
`106423785c5b7eba0a8e61d1837f2132e9c828e20ad530f565d981c1df60dd90`；明确不同于Rust binding
声明。真实Windows build-script link记录待本轮 CI；即使通过也不构成最终链接图或再分发批准。

新增独立 `windows-native-license-evidence` CI job只生成审核材料 `ZgyWorkflowStudio-native-license-review`，
实际目标构建、metadata/tree/lock、inventory与原文、SDK来源证据；不上传EXE，不修改正式分发。
CI通过后仍需审阅五个原包缺许可的固定版本上游补充及其他条款、旧固定EXE对应源码/自有AGPL
和Web资源许可证据。不得冒称正式发行批准。
