# 原生桌面运行（开发版）

独立 Windows x64 EXE 采用 Tauri 2 / 系统 WebView2。Web 前端完整嵌入二进制，不需要运行 Python、Qt、本机 HTTP 服务或浏览器标签页才能显示界面。

当前原生界面保留 0.1.27 的节点布局与真实目录能力，未接入生产 DCC 执行和正式工作流编辑。旧 PySide 入口继续保留。原生应用更新、Python 核心、前端资源的生命周期不同；由后续更新管理统一展示，当前不提供未验证热更新。

## 构建与下载

- Windows MSVC Build Tools、WebView2 Runtime、Rust stable。
- `python tools/build_web_studio.py`（仅前端源修改时需要）。
- `cd desktop/native`，`cargo build --release --locked --features custom-protocol`。
- 开发版原生构建通过 GitHub Actions 提供 Windows x64 artifact；解压后双击 `ZgyWorkflowStudio.exe`。
- `ZgyWorkflowStudio.exe --smoke-test`：独立原生 WebView 实际渲染 4 个节点、5 条连线并报告版本；通过后程序自行退出。不可将该测试视为 DCC 执行验收。
- 原生 API 仅暴露窗口启动就绪报告，无 shell、文件系统或动态脚本插件，未连接 DCC。

不包含 WebView2 Runtime；Windows 10/11 上已有 Runtime 即可运行。开发阶段不创建 Tag 或 Release。
