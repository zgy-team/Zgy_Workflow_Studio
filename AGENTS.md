# Zgy Workflow Studio 开发协作规范

- 先读 README、docs/ARCHITECTURE.md、docs/VALIDATION.md、CHANGELOG 与
  最新 main/提交，不绑定个人盘符，不覆盖其他协作者，不 force-push。
- 产品是通用工作流，不是旧 ABC 独立插件。UI 与工作流领域位于
  workflow_studio；可信任务与 DCC 适配统一位于 workflow_studio/runtime/；Maya
  后台算法在 runtime/adapters/maya/engine/。内置模块声明仅在 modules/，开发辅助命令在 tools/；Maya 与 Blender 执行器分别位于 runtime/adapters/maya/ 和 runtime/adapters/blender/。不要重新引入旧界面、旧安装器、
  重复队列/worker 入口或旧 user preferences 读取。
- 保持 schema 1/2、现有固定模块 ID/hash、公共 registry、Maya/Blender
  宿主入口及明确的 DCC 限制。新增模块以新版本或新 ID 扩展；未验证
  能力保持禁用，不将后台相机渲染称为真实交互 viewport 拍屏。
- 保留精确选择、Hair FBX、CSV、预热、磁盘检查、引用替换的已验证
  后台算法与真实宿主用例。未接入工作流的旧高级能力只标记为后台
  基础/待模块化，不能假称当前产品支持。
- UI Kit 单独维护与更新；禁止随意改 vendored 源和许可证，旧配置、
  队列、生产场景、缓存、日志和凭据不入仓库。测试只用临时合成文件。
- 框架打磨期固定主/次版本 0.1，每次提交推送将修订号加 1，保留 -dev 后缀
  （例如 0.1.1-dev → 0.1.2-dev）。先同步 main，更新 workflow_studio/version.py，
  同步 Blender bl_info、README 当前版本和 CHANGELOG Unreleased，测试后正常推送。
  不自动升主/次版本。每次修订号提交并通过 CI 后，为精确提交创建相同版本的 Tag 和开发预发布 Release，上传完整工作台、Blender Add-on 与 SHA256；正式稳定发布由维护者明确确认。
  暂无历史代码兼容承诺，删除过时入口与重复实现；保留用户配置、队列与输出。
- 纯 Python 合同：运行 tests/test_runtime.py、test_workflow.py、
  test_module_registry.py、test_graph.py、test_graph_composite.py 与
  test_capture.py。完整单测用 unittest discover。
- 真实 DCC 测试用隔离 MAYA_APP_DIR、BLENDER_USER_CONFIG、
  QT_QPA_PLATFORM=offscreen；不接触正式用户场景/配置。

- 新增/调整内置模块、安装模块、迁移旧库或分享前，先读 docs/MODULE_STANDARD.md。维护清单与显式索引、精确摘要，已发布 ID@version 不可覆写。提交验证以 verify_builtin_catalog.py 和 test_module_standard.py 全部通过为准。
- UI Kit 加载或更新前读 docs/UI_KIT_UPDATES.md；拍屏/视频相关读 docs/CAMERA_PREVIEW.md。
