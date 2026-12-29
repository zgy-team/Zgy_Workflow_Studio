# 基础命令与工作流示例

在工作流库中搜索名称、DCC 或格式，双击打开到画布，也可以选择快速运行。每个示例都是内置的独立、只读 JSON 工作流；运行参数不会改写原模板。

## 指定帧 OBJ

`场景 → 选取对象 / 帧范围 / 输出位置 → 指定帧 OBJ`

- **Maya**：使用完整 DAG 网格变换路径，例如 `|Character|Body`。仅输出该变换直接所属的非中间 mesh shape；不会递归把其他子模型带进去。实例化网格需先明确为非实例目标。
- **Blender**：使用当前 View Layer 中可见且可选的 mesh 对象精确名称；应用当前帧求值与修改器。
- 起止帧必须相同，例如 1001–1001。Maya 绑定当前已保存场景时可以填入当前整数帧。
- 输出一个 OBJ，包含几何、UV（源网格存在时）与法线，不导出材质文件/纹理、骨骼或动画。坐标和单位使用各宿主原生 OBJ 导出约定。
- 源文件不会被修改；对象缺失、不可选择、无直接网格、无指定帧或输出重名时停止，不发布不完整结果。

## 动画范围检查

`场景 → 输出位置 / 可选帧范围 → 动画范围检查`

输出 JSON 报告：

| 字段 | 含义 |
| --- | --- |
| fps / playback_range | 宿主帧率与已保存播放范围；Maya 如无法唯一识别，范围为 null |
| requested_range | 用户显式指定的目标区间；没有指定时为 null |
| requested_outside_playback | 指定区间是否超出已保存播放区间；无法判断时为 null |
| animation_extent | 所检查动画数据中的最小与最大关键帧范围 |
| extent_scope | 清楚说明检查数据的范围与局限 |
| extent_outside_comparison | Maya 时间驱动曲线是否超出对比区间。Blender Action 为局部时间，可能经过 NLA 重映射，因此该字段为 null，不做错误推断 |
| animation_sources / sample / truncated | 数据源总数、最多 1024 项的概要以及截断标记 |

这是提示性检查，不会修改时间轴、重新指定导出帧范围或替用户决定动画有效区间。Maya 曲线可能来自引用；Blender 检查所有非空 Action 数据块（含未被当前场景使用的 Action）。约束、驱动、NLA、模拟等最终求值结果不能仅靠关键帧范围判断。

## 对象变换采样

连接「场景 → 选取对象 / 帧范围 / 输出位置 → 对象变换采样」。也可直接打开两个对应 DCC 的内置工作流。
- 逐帧采样精确对象（Maya 完整 DAG Transform，Blender 活动 View Layer 对象），最多 20,000 对象帧。
- JSON 使用 targets、first_frame、last_frame、samples；samples 按帧及 targets 顺序排列，无重复帧号。每项保存 channels 与求值 world_matrix，不修改对象。
- Maya 通道为 translate/rotate/scale 及 rotateOrder，矩阵按 Maya 行主序（平移索引 12–14），单位由场景记录。Blender 取求值对象的 transform 通道及 rotation_mode，矩阵为 Blender 行主序（平移索引 3/7/11），欧拉角采用弧度，四元数 WXYZ。两者不能直接混用。
- 当前场景模式留空帧范围时使用当前整数帧，留空选择时使用当前选择；后台必须指定范围与对象。恢复当前时间，不保存场景。大批量建议后台运行。

## 推荐构建方法

- 导出模型快照：使用指定帧 OBJ 示例。
- 动画交付前检查：使用动画范围检查，再核对场景检查报告与导出目标。
- 角色动画：Maya 选中对象 FBX 与完整场景 FBX 使用不同节点；Blender FBX 选择精确对象清单。
- AI 辅助：通过 [MCP](MCP.md) 查询命令、构建工作流、静态检查单帧与所需端口，随后在工作台进行实际预检。

当前已验证 Maya 2024/2025 与 Blender 5.0/5.2 的独立后台合成场景。其他版本及具体生产工程需要自行实机核对。
