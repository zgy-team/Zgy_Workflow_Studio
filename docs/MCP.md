# AI / MCP 接入

工作流工作台提供独立的本地 stdio MCP 服务，适用于支持 MCP 的 AI 客户端。它让 AI 理解命令、搭建节点流程、检查连接与参数；不需要另外搭建服务器，也不需要在 Maya 中启动服务。

## 快速连接

1. 打开工作台「工具 → AI / MCP 接入」。
2. 默认只读；如果希望 AI 将设计暂存为草稿，勾选允许草稿。
3. 复制 JSON 或 Codex TOML 配置至对应客户端。重新连接后查看工具列表。
4. 请 AI 根据目标生成工作流并做静态检查。
5. 如开启草稿，进入画布「更多 → 导入 AI 草稿」，选择对应 JSON，配置实际路径，再使用工作台预检与运行。

需要普通 Python 3.8+（无需 Qt/Maya/Blender）。若 Python 不在 PATH 中，请把配置里的 command 换为该 Python 的完整可执行文件路径。不要使用 mayapy 来连接 MCP。

JSON 示例：
```json
{
  "mcpServers": {
    "zgy_workflow_studio": {
      "command": "python",
      "args": ["D:/Zgy_Workflow_Studio/mcp_workflow_studio.py"]
    }
  }
}
```

Codex TOML 示例：
```toml
[mcp_servers.zgy_workflow_studio]
command = "python"
args = ["D:/Zgy_Workflow_Studio/mcp_workflow_studio.py"]
```

额外增加参数 `--enable-draft-inbox` 才会启用独立草稿暂存工具；默认不开启。

## 能力范围

可用复合示例由 `studio_list_commands` 返回，`studio_describe_command` 提供固定 schema 2 模块清单。构建工作流时自动嵌入所用精确清单，静态检查沿内部叶节点展开；错误里的 `node_path` 表示组合实例与内部子节点路径。不会读取用户私有模块库或执行任何 DCC 操作。

| 工具 | 用途 |
| --- | --- |
| studio_list_commands | 按 DCC 查询可用基础命令、内置复合示例和计划中的能力 |
| studio_describe_command | 查询准确版本、端口、参数和命令/复合清单 |
| studio_list_workflows | 枚举内置示例 |
| studio_get_workflow | 获取内置工作流完整 JSON |
| studio_build_workflow | 组合有类型的节点与连接、自动布局 |
| studio_validate_workflow | 校验结构、参数与静态连接，返回待补项 |
| studio_development_contract | 获取模块开发与数据契约 |
| studio_stage_workflow | 可选：将校验后的 JSON 暂存到固定独立草稿目录 |

试试对 AI 说：“用 Maya 的场景入口、精确选择、帧范围、输出位置与选中 FBX 命令创建一份工作流，静态检查后说明我需要填写什么；不要执行。”

AI 只能操作标准工作流数据，不能读取任意场景文件、执行通用脚本、主动安装第三方模块或启动 DCC。草稿使用内容摘要命名，不覆盖已有工作流，不自动导入或运行。静态检查不等同于真实宿主预检：实际路径、权限、对象身份、DCC 程序以及磁盘空间仍由工作台核验。

开发新节点应遵循 [模块标准](MODULE_STANDARD.md)、使用独立 DCC 适配器并完成实际宿主测试，再经代码审核加入目录。后续优先丰富场景检查、时间轴与对象处理命令，完善工作流构建诊断。

协议使用 [MCP stdio](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning) 和 [工具规范](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)，兼容 2025-11-25 / 2025-06-18 / 2024-11-05 初始化方式。

当前场景工作流可向 studio_validate_workflow 传入 `execution_mode: current_scene` 和明确的 DCC。静态检查允许场景路径、对象清单与帧留空，由实际宿主运行时绑定。不会访问正在运行的 DCC，仍须在工作台进行当前场景预检。
