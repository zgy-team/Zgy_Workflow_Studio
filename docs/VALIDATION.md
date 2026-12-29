# 当前框架验证记录

## Unreleased · 中文节点属性与时间模式（0.1.19-dev）

- Qt5/Qt6 画布和快速运行共用时间范围控件：场景时间 null、自定义负帧、帧数与倒序提示、应用、撤销、持久草稿重开以及后台/当前场景计划均通过。宿主选项测试默认不写入、显式覆盖、需填写项、原高级 JSON 及高精度数值保留。
- Maya 2024/2025、Blender 5.0/5.2 真实合成动画 ABC 导出并回读：每宿主四种情形（后台保存时间 101–106、自定义 102–104、当前场景时间 201–204、自定义 202–203），共 16 个输出的动画范围准确，原文件 SHA256 不变。仅使用隔离合成文件，未触碰用户安装与生产工程。
- 原 46 项内置模块及 15 套模板固定摘要不变；仅调整属性呈现及前置错误提示。单帧/采样/镜头预览保留已有执行限制，不把不支持的场景时间模式标记为已实现。

## Unreleased · 画布编辑与增量性能（0.1.18-dev）

- Maya 2024 Qt5、Maya 2025 Qt6 离屏真实鼠标和键盘事件：新增、内部连线复制、参数应用、连线删除、一次拖动单步撤销/重做、历史分支截断、切换文档清空历史、未应用 JSON 保持正确节点，以及增删节点/连线的旧图元身份复用均通过。
- 50 节点 / 70 连线的 7 次等价场景更新，增量更新 vs 整图重建中位数：Qt5 3.09 vs 39.47ms；Qt6 4.54 vs 55.45ms（包含离屏 Qt 事件处理，不含业务预检和保存，不代表实际 Maya 主窗口 FPS）。
- 画布历史仅在当前编辑器会话内保存，最大 40 步，不是 DCC 场景撤销，也不会撤销已发布文件、模块安装或执行任务。未改动 UI Kit、用户场景与配置。

## Unreleased · 工作区图标与对象变换采样（0.1.16-dev）

- 工作区节点、资源卡片、搜索及工具栏共享 24 单位原创圆角线性图标；主题色、DCC 色、主按钮反差和禁用状态分离，Qt 图标缓存支持 1x/2x。三主题离屏实拍核对，README 的画布截图已更新。未改动 UI Kit。
- 双 Maya 2024/2025 各 236 项单测，七组 Qt 回归通过（图标、窄/高窗口、模块卡片、画布拖拽、工作流库、热重载、双执行模式）；48 节点 60 连线 120 次拖动的离屏 p95 分别约 2.87ms / 3.47ms，不等同实际 Maya 主窗口帧率。
- 新命令在 Maya 2024/2025 和 Blender 5.0/5.2 合成场景验证当前场景与独立文件读取：三帧局部位移 1/2/3、父节点位移 10 或未保存的 20，世界矩阵分别 11/12/13 与 21/22/23；原文件 SHA256 保持、当前时间与选择恢复。46 项内置模块、15 套工作流固定摘要通过；大于 20,000 对象帧、缺失时间与选择、混合格式拒绝。

## Unreleased · 当前场景精确 ABC（0.1.15-dev）

- Maya 2024/2025、Blender 5.0/5.2 合成场景：未保存模型直接导出 ABC，重导入后核对 12、15 帧的位移，排除未选中的场景模型及子模型，源文件 SHA256 不变，当前选择、时间和播放范围恢复。
- 双 Maya 各 235 项单测；真实 Qt5/Qt6 画布运行当前 ABC、快速运行 OBJ、后台精确 ABC 回读回归均通过。Blender 通过原生侧栏预检与运行，未测试真实生产大文件。
- 当前场景不支持预热、引用替换等高级选项及 ZIP，不支持实例化 Maya 几何、空间估算或中途取消；长任务仍推荐后台队列。未改动用户安装、配置、场景及 UI Kit。

## Unreleased · 独立预检修复（0.1.10-dev）

- 0.1.9-dev CI 的无宿主 Windows Qt 测试暴露静态预检被执行程序检查阻塞。拆分验证：可返回静态计划并提醒宿主配置，实际运行前严查宿主路径。新增显式无效执行程序的 Qt 回归，旧已保存工作流开关与真实运行保护保持。

## Unreleased · 快速运行闭环与画布优先（0.1.9-dev）

- 实际用户反馈：本地草稿源场景和输出位置未填、无已保存快照，旧快速运行内置项禁用，执行程序已配置。新快速运行允许直接加载只读内置工作流，填写本次参数后执行；已保存工作流使用独立覆盖副本，并在执行前复查快照摘要。
- Windows Maya2024/2025 原生后台子进程：每套通过真实 Qt 快速运行按钮启动内置 FBX、已保存快照覆盖输出名、画布顶部运行共三个任务；实际产物存在、源场景 SHA256 和保存快照摘要不变，空路径、输出冲突均阻止运行并显示明确提示。测试 tests/quick_run_native_smoke.py；未使用用户生产场景。
- 双 Maya 各 223 项单测、13 组隔离 Qt UI 回归通过；真实双击画布空白搜索、节点属性按需展开、资源折叠、顶部运行、窗口缩放与同进程热重载。48节点/60连线本轮更大画布节点拖动 p95 Qt5 3.80ms、Qt6 5.10ms（非真实 Maya 主窗口帧率）。
- 参考 ComfyUI 官方文档的画布优先和快捷节点搜索，保留 Studio 独立模块、版本、工作流与宿主适配。未修改 UI Kit。本次运行参数不自动写回用户保存库，原有预检、源保护、输出冲突和回执边界不变。


## Unreleased · 工作流库、统一弹窗与画布性能（0.1.8-dev）

- 双 Maya 所带 Qt5/Qt6：各 222 项单测及 12 组隔离 UI 回归通过。实际左侧工作流库操作验证内置/已保存分类、打开、追加、取消替换、确认替换及快速运行；追加副本 ID 重映射、旧坐标/边及保存快照均不变。内置资源 6 份按 DCC / ID / version 独立 JSON，目录摘要与 manifest/graph 摘要逐层核对，篡改拒绝。
- 使用 Studio 自己的主题中文确认/信息弹窗，替换原生 QMessageBox 调用（系统文件选择器保持原生）；快照中取消、确认和关闭可见且原有安全确认保留，不修改 UI Kit。用户实际 Maya 主窗口外观仍待验收。
- 48 节点、60 连线，120 次中键平移和 120 次真实鼠标节点拖动，离屏 Qt dispatch + viewport repaint + event processing；同机原 0.1.7-dev p95：Qt5 拖动 8.69ms / 平移 7.68ms、Qt6 拖动 7.81ms / 平移 6.44ms；0.1.8-dev 最后三轮 Qt5 拖动 2.33–3.04ms / 平移 2.27–3.47ms、Qt6 拖动 3.48–4.43ms / 平移 2.76–3.57ms。不是生产 Maya 真实帧率；实机拖动仍待复验。复现工具 tests/canvas_performance_probe.py。
- 节点拖动 650ms 暂停草稿自动写入，释放后恢复；只更新相邻连线，避免拖动途中的端口查找、重复背景/文字绘制。原始源场景和用户配置未触碰。


## Unreleased · 内置示例与通用 FBX（0.1.7-dev）

- Maya2024/2025 自带 Qt 双端各 220 项单测通过，9 组离屏 UI 回归，包括图形手势、菜单箭头、版本显示、模板筛选、热重载、几何缩放及三个工作层。示例不自动写入保存库，未填参数预检拒绝。
- 六个 DCC 模板全数通过编译预检（提供合成输入时），37 个内置清单摘要验证通过，已有锁定模块摘要不变。
- 双 Maya 实际合成场景：全量 FBX 后再次导入，确认两模型、NTSC 1001–1003 帧和位移值 1/3/5；同一示例的指定相机 PNG ZIP 有三张不同且解码验证的图像，源文件 SHA256 始终不变。此次新模板的 Blender 执行路径仅做编译预检，未运行原生 Blender。
- 本地源文件与运行时均为隔离副本；交互式 Maya 主窗口的真实视觉验收仍待用户确认，不改 UI Kit 源码。


## Unreleased · 画布视觉与手势（0.1.6-dev）

- 两套实际 Maya 自带 Qt（2024/PySide2、2025/PySide6）离屏：215 项单测各通过；图形对象生命周期、真实拖放/连线、组合模块、垂直几何与热重载回归通过。
- 画布单独回归：每套 Qt 20 次中键平移、100 次取消与下拉交替手势，匹配/错类型/已占用拒绝、鼠标滚轮锚点、三主题绘制，均检查原节点坐标与连接不被导航改写。
- 用户新增 QListView.paintEvent(QGraphicsSceneMouseEvent) 堆栈指向 UI Kit 1.6.1 的 liquid.py:528。端口拖线已迁移至 QGraphicsView 的原生鼠标事件入口，未修改 vendored Kit 或屏蔽异常；同进程热重载前后各 8 次下拉显示、点击画布、拖线、重新显示的隔离 Qt 回归无异常。原始 Maya 主窗口事件错配未能独立重现，尚不能认定已修复；真实宿主仍需验收。


## Unreleased · 垂直窗口与连线生命周期

- 已确认用户源码 v0.1.4-dev；日志所示 QGraphicsPathItem 已删除异常，在旧 Qt5 合成删除场景三次复现。新版本采用值类型路径绘制，双 Qt 各 120 次移动、真实鼠标点击/拖线、15 次旧端口释放、Escape/隐藏/清除通过。
- 双 Qt 纵向压力：1095×1254 尺寸逐步缩至 600/500/440，模块列表和属性区高内容仍通过滚动到达，底部执行和属性应用保持可用；窗口超高守卫与恢复大小入口验证通过。双 Qt 各 100%/125%/150% 隐藏原生窗口缩放移动通过。
- 实际可见用户 Maya 标题栏拖动的完整触发顺序仍待实机确认，可通过工具菜单复制窗口诊断。
- 双 Maya 各 215 项单测；原图式、模块封装、快速运行和开发热重载等 Qt 回归通过。

## Unreleased · Maya 开发者重载

- 双 Maya Qt5/Qt6 隔离窗口验证：执行中拒绝重载，关闭后释放旧 Qt 窗口，同进程重新导入核心并恢复草稿，UI Kit 实例保持不变；切换目录、Kit 变化时失败保护。同进程模拟修订号文件更新、保留旧字节码时间戳与长度后，仍重新导入新代码；生产 Maya 主窗口拖拽重载待实机验证。

## Unreleased · 三层编排与移动尺寸

- Windows Maya2024/2025 各 215 项单测及 11 个隔离 Qt 脚本通过；包括已保存工作流并发核对、模块工坊、真实节点连接、快速运行预检和草稿恢复。
- 双 Maya 实际子进程：将基础命令封装成场景预处理和资产导出两个模块，连接四类端口，保存工作流、从运行库执行，ABC/CSV 两份产物核对成功，源场景 SHA 不变；重复运行时识别输出冲突。
- 真实隐蔽 Win32 窗口移动测试：双 Qt 各 100%/125%/150% 模拟均匀缩放，稳定移动、长状态与隐藏页面压力验证；实际可见 Maya 标题栏及混合 DPI 显示器尚待实机。详见 [尺寸回归](WINDOW_GEOMETRY.md)。
- 不修改用户正式安装、配置或场景。

## Unreleased · 单窗口与纯色主题

- Maya2024/2025，双 Qt 各 213 项单测通过；各 9 个实际 Qt 脚本通过，包括原生入口单例、三主题切换、节点/顺序草稿独立保存、日志、拖放、模块中心、引用选择与批量队列。
- 新单窗口 960×680 与 800×580 合成布局验证通过；真实生产 Maya 主窗口尚待用户视觉确认。
- 内置 UI Kit 1.6.1 使用独立 Release ZIP 的包内容（不修改安装中的配置）。

## Unreleased · 运行时目录规范化

- Windows Maya 2024 / Maya 2025：各 212 项单测通过。Qt5 / Qt6 隔离宿主窗口、模块中心、精确选择、队列拖放和持久化验证通过。
- Maya 2024 + Blender 5.2、Maya 2025 + Blender 5.0：实际 Qt 队列各六项导出，暂停、回执恢复、取消、源文件摘要保护通过；Blender 原生批处理各四项实际任务。
- 两版 Maya：合成 MA/MB 场景引用替换、精确 ABC 回读和帧时间验证通过。
- 两套 DCC 组合：后台相机预览 ZIP、移动帧回读、帧率与 MP4 验证通过；不是交互式真实视口拍屏。
- 内置 36 项模块清单及索引摘要不变；旧开发快照产生的队列、流程和模块数据在隔离副本中验证未被改写。开发阶段不承诺旧 CLI 或 Add-on 兼容。
- 当前 Add-on ZIP 构建与完整性检查通过。生产主窗口、真实绑定、生产网络盘及超大文件负载仍待实测。

# 验证记录 · v1.10.0

> Historical validation / candidate record. The old standalone ABC UI, single-job Qt editor and old launch/installer files were later removed; see [current architecture](ARCHITECTURE.md) and [migration](STRUCTURE_MIGRATION.md). Historical commands refer to their original release, not the current tree.


测试源为新建合成场景和临时目录，不访问实际项目资产、生产 Maya 主窗口或个人配置。

## 已验证

| 场景 | 环境 | 结果 |
| --- | --- | --- |
| 全部导出/配置/队列/安装/更新与通用契约 | Windows Maya2024 mayapy（Python 3.10.8 / PySide2 5.15） | 221 项 × 3 轮通过 |
| 同一套回归 | Windows Maya2025 mayapy（Python 3.11.4 / PySide6 6.5） | 221 项 × 3 轮通过 |
| 原 Maya Qt 界面布局、窄屏 8 页、精确选择持久化、拖拽队列、工具架与回调 | 两套真实 Qt，offscreen | 通过 |
| UI Kit 内置 1.5.4、REST/备用清单、下载、验证、激活、重启、损坏回退、内置回退和配置哨兵 | 两套真实 Qt，受控 HTTP | 通过 |
| 原 Maya 精确 Alembic 选择、CSV 前后台、引用替换与源 SHA | Maya2024/2025 独立 mayapy | 通过 |
| 新通用 Maya CLI：独立 mayapy 子进程，ABC/Hair FBX/CSV/ZIP，文件回读 | Maya2024/2025 | 通过；ABC 仅指定模型，CSV 1001–1003 逐帧值，Hair FBX 含指定关键帧范围，ZIP 完整，源文件摘要不变 |
| 新通用 Blender CLI：独立 Blender 子进程，ABC/FBX/ZIP，文件回读 | Blender 5.0.0、5.2.0 LTS | 通过；父节点位移 10，目标世界位移 101–103 帧为 [11, 14]，同父非选兄弟 mesh 不进入结果，ZIP 完整、源 SHA 不变、重名拒绝、缺失目标不输出 |
| 无 DCC/Qt 的任务契约、扩展适配器、无覆盖及发布冲突/不支持硬链接失败保护 | 普通 Python | 8 项通过 |

Blender FBX 导入器默认带 1 帧偏移。测试显式 `anim_offset=0.0` 回读源时间轴，避免将导入器偏移误当成导出错误；两版 Blender 均通过非零起始帧回读。

内置 UI Kit 是公开 v1.5.4 正式 ZIP，提交 `a1720f5e7149b289f72762ac41c06e07e52465a4`，SHA256 `9efe4a61443fe569b67d2011145ea1bd7489ff6758c90d35bb1532af08d00d0d`。下载后通过原工作台更新器的双 Qt 清单规则与包接口/摘要检查，未修改 vendored 内容。

## 复现

普通 Python：`python -m unittest discover -s tests -p test_runtime.py`。

使用独立 mayapy，设置隔离的 MAYA_APP_DIR 与 QT_QPA_PLATFORM=offscreen，在项目目录运行：

```bash
mayapy -m unittest discover -s tests -p "test_*.py"
mayapy tests/qt_layout_smoke.py
mayapy tests/qt_adapter_smoke.py
mayapy tests/qt_queue_drop_smoke.py
mayapy tests/qt_style_smoke.py
mayapy tests/ui_wiring_smoke.py
mayapy tests/kit_update_qt_smoke.py
mayapy tests/maya_abc_selection_smoke.py
mayapy tests/maya_csv_smoke.py
mayapy tests/maya_reference_swap_smoke.py
mayapy tests/maya_runtime_smoke.py
```

另设置 `ABC_TEST_FALLBACK=1` 重跑 kit_update_qt_smoke，验证备用清单路径。

```bash
blender --background --factory-startup --disable-autoexec --python-exit-code 17 --python tests/blender_runtime_smoke.py
```

## 尚未验证

- 生产 Maya docked 窗口、真实绑定与 40GB 级输出压力测试。
- 真实网络盘是否支持硬链接；通用任务必须在支持独占硬链接的输出文件系统工作，不支持时明确拒绝。原 Maya 工作台行为未改。
- macOS/Linux 原生 Maya、Blender 实际宿主运行及其他版本（跨平台契约 CI 独立运行，首次远端 CI 状态待观察）。
- Blender 复杂骨架/毛发/粒子与生产资产；当前已验证普通 mesh 动画的 ABC/FBX 和层级位置。
- Blender 原生界面、跨宿主队列/进度/断点与通用引用替换尚未实现；不能将 Maya 原界面能力等同于所有宿主能力。
