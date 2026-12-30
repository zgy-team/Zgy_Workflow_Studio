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
与再分发条件。下文已记录 .62 真实 SDK 静态库输入证据；再分发条件和最终许可审核仍未闭合。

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
声明。真实 Windows build-script link 记录随后完成（见下文下载复核）；仍不构成最终链接图或再分发批准。

新增独立 `windows-native-license-evidence` CI job只生成审核材料 `ZgyWorkflowStudio-native-license-review`，
实际目标构建、metadata/tree/lock、inventory与原文、SDK来源证据；不上传EXE，不修改正式分发。
CI通过后仍需审阅五个原包缺许可的固定版本上游补充及其他条款、旧固定EXE对应源码/自有AGPL
和Web资源许可证据。不得冒称正式发行批准。

### 0.1.62 实际 Windows CI 与独立下载复核

构建 [52771801851](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52771801851) 的普通、
隔离签名 WebView2 与独立许可审核三个任务均成功。实际 Windows 审核产物
[18249308598](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52771801851/artifacts/18249308598)
（1,089,283B，SHA256 `a3461a16f2673c3728e904b0251355ff05f03ddd960e4d3186d577646b621298`）独立下载，
归档摘要与 GitHub metadata 完全一致；未执行归档中的内容。精确来源提交
`6bda7bb15961d4635bab371c141b88d599f1e7e7`，目标 x86_64-pc-windows-msvc，feature custom-protocol。
重新计算归档中的 Cargo.lock、metadata、tree 原字节 SHA；独立按 metadata 重算 normal/build 投影并对比
各 package 及锁定 checksum，247 项全部一致，436 个原始许可/notice 文件与 8 个 SDK 证据文件的长度/SHA
均匹配且无额外许可文件。metadata 中 5 个原包文本缺口仍保持显式；`reviewOnly=true`、
`releaseApproved=false`。

实际 Windows Cargo 记录的 native link search 为 `out/x64`，SDK 静态 loader 字节与上述原始 SDK 完全一致。
该证据构建的 PE SHA256 为 `fdfb43d05f07bb2e45417d42ee916ac602b83f1ffece6ea6420a0ddf2619a365`，
Cargo 缓存中的 binding artifactFresh=false（不是清洁独立重编的声明）；记录实际 build-script-executed
事件及原库链接输入，不是 PE 最终符号表。审阅包仅有许可及证据文件，普通 EXE artifact 是独立任务，
既不等同于正式发行，也不替换仓库中的旧固定 EXE。

### 旧固定 EXE 与两套 Web 对应源码（独立来源核对）

| 对象 | 精确来源 | 核对 |
|---|---|---|
| 已提交的固定 0.1.51-dev EXE | [138e3d71](https://github.com/zgy-team/Zgy_Workflow_Studio/commit/138e3d71d8ac20d4476e5c8fb4528110f39b9e28)，[旧 CI](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52714585907) | 实际仓库 EXE 7,363,584B，SHA256 `dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366` |
| 固定壳的旧 Cargo.lock | 同上 138e3d71 | 96,381B，SHA256 `77194b74ff780b0bc2ee80127262815413d65ac5e9d39607364a785c02a56983`；380 项，其中 379 注册表依赖，无 ed25519-dalek；**不能用新源码 247 项 Windows 构建清单冒充旧壳的许可证据** |
| 内置 0.1.28-dev Web | [fc841ca9](https://github.com/zgy-team/Zgy_Workflow_Studio/commit/fc841ca975141d412ebe4ea50f4c0fcbcdc4992e)；Kit [1.13.5 / 02f7ee7](https://github.com/zgy-team/Zgy_UI_Kit/commit/02f7ee7000eddcce86cf6e8b8e2462d5b6beaeb7) | HTML、CSS、JS 真实原字节及 Git blob 都与旧壳内保存的文件一致 |
| 独立 0.1.62-dev Web | [6bda7bb1](https://github.com/zgy-team/Zgy_Workflow_Studio/commit/6bda7bb15961d4635bab371c141b88d599f1e7e7)；Kit [1.19.1 / 6842edc3](https://github.com/zgy-team/Zgy_UI_Kit/commit/6842edc36b20071049313bbc8f8fc9622f075cde) | HTML `19071a969b95dafe75bfd95e27d7df145e79baeb4759a814c7b757bf9f60e87f`、JS `8899e7947c46d9a13cc5e18b53791cdc948f32b656f18afbab88590b2087d210`、CSS `59ada0da5695cf91915899b5e2052276d61d0c1110bcdfbcd31f22d058840b00` |

旧 Web HTML/CSS/JS SHA256 依次为 `1c023258352c01ae049afa664c2e1f031b373464ba674f25896a91b6c870a394`、
`9b9e35a5e084e4617297dd310b4b80c6960e7332ab8b97260bbafdf0b84b1c38`、
`10eeee4f12d0af78df71eb78231afd0b58f7d3a8b63a73be8e20abb7d983d8e8`。
旧/独立两套 Kit 源 LICENSE (11,357B) 和 NOTICE (522B) 字节分别一致：
`c71d239df91726fc519c6eb72d318ec65820627232b2f796219e87dcf35d0ab4`、
`eeb42a91352ad0f774b0d5e8ceaa83098d18f214511f697db9f36db719c1e3c8`，并各自对应真实 dist。
两套 package-lock 锁定 Vue 3.5.30 的 vue/shared/reactivity/runtime-core/runtime-dom，
对实际 npm 原始包完整 SHA512 与 lock integrity 复核，五个原包 LICENSE 1091B SHA
`1bb85cc9b13b81ef41c81c51866172fc345e0503c86726a6755b796590b70175`，与两套 dist 的原文一致。
[Vue 官方固定版本源码/LICENSE](https://github.com/vuejs/core/blob/v3.5.30/LICENSE) 则为 1112B
`49190d1f742dd61e47fe816df4963e5186a2a62100d9122f9883a60ea32973ac`，版权栏差异必须保留来源区别。
项目自身 LICENSE 原文在旧壳、旧 Web 源、0.1.62 三个来源一致，
SHA256 `8486a10c4393cee1c25392769ddd3b2d6c242d6ec7928e1414efff7dfb2f07ef`。

**剩余发行工作**：需要分别生成旧壳对应的依赖证据（旧 archive 与当前固定 PE 已精确比对，历史目标解析已另行记录于下文），并为确切构建源
提供可取得的对应源代码、锁定 dependency/source provenance、原许可/notice、构建说明和项目 AGPL 原文。
当前独立 Web ZIP 的允许列表不扩大；设计独立、明确源 commit/资源 manifest/摘要绑定的审核 companion，
不让它成为可执行资源。不把 Git commit 比对当作最终法律或发行批准。

旧固定 [CI artifact 18225677143](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52714585907/artifacts/18225677143)
也已独立重新下载，ZIP SHA256 `369ca3a2ae2072caf1abba672c1ddcd3350ee502b8220233750088d1bfdee7af`，
原始 PE 与仓库文件逐字节相等、BUILD_INFO/COMMIT/SHA256SUMS 一致。Windows checkout 的 Cargo.lock
为 CRLF，100,360B SHA256 `eca10e1aa60381d03dafa8905a87f943ac2038979349b258a0486d5f54d18508`；
仅将 CRLF 转 LF 后 96,381B 与固定来源 Git lock 的原始 SHA 完全相等。旧 archive 不包含完整许可清单，
未执行其中的 EXE。新壳与旧壳的依赖证据仍必须分别核查。

### 0.1.63-dev 缺失原包文本的固定来源补充

新增 `tools/native_license_supplement.py`。对已下载的真实 Windows .62 审核产物中的原始
inventory/Cargo.lock，逐项核对原注册表 archive SHA、VCS repo/commit/path、归档 Cargo.toml 和原始
Cargo.toml.orig 与固定上游源码字节；继承 workspace license 时核对固定 workspace Cargo.toml。
仅下载预设 SHA 的原始许可/声明材料；离线独立重生成整树并核对全部原字节，拒绝不同版本、错误来源
或篡改。实际生成、独立复验均通过，共 5 个确切 package、30 个文件：

| package | 固定上游源码 | 证据 |
|---|---|---|
| alloc-stdlib 0.3.0 | [0a81fd69](https://github.com/dropbox/rust-alloc-no-stdlib/commit/0a81fd6928ea3b33c8cd484aa4575d50ffb98012) | BSD-3-Clause 根许可原文 |
| selectors 0.41.0 | [34d25f74](https://github.com/servo/stylo/commit/34d25f741765a0bdb894f8271852e633299352d8) | 原 archive lib.rs 与 exact source 含 MPL notice 字节一致；[Mozilla 官方 MPL 2.0 原文](https://www.mozilla.org/media/MPL/2.0/index.txt)，非假称仓库有 LICENSE |
| webview2-com 0.39.1 | [edc2caf8](https://github.com/wravery/webview2-rs/commit/edc2caf886175ccaebe86078c9cfe1ae2a187328) | MIT 根许可与 workspace 原始声明 |
| webview2-com-macros 0.8.1 | [dffa41a8](https://github.com/wravery/webview2-rs/commit/dffa41a8a46d3f5565eefbff2de57d38d399f158) | MIT 根许可与该版本 workspace 声明 |
| webview2-com-sys 0.39.1 | [edc2caf8](https://github.com/wravery/webview2-rs/commit/edc2caf886175ccaebe86078c9cfe1ae2a187328) | MIT 绑定许可，不替代 Microsoft SDK 原始条款 |

原 inventory 不变、5 个原 archive gap 保留；supplement 绑定原 inventory SHA、实际 lock SHA、准确源
`6bda7bb15961d4635bab371c141b88d599f1e7e7`，`reviewOnly=true, releaseApproved=false`。3 个合成边界测试通过。
独立 Windows 审核 CI 生成同样的 supplement；未来 SDK/ crate 更新必须重新核对固定来源，
仍需人工审阅对应许可条款、准确对应源和发行范围，**不是正式分发许可批准**。

旧固定 0.1.51 的独立历史源码清单也已补做：精确 detached checkout
`138e3d71d8ac20d4476e5c8fb4528110f39b9e28`（原始 Git LF lock SHA 如上），在 Linux Cargo 1.101 上
实际执行锁定 Windows target/filter metadata/tree，不重编或执行旧 EXE。真实独立 inventory 生成和
再生成复验通过：225 packages（224 registry + 1 local；125 both normal/build、66 build-only、34 normal-only），
397 原始许可/notice 文件；五个原 archive gap 仍相同，固定来源 supplement 再生成复验 5 行 / 30 文件通过。
raw metadata SHA `031913a30c47f58fd309ecb956a61aea88dd3980fb0cd437d3543dcc44c88e68`，
tree SHA `4c73aab78b7604fd91789d96d745c7576c26d08a10e3576fa607c1f5b91838c3`，
review inventory SHA `e8ba6ae4cc177bf61cf01bbdcad2a07e7ff2975c86d65e4645ff12df369bc64c`，
supplement SHA `210639ed74514a2a146a9e185c2fc03b41832a3a1291e7b456e4c3cc706274dc`。
独立重新核对旧 source/lock 路径和产物摘要。该结果是从老源码回溯的真实目标解析，而不是历史 Windows
链接记录或实际最终链接集；两个库存分开审阅，仍不构成许可清除或发行批准。

历史解析可复验（独立 checkout 旧 commit，保留原 Cargo.lock 及锁定原始归档缓存）：

```sh
cargo metadata --manifest-path desktop/native/Cargo.toml --locked \
  --format-version 1 --filter-platform x86_64-pc-windows-msvc \
  --features custom-protocol > cargo-metadata.json
cargo tree --manifest-path desktop/native/Cargo.toml --locked --offline \
  --target x86_64-pc-windows-msvc --features custom-protocol --edges normal,build > cargo-tree.txt
```

用当前审核工具指定这两个文件、旧 lock、实际 Cargo cache、旧 commit 和全新输出目录生成，
再以同一参数 `--verify`；metadata 中包含 checkout/cache 路径，跨电脑原 JSON 摘要可能不同，
应分别按本次真实原字节生成与复验。旧 lock 的 webview2-com-sys 原 archive checksum 与新证据相同，
不等于新 Windows link input 是旧固定 PE 的历史链接记录。
