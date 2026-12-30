# 独立 Web 资源发行与发现（开发阶段）

本约定不是发行授权。目前仍暂停正式 Tag/Release；没有部署生产私钥，也没有本仓库
自带生产公钥。测试临时签名不得作为真实发行信任。

## 发行者流程

1. 核对批准的 Studio 源提交、准确的 Python `0.1.N-dev` 核心版本、固定 UI Kit
   版本/提交及锁定运行文件摘要。分配从未使用过的独立 `web-N` 资源 ID；同一 ID
   不可覆盖、重用或替换资产，即使新内容仍由相同发行者签名。
2. 在隔离可信 CI/构建环境用 `STUDIO_WEB_RESOURCE_VERSION=web-N` 构建真实资源，
   再运行 `tools/build_web_release.py --resource-version web-N --output <目录>`。
   确认 dist 实际 Vite HTML 中资源 ID、产品核心版本、Kit 版本及提交均匹配。
   可从 Actions 的 Studio Web resource package 使用手动输入 `resource_version=web-N` 与
   `expected_core=0.1.N-dev` 构建独立未签名候选；实际核心不一致或资源 ID 非法立即失败，推送普通 CI 仍生成传统项目包。
   构建输出为 `studio-web-manifest.json`、`studio-web-web-N.zip`、
   `WEB-MANIFEST-SHA256.txt`。CI artifact 为未签名候选，不是可安装包、
   不自动发布，也不接触发行私钥。
3. 可信发行者从独立受控渠道核对 CI artifact、提交与实际构建证据，
   复验 manifest 与 ZIP 完整性、文件 allowlist、大小、SHA-256 和 schema 2。
   只在签名审批完成后，用维护者控制的 Ed25519 签名环境对 **原始 canonical
   manifest bytes** 签名，签名输出固定为 64 bytes 原始二进制
   `studio-web-manifest.sig`，不可重新格式化、追加换行、PEM/base64 封装。
   不创建或上传私钥到源码、客户端、浏览器、CI 构建 artifact 或 release。
4. 正式恢复发布并获得授权后，使用项目官方
   `zgy-team/Zgy_Workflow_Studio` 仓库、确切稳定非草稿 release tag `web-N`。
   三个必需且大小/内容不变的资产：原 manifest、原 signature、原 ZIP。
   清单内 ZIP 名称必须严格为 `studio-web-web-N.zip`。任何错误用新 ID 修复，
   不得在同一 tag 下换包或重签冲突版本。
5. 维护者通过独立渠道提供并核对公开的 Ed25519 raw 32-byte公钥；
   可信本机部署使用固定 `.studio-publisher/trust.json` canonical schema 1，
   不从 release、下载页面、Web 调用或当前网络响应自动学习公钥。
   正常密钥轮换需另设经审核迁移流程，禁止回退到未签名模式。

## 对应源码审核 companion（开发候选，非安装包）

独立资源手动 CI 另外生成 `Studio-Web-Source-Review-web-N` artifact；工具
`tools/build_web_source_companion.py` 和独立 `--verify` 从给定的确切 Git 树、
完整 schema 2 资源清单和 ZIP、官方 Kit 固定 tag/lock/七份运行文件及 Vue
3.5.30 官方 Git 源码与五份原始 npm 归档生成/重验证据。实际 CI 输出构建工具
版本；Studio 生成 snapshot 必须与该提交的 tracked 内容一致；允许重新生成
dist，不允许其他 tracked 源码变化。原始 npm 归档按 package-lock SHA512 SRI
核对，仅读取原始许可证、声明，不执行其中脚本。源树、各文件模式/摘要、
排除的旧生成二进制/历史资源文件及来源全部列于 SOURCE-COMPANION.json。

审核 ZIP 和 JSON 是单独证据，不能被运行时下载、安装、签名或当作正式发布。
源码身份和可追溯构建说明不是字节级可重复编译证明，也不替代其他构建依赖
及实际许可条款审核。本手动审核工作流明确采用 `--kit-runtime source`；Windows 开发/测试可另选
`--kit-runtime release` 固定官方预构建输入，但不能将该证据冒称源码构建，
也不会直接用于正式独立资源发行。正式发行仍需要维护者审批、受控发行者和对应源码交付；
不要把开发 artifact 当成可安装发行。原始项目 AGPL、Kit Apache LICENSE/NOTICE、
Vue 原始 npm LICENSE 与官方源码 LICENSE 分别保存，不互相代替。

## 实际官方索引

固定公共 endpoint：
`https://api.github.com/repos/zgy-team/Zgy_Workflow_Studio/releases?per_page=20&page=1`。
仅允许官方 HTTPS，标准证书校验，不携带凭据、token、Cookie、代理，不允许
索引 URL 重定向。最多 1 MiB 原始列表，最多 20 条输入；
忽略非稳定 `web-N` tag、历史产品 tag、草稿与预发布。仅尝试数值最近 6 个
独立资源 ID；截断时明确报告，不宣称已查完整历史。固定资产下载路径不采用
GitHub 元数据里的 URL、版本描述或资源名。

`OfficialReleaseIndex` 从已部署的固定公钥分别验证每个候选的 manifest 原始字节
及 .sig，strict canonical schema 2、资源 ID、core/native API 与 Kit 版本/提交、完整
文件清单。最多 45 秒共享检查期限，单请求有独立超时；内存缓存 TTL 60 秒，
显式刷新或超期结果失效；刷新失败不保留旧可选记录。不写草稿、缓存或选择文件。

结果区分已验签且声明兼容、核心不兼容、API 不兼容、未验证或索引不可用。
**声明兼容不证明 ZIP 已下载或能加载**。仅返回受验签身份与清单摘要；
未验证候选无 Kit、core、digest，不可作为可选安装版本。准备动作必须显式确认
选中的资源 ID 与索引的准确 manifest SHA-256，并独立再次验签；
若签名清单在检查后变化，停止在 ZIP 下载前且不写缓存。完整归档校验通过、
prepared 树复验后，才由独立选择流程写 pending；下次可信浏览器启动读取。
既有活动模式不得把“已查看”“可准备”“待选”误报为“已启用”。

真实正式发行资产、正式公钥、下载/签名服务及原生热切换仍须独立验收。
本轮使用临时生成密钥与合成 transport 验证这些契约，不生成生产签名、不发布资产。
