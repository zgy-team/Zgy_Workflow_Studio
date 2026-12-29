# 工作台模块标准与安装目录

模块不是任意 Python 插件。工作台运行的是**可信本地执行器 + 版本化 JSON 声明**；组合流程与公共分享只描述固定依赖、类型、绑定和连接。

## 0. 随应用提供的复合示例

复合示例使用原有 Graph Composite schema 2（非新增执行器），保存在 `workflow_studio/modules/<DCC>/zgy.sample.<DCC>.<ID>/<版本>/manifest.json`，由独立固定摘要的 `samples-index.json` 发现。原基础命令 `index.json` 和全部旧摘要不变。核心 Registry 默认只加载基础命令与工作流明确嵌入的清单；编辑器/MCP 通过 `authoring_registry()` 额外合并内置复合示例，且不占用私有模块容量。不自动写入用户模块库；保存或嵌套工作流时仅固定必要依赖。编辑结构则创建新的本地版本/模块，不改示例身份。示例内不包含任何用户路径、对象名称或场景内容。

`python tools/build_sample_composites.py` 校验示例可确定性再生成；`--write` 仅创建新的版本清单、追加新索引条目，拒绝覆盖旧版本。新增版本后维护者明确更新示例信任根并通过完整回归。

## 1. 内置模块

项目随包发布下列目录，不使用用户配置目录建立内置模块，也不扫描目录寻找 Python：

```text
workflow_studio/modules/
    index.json
    maya/<module-id>/<version>/manifest.json
    blender/<module-id>/<version>/manifest.json
    common/<module-id>/<version>/manifest.json
    legacy/<module-id>/<version>/manifest.json
```

例如 `workflow_studio/modules/maya/builtin.maya.export.abc/1.0.0/manifest.json`。四个分类：

- `maya`、`blender`：DCC 独立，ID 与唯一宿主一致，不把不同软件的实现硬合并。
- `common`：真正共用、无需 DCC 原生 API 的操作；依赖图决定实际运行宿主。
- `legacy`：已发布的旧通用 ID，仅为旧工作流和历史公开组合保留精确身份，不显示为新卡片。

### 声明结构

内置 `manifest.json` 严格包含以下字段：

| 字段 | 说明 |
|---|---|
| `schema` | 声明版本，当前为 1 |
| `dcc` | 上述真实分类 |
| `availability` | `implemented` 或 `planned`，与执行器状态一致 |
| `sha256` | `spec` 的 canonical JSON SHA-256；与 index 和旧 ModuleSpec 锁完全一致 |
| `spec` | 原 ModuleSpec 的全部字段 |

`spec` 的字段为 `module_id`、`version`、`label`、`description`、`category`、`hosts`、`inputs`、`outputs`、`parameters`、`executor`、`capabilities`、`implemented`、`format_id`、`suffix`。其中：

- 端口：`{"name":"scene","artifact":"Scene","required":true}`，artifact 必须属于当前类型系统，端口名唯一。
- 参数：`{"key":"frames","kind":"frames","label":"帧范围","default":null,"description":"","parameterize":true}`；kind、default 和是否透传均有校验。
- executor 必须是代码中已审核的固定标识，例如 `context.selection`、`export.cli`、`capture.cli`。业务执行器仍位于可信的工作台/适配层（`workflow_studio/runtime/adapters/` 等），不是文件路径、URL 或可导入的外部代码；planned 声明不允许执行。
- capabilities 是受控能力集合，例如 scene.read、selection.read、artifact.write；不接受任意自定义命令或权限字符串。

完整例子直接查看该 ABC 内置 manifest。所有字段为严格数据，不得添加 Python、Shell、插件 DLL、动态 import、脚本 URL 或不受控 executor。

### 可信索引与版本演进

`index.json` 是显式 allowlist，记录有序的 `ref`（ID@version）、`dcc`、`sha256`。它的 canonical SHA-256 固定于 `workflow_studio/catalog.py` 的 `BUILTIN_INDEX_SHA256`。启动时只读取这份索引与明确列出的文件，核对 DCC、精确 digest、端口/参数 schema、executor/可用性；未列出的文件不加载、不执行。完整检查一次后缓存受信任的快照，每次 Registry 构建独立的 spec/可变默认值副本，不随画布拖节点重复读取 manifest 文件。修改磁盘文件不会热加载；重启才重新校验。

发布后不修改已有 ID/version 的 spec 与 SHA：如果行为、接口、权限或参数语义发生变化，增加版本目录、保留历史声明，并显式追加 index 条目。开发者审查新声明和实现后再更新信任根：

```python
from workflow_studio.catalog import digest
# digest(spec) 使用 UTF-8、排序 key、紧凑 JSON、禁止 NaN。
# 对应 manifest.sha256、index.entries 的 sha256、BUILTIN_INDEX_SHA256 必须一致。
```

执行只读验证：

```sh
python tools/verify_builtin_catalog.py --refs
python -m unittest discover -s tests -p test_module_standard.py
```

首轮迁移直接冻结原 33 个已公开 ModuleSpec 的 hash 与顺序，公共组合依赖锁不变。2.1.0 再冻结两项已发布镜头预览声明，追加 Maya 引用替换 1.1.0；新发布也应维持全部历史锁；用户已有工作流无需为目录重构重新保存。

## 2. 本地安装目录（每项目独立）

默认项目内：**`config/workflow_studio/module_library/`**。独立 Qt、Maya 和 Blender 使用同一套数据契约，调用方也可指定单独的项目配置根，绝不复制业务配置到全局目录或 C 盘其他用户目录。

```text
config/workflow_studio/
    .modules.lock                      # 同一项目统一进程锁
    modules.json                       # 旧版聚合文件，原样保留，不再写入
    module_library/
        index.json                     # 唯一原子提交点
        maya/<module-id>/<version>/manifest.json
        blender/<module-id>/<version>/manifest.json
        common/<module-id>/<version>/manifest.json
        multi/<module-id>/<version>/manifest.json
        legacy_backup/<sha256>/modules.json # 首次迁移的原始字节快照（若旧文件存在）
    graph/<host>/workspace.json        # 独立画布草稿
```

例如 `config/workflow_studio/module_library/maya/zgy.maya.abc-delivery/1.0.0/manifest.json`。安装版本的 manifest 保持原来的 Composite schema 1（顺序组合）或 schema 2（图式组合）原样，不能添加字段破坏旧 SHA；DCC 信息位于目录和 index，并通过依赖闭包重新核对。Common 分组只用于真正共用的闭包，Multi 按实际多宿主依赖归类，不能通过目录名称冒充 Maya 或 Blender。

模块中心/共享链接/CLI 只从明确的公共 HTTPS index 下载经过审核、准确 ref+SHA 的数据清单，验证全部依赖。下载的 JSON 不启动执行器，更不下载或自动执行 Python。安装生成不可变版本目录；同一 ref 不接受另一哈希。新版本并列保存，已安装工作流仍使用原依赖锁，升级需要显式选择。暂停或退出旧宿主窗口后再更新同一项目。

### 旧版配置安全迁移

1. 旧 `modules.json` 存在而新 index 不存在时，打开工作台只读原文件，验证 schema、全部依赖和图组合，不创建新目录、不写盘、不联网。
2. 首次显式保存/安装/封装时，在相同 `.modules.lock` 下比较旧文件 SHA 和新 index 状态；先以原始字节（包括 BOM 和格式）保存不可变备份，再暂存每个准确版本的 manifest，校验复用的同 digest 版本；最后原子替换 index。
3. 原 `modules.json` 不重写、不重命名、不删除；备份文件额外保存迁移时的原始字节。中断可能留下未被 index 引用的完整不可变目录，但不会被扫描安装。下次只复用相同 ref+SHA 的已验证目录。
4. index 已存在时，旧文件突然变化、消失、另行生成，或备份/manifest/index 摘要不匹配、目录伪 DCC、路径穿越、符号链接/Windows 重解析点，均明确报错，停止保存，不重写任何历史数据。若旧软件后来改写旧文件，应先停用旧软件，保留 index、备份目录及改写后原文件，再按固定 ref+SHA 核对和人工合并；不要用旧文件覆盖新的库或清除 index。
5. 同一项目只有一个统一 OS 文件锁，加载指纹同时包含 index 与 legacy 摘要；多个进程并发写、未刷新旧窗口、版本被其他客户端修改时明确拒绝，重新加载后再编辑。文件锁随进程关闭释放。当前不提供自动清除历史版本或未索引文件的行为。

### 更新与分享边界

内置模块更新随工作台版本发布；用户安装模块走官方公共 registry 目录；UI Kit 更新走自己的独立通道。三者不互相覆盖。私有组合、草稿、场景绑定、真实路径、对象名、输出配置、队列和恢复点都保留在项目中，不随模块共享上传。发布公共图式模板只生成待审查 GitHub PR 草稿，必须显式选择模板许可证，并经审核进入官方目录后，带准确版本与 SHA 的分享链接才可安装。公共 HTTPS 与 SHA-256 能表明文件与官方审核目录匹配，不等同于独立签名系统。

## 3. 验收基线

新增专项覆盖旧 33 hash/order、公库现有模板、可信 index/manifest、未知文件不执行、DCC/路径/伪 executor、只读迁移、历史备份、旧客户端写入冲突、不可变版本、孤儿恢复和实际跨进程锁。Qt5/Qt6 实际画布入口覆盖共享链接安装旧版、同时保留新版、封装图模块、重开复原，以及旧客户端改写时停止保存。生产场景和用户原配置不参与测试。
