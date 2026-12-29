# Web 工作流基座

当前开发版 Web 编辑模式已经接入真实 Python 图模型、参数验证、DCC 类型约束以及执行预检。原生 0.1.28-dev 内置保底界面保持不变，等后续原生受限桥接与签名 Web 资源切换实现后再启用该链路。

## 启动与使用

双击 `launchers/windows/StartWebStudio.cmd`（本机 Python），或运行 `python launch_web_studio.py --authoring`。不需要 Maya/Blender 正在运行。

- 每个内置模板独立保留草稿；Maya/Blender 各有空白工作流。
- 模块列表显示当前宿主实际可用节点；点击加号或双击添加。
- 点击两个相反方向的端口连线，类型/循环/宿主校验由现有 Python 图模型完成；占用输入需要明确断开或替换。
- 拖动结束、参数输入完成后自动保存。不需要每次点保存；失败显示错误并保留已提交状态。
- 工具栏撤销/重做、Ctrl+Z / Ctrl+Shift+Z（或 Ctrl+Y）支持完整图事务；文本框保留自己的编辑快捷键。每个工作区独立持久化，最多 40 步，且总草稿不超过 1 MiB；容量不足时先清理最早的历史，不丢弃当前图。无实际变化的编辑不清空重做。
- 预检复用现有编译器，读取用户输入的源路径、输出目录和参数，生成任务/输出列表。不会执行 DCC 或创建输出。
- 编辑草稿位于项目 `config/workflow_studio/web_graph/<模板ID>/workspace.json`，独立于原 Qt 草稿，防止过渡期覆盖。页面重开恢复既有内容。
- 复合节点可双击进入，查看逐层真实子节点、实例参数、内部连线、外部端口及参数绑定，返回上一级保留选择与视图。子画布只读，不修改父图、模块清单、草稿/撤销历史；可在父节点修改映射参数。
- 已安装模块与内置节点分开显示，按当前 DCC 过滤；显示精确版本、摘要和接口。刷新模块库会读取已验证目录，添加时再次检查精确 ref 与 SHA，并嵌入完整依赖清单。损坏目录不影响已有草稿的查看、编排和预检。无需复制文件或自动升级。
- 暂未接上 Web 自身安装/更新模块、子图结构编辑、原生侧边进程或 DCC 运行。导出 JSON 可与原图模型互通。

## 边界与契约

`workflow_studio/authoring/service.py` 是无 Qt、无 DCC 的应用接口。API 1 支持 load/edit/choices/preflight/undo/redo/inspect/catalog。编辑批次严格校验最终完整图，复用 Registry、GraphWorkflow、GraphStore 和 compile_graph。AuthoringStore 在同一个原子文件内存储当前图、撤销/重做栈和唯一事务代号；读取旧 schema 1 草稿，下一次有效修改时升级为 Web 专用 schema 2。旧 Qt 草稿结构不变。每个请求绑定工作区与修订标识；双客户端冲突返回 409，旧写入不能覆盖新稿，包括撤销回相同内容后的旧请求。路径只从已知模板标识确定，未知动作拒绝。

Web 模式使用随机环回端口、同源 Origin、短生命周期随机会话和限长 JSON 请求；不开放局域网、不提供文件浏览、Shell、任意命令或运行 DCC 的接口。默认 `python launch_web_studio.py` 仍是只读预览；`--authoring` 显式启用本机编辑模式。正式 Tauri 程序后续使用同一 API 语义，经经过验证的类型化原生传输接入，不继承浏览器权限。

`catalog` 只读同一个项目的 `config/workflow_studio/module_library/`，通过现有 ModuleLibrary 验证 index、各版本摘要、传递依赖和 DCC；不迁移或写入文件。`add-installed` 只接收 ref+SHA 和常规节点参数，重新读取已安装清单，嵌入精确依赖，不接收客户端 manifest。已有草稿只依赖其自己的嵌入清单。使用 `--draft-directory` 时默认不读取项目模块库，可另外显式指定 `--module-directory` 为隔离配置根。

原生壳、Web 资源、Python 核心独立版本：本轮不修改/编译原生 EXE，继续使用已上传的离线保底。