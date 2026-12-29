# Web / 桌面迁移

0.1.27-dev 第一阶段：独立 Web 渲染预览，采用官方 Zgy UI Kit 1.13.5（固定发布提交），真实 Python 内置目录和工作流模板；不再在 PySide 上重做新桌面视觉。

## 运行

Windows 双击 `launchers/windows/StartWebStudio.cmd`，或运行 `python launch_web_studio.py`。本机随机端口只服务已构建静态文件，关闭命令行即可停止。无需 Qt、Maya 或 Blender 进程，浏览器打开预览。暂非 Tauri 原生安装程序。

- 支持 DCC 筛选、真实模板浏览、模块搜索、节点选择、拖动、画布中键平移、滚轮缩放、适应画布、切换主题及导出布局。
- 暂无执行命令、模块添加/连线、真实用户草稿读取或覆盖；Python 核心与现有 Qt 工具保持不变。
- 更新管理支持查询官方稳定版本、下拉选择及发布信息。Web 安装包和校验清单尚未发布，因此当前只查询，不静默安装 Python 包或执行远端源码。

## 正式客户端演进

1. 接入纯 Python 版本化 DTO、图编辑/验证、持久化草稿；复用现有核心，不复制执行规则。
2. Tauri 原生窗口与受限本机进程桥接；明确 Maya / Blender 配对会话，运行权限沿用 Python 核心的显式确认、回执与主线程机制。
3. 单独的 Web 发布资产（固定版本、前端 API、文件列表及摘要）和独立更新管理：在线检查、版本下拉、兼容性、发布说明、下载校验、暂存、启用/回滚。切换 Web UI 资源仅重新加载界面；先原子保存当前真实草稿，待加载成功再确认版本。失败保留/回滚旧资源。原生程序或 Python 核心升级仍重启对应进程。不得用 Python Qt ZIP 替换 Web 资产。
4. 保留 Qt 入口直至 Web 关键能力、实际 DCC 执行及用户体验等价通过，再调整默认入口。

## 构建

`python tools/build_web_studio.py`：固定 UI Kit 提交，分别锁定上游 pnpm 和本项目 npm 依赖，生成真实目录快照及静态资源。当前仓库随代码提供已构建的 Web 预览。

Web Kit is bundled at build time: the production online update unit will be a verified complete Studio Web bundle, rather than replacing individual Vue JS/CSS libraries in a running app. The current selector discovers UI Kit releases for reference only.
