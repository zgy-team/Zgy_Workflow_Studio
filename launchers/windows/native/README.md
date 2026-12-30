# Windows x64 原生开发版

当前已验证原生壳 **0.1.51-dev**（内置离线保底 Web 0.1.28-dev / UI Kit 1.13.5）。

- **打开当前项目工作台**：保留或更新完整仓库后，双击 `launchers/windows/StartNativeStudio.cmd`。首次需要本机 Python 3.8+ 及 Windows 系统 WebView2 Runtime；使用本项目虚拟环境，不需要 PySide。
- **直接双击此 EXE**：打开内置离线预览 0.1.28-dev，不需要 Python，不代表当前工作台版本。
- 在已信任的本机项目目录更新 Python / Web 完整源码资源后，重新打开项目工作台即可使用相匹配版本，不需要重新建立原生壳；项目更新服务器和签名资源在线激活仍待完成。

本 EXE 来自 [Windows 原生 CI 52714585907](https://github.com/zgy-team/Zgy_Workflow_Studio/actions/runs/52714585907)，实测保底窗口、缺解释器拒绝、当前项目 WebView2 首次实际渲染及退出再次启动均通过。开发版未签名，来源提交、SHA-256、大小、artifact ID 见 BUILD_INFO.json。仅在实际原生变更且验收通过时替换；未接入项目模式 DCC 执行。

[原生桌面使用指南](../../../docs/NATIVE_DESKTOP.md)
