# Zgy Export Workbench

> 面向动画、制作与渲染流程的通用导出工作台。一次定义任务，按宿主能力选择导出格式。

![Version](https://img.shields.io/badge/version-1.10.0-2E5A6F)
![Python](https://img.shields.io/badge/Python-3.8%2B-618EA5)
![Maya](https://img.shields.io/badge/Maya-2024%20%2F%202025-134155)
![Blender](https://img.shields.io/badge/Blender-5.0%20%2F%205.2-134155)

原 ABC / Hair Ctrl Exporter 的完整 Maya 功能保留，升级为 Zgy Export Workbench，提供独立的任务契约、宿主能力注册、格式选择与可扩展的适配层。不会为了通用化重写已经验证的 Maya 导出引擎。

## 功能与兼容

| 功能 | Maya 工作台 | Maya 通用任务 | Blender 通用任务 |
| --- | --- | --- | --- |
| Alembic（ABC）、精确模型清单 | ✅ | ✅ | ✅ 精确对象名 |
| Hair Ctrl 烘焙与 FBX | ✅ | ✅ Hair FBX | — |
| 通用选中对象与动画 FBX | — | — | ✅ |
| 自定义属性逐帧 CSV | ✅ | ✅ | — |
| ZIP | ✅ | ✅ | ✅ |
| 预热、控制器重置、参考替换 | ✅ | 预热/控制器参数 | — |
| 批量队列、取消与续传、磁盘空间预估、ETA | ✅ | — | — |
| 本地配置、拖拽安装、工具架 | ✅ | — | — |

Maya 工作台为保持完整体验的原生界面（PySide2/PySide6，兼容原 Maya 启动方式）；通用任务是没有 UI 依赖的 JSON + 命令行入口。目前 Blender 适配提供后台运行，不声称已经有 Blender 原生面板或 Maya 全场景 FBX。其他宿主适配按需新增。

## Maya 安装与升级

1. 下载仓库完整压缩包并解压到自选工具目录（不需要复制到 C 盘用户脚本目录）。
2. 结束现有任务并关闭旧窗口。在 Maya 中拖拽 `install_abc_hair_exporter_v1_10_0.py`，保留配置或显式重置。
3. 通过工具架打开，或在 Script Editor（Python）执行：

```python
import runpy
runpy.run_path(r"D:/Tools/Zgy_Export_Workbench/launch.py", run_name="__main__")
```

现有 `abc_hair_exporter` Python 包名、工具架标记、项目配置格式和导出逻辑继续兼容。已有安装建议备份整个工具目录；如更新到原目录，先退出 Maya，保留 `config/`、任务目录和 `.ui-kit-cache/`。迁移到新目录前确认队列不运行，配置中的引用和场景路径需要用户自行确认。发布包不附带任何个人配置、任务记录或场景数据；首次使用自动生成本地配置。

### UI Kit 独立更新

内置 [Zgy UI Kit v1.5.4](https://github.com/zgy-team/Zgy_UI_Kit/releases/tag/v1.5.4)，不联网也可使用。从 Maya 工作台的 **设置 → UI Kit 更新管理**，手动检查、下载验证、激活后重启 Maya。支持回退，不覆盖项目配置或导出队列。更新独立于工作台版本，由 UI Kit 公开发布清单、固定版本、SHA256 和 API 兼容约束决定。

## 通用任务（JSON）

在普通 Python（无需安装 Maya、Blender 或 Qt）检查能力与计划：

```bash
python run_export_job.py capabilities
python run_export_job.py plan job.json
```

以下是可按自己的场景、路径与对象名修改的示例（源文件及输出目录必须已存在）：

```json
{
  "schema": 1,
  "host": "blender",
  "source": "D:/demo/shot.blend",
  "output_dir": "D:/demo/exports",
  "name": "shot01",
  "formats": ["abc", "fbx", "zip"],
  "targets": ["CharacterBody", "CharacterHead"],
  "frames": [1001, 1050],
  "options": {}
}
```

运行 Blender 实例（在 Windows 或 Linux 替换 `blender` 为安装的可执行文件路径）：

```bash
blender --background --factory-startup --disable-autoexec --python-exit-code 17 --python run_export_job.py -- run job.json
```

Maya 的示例：

```json
{
  "schema": 1,
  "host": "maya",
  "source": "D:/demo/shot.ma",
  "output_dir": "D:/demo/exports",
  "name": "shot01",
  "formats": ["abc", "csv", "zip"],
  "targets": ["|Character|Body", "|Character|Head"],
  "frames": [1001, 1050],
  "options": {"csv_node": "AttributeController", "csv_step": 1}
}
```

```bash
mayapy run_export_job.py run job.json
```

- `frames` 为闭区间；省略时使用源场景时间轴。Maya Hair FBX 与原工具相同包含前一帧的处理，使用预热参数时 ABC 可能额外包含预热帧。
- `targets` 必须为实际对象名称。Maya ABC 用精确模型清单，不递归导出不需要的模型；Blender 使用当前视图层可选取的确切对象，不自动选择所有物体；宿主可能为了正确层级/骨架导出必要的父级与依赖，不能把依赖节点当成额外选中的几何。
- 可用格式/参数由宿主能力决定；不支持的功能明确报错，不静默跳过。
- 通用任务在独立后台宿主执行，仅打开明确提供的可信源文件，不保存源场景。输出先在指定目录内暂存，全部计划文件非空后采用同文件系统的独占发布，已有文件绝不覆盖。文件系统须支持硬链接；不支持时失败而非冒险覆盖。多文件发布不等于跨文件事务，进程突然终止时应先检查已有结果。
- Maya 原有界面的队列、断点、参考替换等功能不受通用任务限制；尚未迁移到跨宿主任务协议。

## 继续开发

- [架构、能力与适配规范](docs/ARCHITECTURE.md)
- [验证记录与复现方法](docs/VALIDATION.md)
- [版本更新日志](CHANGELOG.md)

欢迎通过 GitHub Issues 提交复现步骤、宿主版本、预期和实际结果。请不要上传含私密路径、角色场景、绑定数据、日志中的个人信息或配置文件。

仓库公开可查看源码。截至本版本未声明额外的开源许可证，公开可见不等于获得新的使用/再分发授权。第三方组件边界见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。
