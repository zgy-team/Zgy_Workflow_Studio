# 原生桌面运行（开发版）

独立 Windows x64 EXE 采用 Tauri 2 / 系统 WebView2。Web 前端完整嵌入二进制，不需要运行 Python、Qt、本机 HTTP 服务或浏览器标签页才能显示界面。

原生离线保底界面保留 0.1.28 的节点布局与真实目录能力；0.1.51 壳提供独立的本机项目工作流编辑入口，尚未接入生产 DCC 执行。旧 PySide 入口继续保留。原生应用更新、Python 核心、前端资源的生命周期不同；由后续更新管理统一展示，当前不提供未验证热更新。

## Python 侧进程基座（0.1.41-dev）

独立桌面接入的首个可运行切片：Python 监督器 `workflow_studio.desktop_sidecar.SidecarSession` 以受信任的当前解释器启动本项目中固定的 `tools/studio_sidecar.py`，通过私有标准输入/输出管道核对协议、核心版本、随机挑战与就绪端口。父进程自行构造 `http://127.0.0.1:<port>`，复用已有 Web authoring 服务与其工作区，不接收任意 URL、程序或脚本。通过直接、有界的首页读取核对编辑会话标记（无执行权限）后才返回就绪；这不是原生 WebView 渲染验收。

开发者试验（在项目根目录启动，复制打印地址到浏览器，不启动 DCC）：

```python
from workflow_studio.desktop_sidecar import SidecarSession

with SidecarSession.start() as studio:
    print(studio.origin)
    input("按回车关闭本地编辑进程：")
```

可由可信启动者提供已存在的绝对临时草稿目录进行隔离测试；此时不读取项目模块库。会话生命周期由父进程持有的 stdin 管道决定：正常退出、握手失败及超时清理自有子进程，父进程结束后关闭本地编辑入口；管道不是任意命令通道。0.1.41 切片只实现独立 Python 真实编辑入口；0.1.51 已新增下述 Tauri 项目模式。后台 DCC 执行或独立签名资源热更新仍待独立接入。

## 本机项目工作台（0.1.51-dev 已验证原生壳）

新的原生壳增加独立的 **显式项目模式**。它从 EXE 所在的固定项目目录读取当前 Python 核心版本，启动该项目 `.venv/Scripts/python.exe -I -S -B tools/studio_native_authoring.py`，通过私有 stdin/stdout 随机挑战、协议和版本握手。服务仅监听 127.0.0.1，实际 HTTP 首页核对当前构建版本及 authoring-only 会话。WebView 仅导航至这个环回地址；项目页面无任何 Tauri 本机能力、不允许新窗口或外部导航。渲染实际工作台标记及版本后才确认就绪；退出或失败关闭私有管道并回收自己的子进程。项目目录须为用户自己信任并维护的本机源码，绝不用于运行不可信下载的项目。

- 下载并保留完整源码。仓库固定原生 EXE 已更新为 **0.1.51-dev**；若手头仅有旧0.1.28文件请更新完整仓库。
- 固定 EXE 已取自 [实际 Windows 原生 CI](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52714585907)，核对 artifact 18225677143、来源提交、PE GUI、大小和 SHA-256 后更新。也可直接下载 CI artifact 核对后替换固定 EXE。
- 双击 `launchers/windows/StartNativeStudio.cmd`（检查壳支持项目模式，缺少本地虚拟环境时可从已安装 Python 创建无 pip 的项目环境），或先运行 `python -m venv --without-pip .venv`，再显式运行 `launchers/windows/native/ZgyWorkflowStudio.exe --project-authoring`。
- 界面左上显示真实 **项目版本 · 本机项目工作台**，右下显示 Web UI Kit 构建版本与本机工作流核心连接状态。从同一可信项目更新源码及完整 Web dist 后，重新打开项目模式即可使用相匹配的新版，无需重建原生壳。此阶段不是已签名前端在线激活；不提供无重启热切换。
- 直接双击原生 EXE（不带参数）仍打开离线内置预览 0.1.28-dev；项目启动失败会显式显示错误与离线回退，不冒充最新项目。DCC 在线连接及后台执行授权仍未接入此项目模式。

Windows 原生 CI 52714585907 对保底窗口、缺固定解释器拒绝、真实当前项目 WebView2 渲染及再次启动分别验收，均成功；artifact 仅在全部原生 smoke 成功后生成，Windows 用户仍须实际体验。普通 Web hook、原生壳和核心版本仍独立。

## 构建与下载

- Windows MSVC Build Tools、WebView2 Runtime、Rust stable。
- 原生 EXE 的保底界面位于 `desktop/native/embedded/`，与可频繁更新的 `desktop/web/dist/` 分离。
- `cd desktop/native`，`cargo build --release --locked --features custom-protocol`。
- 固定下载：[ZgyWorkflowStudio.exe](../launchers/windows/native/ZgyWorkflowStudio.exe)，附 BUILD_INFO 和 SHA256。只有原生壳版本变化才替换原生文件。
- `ZgyWorkflowStudio.exe --smoke-test`：独立原生 WebView 实际渲染 4 个节点、5 条连线并报告版本；通过后程序自行退出。不可将该测试视为 DCC 执行验收。
- 原生 API 仅暴露窗口启动就绪报告，无 shell、文件系统或动态脚本插件，未连接 DCC。

不包含 WebView2 Runtime；Windows 10/11 上已有 Runtime 即可运行。开发阶段不创建 Tag 或 Release。

已验证仓库固定二进制壳版本 0.1.51-dev（离线保底前端0.1.28-dev），与 Web/Python 工程修订号分开。0.1.59-dev 普通及隔离签名 Windows WebView2 已真实验证；0.1.60-dev 新原生源码持续私有协议3与可信资源管理已通过真实 Windows 两门禁；0.1.61-dev 源壳加入已签资源真实 DOM 启动故障安全回可信项目，Windows 原生两任务实际通过；0.1.62-dev 只更新 Python/Web 与独立许可证据 CI，Rust 源壳版本未变；固定交付的0.1.51 EXE未替换。正常源码候选公钥为空，只能原项目模式；独立Windows测试任务临时fixture issuer，仅实机验证有效/坏签启动及隔离私有在线管理，不上传测试EXE。完成真实Windows两任务及正式发行配置前，继续使用已验证固定壳，不把源码候选视为发布包。原生 CI 只对 native 源码和原生构建流程变更触发；Web 发布包走单独 CI。[Web 更新契约](WEB_UPDATE_CONTRACT.md)。

正式分发前需完成 [原生 Windows 发行门禁](NATIVE_DISTRIBUTION_GATE.md)。
