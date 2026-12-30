# Windows x64 原生开发版

双击 `ZgyWorkflowStudio.exe` 运行 Tauri 原生窗口。需要 Windows 已有 Microsoft Edge WebView2 Runtime，不需要 Python/Qt 来打开界面。无需安装，保留独立的旧版 Qt 工具。

此文件是 0.1.28-dev 原生壳，内置 Web 0.1.28-dev / UI Kit 1.13.5，来自 [GitHub Actions](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52560774923)，真实 WebView2 启动测试通过，开发版未签名。来源提交、SHA-256、大小见 BUILD_INFO.json。

原生壳仅在原生代码/协议改变时升级；普通 Web/Python 修订不替换此文件。当前仍处于图形界面迁移阶段，实际 DCC 执行与在线 Web 资源热切换尚未接入。

0.1.51-dev 原生壳候选源码增加本地项目模式，待原生 CI 验收后的 artifact 可下载测试：详见 [原生桌面运行](../../../docs/NATIVE_DESKTOP.md)。仓库此处固定旧 EXE 的版本和 BUILD_INFO 不会因候选源码版本变化而伪装为新版。正确的新版入口为 `launchers/windows/StartNativeStudio.cmd`；不带参数的 EXE 保留内置离线预览。
