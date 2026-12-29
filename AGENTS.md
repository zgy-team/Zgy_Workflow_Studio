# Zgy Export Workbench 开发协作规范

## 基线
- 面向多设备、多平台协作，不绑定个人磁盘。先读取 README、docs/ARCHITECTURE.md、docs/VALIDATION.md、CHANGELOG，确认 main 和当前提交；独立工作区，禁止 force-push 或覆盖协作者改动。
- Maya 现有 UI 和 `abc_hair_exporter` 保持兼容：前后台、精确选择、预热、Hair FBX、CSV、参考替换、任务队列、断点、磁盘检查、ETA、配置 schema、旧安装器与工具架迁移安全均为回归门槛。
- 通用任务契约不导入 DCC SDK 或 Qt。新格式、宿主、交互通过 capabilities/adapter 注册，不在共享入口硬编码业务流程；宿主能力要明确区分已实现与待实现。
- UI Kit 独立维护，内置版本必须来自已核验的正式发布；保留 API1 清单、SHA、缓存、回退和手动激活，拒绝静默下载执行。不自行修改 vendored UI Kit 源码；向独立仓库修复并升级。
- 不提交工作场景、渲染绑定、个人路径、用户配置、队列记录、恢复检查点、缓存、日志、凭据和未获授权的第三方资源。合成测试数据必须自行创建。公共仓库不代表自动授权第三方许可证。
- 每个功能迭代同步版本号（兼容包、通用包、拖拽安装文件名、界面版本），测试、CHANGELOG、面向用户 README。只有真实入口/合成宿主验证通过后才发布。记录任一未测平台与失败项，不伪称 Maya/Blender 生产场景验收。

## 运行
- `python -m unittest discover -s tests -p 'test_workbench.py'` 验证无 DCC 契约。
- 其余测试以隔离的 Maya/PySide 启动；设置空 MAYA_APP_DIR、QT_QPA_PLATFORM=offscreen，禁止接触用户打开的场景和项目。
- 真 DCC 测试用 `mayapy` 或 `blender --background --factory-startup --disable-autoexec` 独立进程，只构造临时模型和动画；不发布任何生产数据。
