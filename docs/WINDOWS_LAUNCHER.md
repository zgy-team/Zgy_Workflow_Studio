# Windows 轻量启动器

当前为开发阶段的独立工作台启动器，不是完整的桌面安装程序。

## 使用

1. 下载或更新完整工作台项目。
2. 双击 `launchers/windows/ZgyWorkflowStudio.exe`。
3. 如需快捷入口，可以右键创建桌面快捷方式，无需安装或复制到 Maya。
4. 首次启动自动寻找已有 Python + PySide 环境；没有时可选择 Maya 自带的 `mayapy.exe` 或已安装 PySide 的 Python。
5. 需要改用其他 Python 时，运行 `ZgyWorkflowStudio.exe --choose-python`。

EXE 不包含 Python、Qt 或 DCC，不联网下载、不安装系统组件、不启动 Maya 主程序。首次成功探测后会把选择保存到项目的 `config/workflow_studio/windows_launcher.json`。工作台本身和已有配置保留原来的路径。启动失败可查看 `config/workflow_studio/windows-launcher.log`。若移动项目，保留完整目录；不要单独分发 EXE 作为完整软件。

## 开发与验证

- 源码：`launchers/windows/launcher.cs`。
- 构建：Windows 下执行 `python tools/build_windows_launcher.py`，复用系统 .NET Framework C# 编译器。
- `--check`：只探测环境，不启动工作台或保存配置。
- `--smoke-test`：在临时配置目录离屏打开并关闭工作台。
- `--python <完整解释器路径>`：显式指定解释器。
- `python tests/windows_launcher_smoke.py`：实际 GUI EXE、本地构建、空间路径和失败分支测试。

本开发版使用原 PySide 独立界面；后续 Web/Tauri 桌面版发布独立安装程序，不再依赖 Maya 的 Qt 环境。

**原生项目工作台**与本文 Qt 启动器不同。新版 Tauri 项目模式需经过 Windows 原生 CI 验证的壳并使用 `launchers/windows/StartNativeStudio.cmd`；[原生桌面说明](NATIVE_DESKTOP.md)。从旧原生 EXE 双击看到 0.1.28-dev 是内置离线预览，不是当前项目源码版本。
