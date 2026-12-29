# Zgy Workflow Studio

面向动画制作流程的模块化工作台。把不同的工具组成可复用流程，按指定 DCC 执行，而不是把所有功能固定在一个导出窗口里。

[![License](https://img.shields.io/badge/core-AGPL--3.0--only-blue)](LICENSE)
![Version](https://img.shields.io/badge/version-2.0.0-2E5A6F)
![Maya](https://img.shields.io/badge/Maya-2024%20%2F%202025-134155)
![Blender](https://img.shields.io/badge/Blender-5.0%20%2F%205.2-134155)

[下载版本](https://github.com/zgy-team/Zgy_Export_Workbench/releases) · [宿主安装](docs/WORKFLOW_HOSTS.md) · [模块标准](docs/MODULE_STANDARD.md) · [模块协议](docs/MODULE_REGISTRY.md)

![节点画布实际界面（合成示例）](docs/graph-preview.png)

## 当前能力

- [x] 独立工作台：拖入模块、排序、参数、保存流程、预检和执行日志。
- [x] Maya / Blender 独立的模块 ID 与能力声明，明确 DCC 标记。
- [x] 把选定流程步骤封装为可复用模块，本地持久化。
- [x] Maya ABC、Hair FBX、CSV 底层导出能力由新工作台调用，旧版独立界面不再随包分发。
- [x] 公开官方模块目录：显式检查、固定版本下载、依赖校验、旧版本保留。
- [x] Maya 内嵌窗口与 Blender 原生侧栏（执行已保存流程）。
- [x] 自由节点画布、类型端口、独立分支与确定性顺序执行。
- [x] 选中子图封装为可复用、有类型端口、独立版本的图式模块。
- [x] 卡片模块库、分类导航、模块版本与 DCC 标签。
- [x] GitHub 静态模块中心：审核目录、分享链接安装、公开审核草稿（无需自建服务器）。
- [ ] 并行任务与更多跨节点产物处理。
- [x] Maya OGS / Blender Workbench 独立后台镜头预览，PNG 序列与可选 MP4。
- [x] 内置模块独立标准清单、项目本地模块安装目录、版本锁与旧数据安全迁移。
- [x] 新工作台独立 UI Kit 更新通道。
- [ ] 交互视口拍屏、场景检查、跨节点视频处理等独立业务模块。
- [ ] 自动提交社区模块审核、在线收藏与社区搜索。

## 模块与 DCC

| 模块 | Maya | Blender |
|---|---|---|
| 场景、精确选择、帧范围 | Maya 专属 | Blender 专属 |
| Alembic | Maya ABC | Blender ABC |
| FBX | Maya Hair Ctrl FBX | Blender 动画 FBX |
| CSV | Maya 控制器属性 | 暂不支持 |
| ZIP | 支持随现有导出打包 | 支持随现有导出打包 |
| 镜头预览 | Maya OGS | Blender Workbench |
| 交互视口拍屏、文件整理等 | 待实现 | 待实现 |

真正独立于宿主的模块才标为 Common。组合模块从依赖自动推导 DCC；混合 DCC 流程仅在独立工作台运行。旧模块 ID 仍可解析，模块库不再展示旧版通用别名。

## 快速开始

1. 下载完整发布 ZIP 并解压到自己的工具目录。
2. 独立运行（Python 3.8+，安装与环境兼容的 PySide2 或 PySide6）：
   `python launch_workflow_studio.py`。
3. 点击「节点画布」或运行 python launch_workflow_graph.py，自由摆放模块与连接端口；从旧流程迁移时保留原文件。
4. 配置 Maya mayapy 或 Blender 可执行文件，将场景、输出目录、选择、帧范围和导出模块拖进流程。先预检，再执行。

### Maya

在 Script Editor 的 Python 中执行（替换为你的解压目录）：

```python
import sys
sys.path.insert(0, r"D:/Tools/Zgy_Workflow_Studio")
import maya_workflow_studio
maya_workflow_studio.show()
```

也可将 `install_workflow_studio.py` 拖入 Maya，创建当前工作台工具架按钮。安装不复制工具到 Maya 用户脚本目录，不删除旧 ABC 工具架或旧配置。历史旧版独立工具仍可从其原发行包获取。

### Blender

安装发布页独立的 Blender Add-on ZIP，在插件偏好里选择已解压的 Studio 根目录。3D View → N 侧栏 → Zgy Workflow，可预检、执行已保存的 Blender 流程，查看进度、回执和取消任务；模块中心仅检查/安装 Blender 或 Common 版本。图形化编排目前使用独立工作台，Blender 原生侧栏可执行 schema 1 或 schema 2 图流程。

## 模块更新

在模块中心点击「检查目录」，选择 DCC 对应版本并安装，再按需升级选中步骤。旧流程与旧版本继续有效；不会开机联网、自动替换流程、下载运行脚本或上传本地路径。

官方示例提供 Maya ABC Delivery 和 Blender FBX Delivery 版本模块，并新增 Maya 双 ABC 分支与 Blender ABC/FBX 图式模块。点击节点画布的官方目录安装；选中已审核卡片可以复制分享链接，无需自建服务器。选中本地组合卡片点发布准备，填写名称、公开 ID、作者和模板许可，生成净化后的 GitHub PR 审核草稿；审核入库后链接方可安装。控制台也可使用：

```bash
python -m workflow_studio.registry_cli --dcc maya list
python -m workflow_studio.registry_cli --dcc maya install zgy.maya.abc-delivery@1.0.0
python -m workflow_studio.registry_cli --dcc maya updates
```

本地数据全部保存在项目目录的 config/workflow_studio/，不同用途物理隔离：

- 内置：workflow_studio/modules/{maya,blender,common,legacy}/模块ID/版本/manifest.json。
- 已安装：config/workflow_studio/module_library/{maya,blender,common,multi}/模块ID/版本/manifest.json，由 module_library/index.json 原子提交。
- 旧 modules.json 原样保留，首次显式保存安全迁移并额外保存原字节备份；旧版本不被覆盖。
- UI Kit：config/workflow_studio/ui_kit_cache/ 独立更新，当前内置 1.6.0。点击 UI Kit 手动校验、启用、回滚，重启生效。

[完整目录、字段与版本规则](docs/MODULE_STANDARD.md) · [UI Kit 更新](docs/UI_KIT_UPDATES.md)

## 版本更新

- **2.0.0**：结构重构、独立 DCC 内置清单与本地安装库、旧插件退役、镜头预览及可选 MP4、独立 UI Kit 更新通道。
- **1.13.0**：卡片式模块库、可复用类型子图、官方图式模板及分享链接安装、发布准备。
- **1.12.0**：类型节点画布、独立分支执行、旧流程迁移、图草稿持久化、原生执行兼容。
- **1.11.0**：模块化流程底座，独立 DCC 协议，组合模块、官方版本目录和原生宿主入口。
- **1.10.0**：通用后台导出协议、Maya/Blender 导出适配，保留原 ABC Hair 工作台。

[镜头预览使用](docs/CAMERA_PREVIEW.md) · [图式模块与分享](docs/GRAPH_COMPOSITES.md) · [节点画布指南](docs/WORKFLOW_GRAPH.md) · [详细更新日志](CHANGELOG.md) · [历史导出协议](docs/VALIDATION.md)

当前节点画布支持真实导出和镜头预览分支，按稳定拓扑顺序执行；后台相机预览不是交互视口拍屏。原旧工具高级队列、断点续传界面、ETA 等尚未全部迁移为图模块，历史发行版仍可独立使用。并行调度、场景修改及任意产物处理待实现。宿主测试使用隔离环境与合成场景；真实制作场景及交互视觉仍需实际验收。输出发布要求同文件系统支持独占硬链接，不满足时安全失败，不覆盖已有文件。

## 项目结构

[架构与目录规范](docs/ARCHITECTURE.md) · [旧工具迁移清单](docs/STRUCTURE_MIGRATION.md)

## 开源许可

- 工作台自有核心、独立工作台和 Maya 适配： [AGPL-3.0-only](LICENSE)。
- Blender 专用适配器：[GPL-3.0-or-later](LICENSES/GPL-3.0-or-later.txt)，与核心组合仍需遵守 AGPL/GPL 对应条款。
- 内置 Zgy UI Kit：[Apache-2.0](zgy_ui/LICENSE.txt)。
- 用户制作的动画、场景、导出文件、私有流程不因使用工作台而获得上述许可证；社区模板作者未来独立选择许可，详见 [授权边界](docs/LICENSING.md)。
