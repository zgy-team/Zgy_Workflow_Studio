# 架构与适配契约

## 模块边界

```text
run_export_job.py / 可移植 JSON
      │
export_workbench.model (schema 1)
      │
runner.plan / runner.run
      │          │
Adapter + Capabilities  ──  暂存 / 文件计划 / 独占发布
      ├── adapters.maya ── 原 Maya 业务引擎
      └── adapters.blender ── bpy 后台 ABC/FBX

Maya 现有 GUI ── abc_hair_exporter ── 原队列 / worker / resume / preference
                         │
                    Zgy_UI_Kit  (独立发布与缓存)
```

现有 Maya 界面继续使用原工作流，不通过通用任务入口间接重写旧业务。公共入口 `launch.py` 与包名保留，避免旧工具架/本地配置失效。跨宿主的规划和导出互不侵入；没有 DCC 环境也能运行 `capabilities` 与 `plan`。

## 任务 schema 1

| 字段 | 语义 |
| --- | --- |
| schema | 固定整数 1 |
| host | 已注册宿主 ID，例如 maya、blender |
| source | 已存在的绝对场景文件路径 |
| output_dir | 已存在的绝对目录 |
| name | 可移植输出基名，不得为路径或系统保留名 |
| formats | 不重复的格式 ID，ZIP 必须与实际格式一起使用 |
| targets | 不重复的明确对象名称，宿主独立解析 |
| frames | 可选闭区间 [开始,结束]，整帧；省略读取源场景时间轴 |
| options | 宿主专有选项对象；未知选项拒绝而不是忽略 |

Maya CLI 选项：`hair_target` 与 `controllers`（Hair FBX 必填）、`hair_ctrl_name`、`csv_node`（CSV 必填）、`csv_step`、`controllers`、`enable_pre_roll`、`pre_roll_frames`、`reset_to_default`、`restore_timeline_after`、`keep_pre_roll_layer`、`hair_reset_curves`、`hair_cleanup`、`hair_zero_preframe`、`space_allow_risk`；仅在相应工作流生效。传统 UI 参数和保存策略保持原状，以现有业务检查为准。CLI 不暴露参考替换、持久化队列或 resume 事务；业务场景使用现有工作台。
Blender 选项：`global_scale`、`export_hair`、`export_particles`。后两项作用于 Alembic（默认关闭）；Blender FBX 是常规选中对象与动画导出，不等同 Maya Hair Ctrl 烘焙流程。

## Adapter 扩展

1. 新增 `export_workbench.adapters.<host>`，实现 `Adapter.capabilities`、`validate(job)`、`files(job)`、`export(job, stage)`。
2. 仅在 `export` 加载宿主 SDK；任务预检不打开源场景。只写指定暂存目录、验证对象与数据，不保存源文件。
3. 将适配器注册进 `registry()`（固定可信代码；JSON 不会动态导入用户指定模块）。
4. 用合成模型在真实独立宿主运行，验证读取的文件与选择范围、帧、单位、源文件摘要，以及失败与重复输出。
5. README 和能力说明更新。仅真正实现并验证的功能才能列为可用。

发布阶段按计划确认非空文件，同一文件系统硬链接独占发布；若撞名，撤回可以确认属于当前任务的文件，保留竞争者文件。异常清理暂存；不承诺跨文件原子组或断电后的事务续传。本地文件系统不支持硬链接时拒绝输出。大型文件体积预估、断点、批量事务仍以原 Maya 工作台为准。

## 迭代路线

1. 统一配置模型（宿主支持矩阵、用户自定义命名规则、模板与版本迁移），使界面基于 capabilities 动态展示导出项。先保持 Maya 原有功能完全可用。
2. Blender 原生工作台面板与任务预览，接入已测试的 Blender 适配器；独立扩展 Houdini、其他宿主，逐宿主真实验证。
3. 独立的跨宿主队列、可取消 worker、可靠进度/收据、断点与磁盘预估协议；不在旧队列格式上混写不兼容任务。
4. UI Kit 通用更新工具由 Zgy_UI_Kit 独立维护。工作台继续兼容现有 API1 清单和离线缓存，具备更新与回退的明确生命周期；不同宿主不共享正在使用的 Qt 实例。
