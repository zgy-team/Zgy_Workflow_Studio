
# 本机只读桥接协议 v1

本协议仅用于独立工作台读取用户主动连接的本机 DCC。不是远程脚本接口、不负责执行工作流、不允许场景写入。Python 客户端和未来桌面外壳的核心服务均从 runtime/bridge 导入，不直接依赖宿主 SDK。

## 公开客户端契约

| API | 行为 |
| --- | --- |
| ConnectionHub.attach(pairing_code, expected_host=None) | 显式配对，返回本地 connection ID，新的配对替换同一 endpoint 旧会话 |
| ConnectionHub.list_connections() | 返回无凭据的 id、host、dcc_version、endpoint_id、capabilities 与 state |
| ConnectionHub.snapshot(connection_id) | 返回严格类型校验的 SceneSnapshot，使用 document() 获取 JSON 数据 |
| ConnectionHub.inspect_scene(connection_id, snapshot) | 仅声明 scene.report 的 Blender，基于刚读取的 SceneSnapshot 执行一次只读数量报告，不生成文件 |
| ConnectionHub.check_targets(connection_id, snapshot, checks) | 仅声明 scene.target-check 的 Blender，基于同一快照绑定核对固定 FBX / OBJ 精确名称资格 |
| ConnectionHub.ping(connection_id) | 核对当前会话是否还可用 |
| ConnectionHub.disconnect(connection_id) | 丢弃客户端会话，不关闭对方 DCC 或其监听器 |
| ConnectionHub.close() | 清除本客户端所有连接 |

配对码只通过用户明确操作取得，不自动发现其他进程，不持久化、不进入日志。各宿主显式停止连接才关闭监听。新桌面端应让受控 Python sidecar 管理配对码；不要把配对码暴露给不可信网页、日志、模块清单或分享文件。

## 传输与消息命名

- 固定 IPv4 环回、随机端口。长度前缀 JSON，单帧最多 128 KiB；连接、收包及宿主读取都有独立超时。
- 每次本机连接使用新的随机挑战；请求与响应分别认证，拒绝重复 JSON 字段、未知字段、超限数据、协议版本差异和未配对请求。无反序列化 Python 对象接口。
- 基础操作仅 hello、ping、snapshot；仅明确声明 scene.report 的 Blender 支持追加 inspect；声明 scene.target-check 的 Blender 才支持 check_targets。每次请求必须有 request_id，hello 不接受旧会话；其他操作需要当前 session_id，重复 ID 拒绝。连接器重启生成新的 endpoint_id 和配对身份。
- 公开错误状态为 protocol（协议不兼容）、session（会话过期）、duplicate（重复请求）、busy（宿主忙）、host_read（读取失败）、closed（已停止）、disconnected（客户端连接失败）、bad_request（格式无效）、auth（认证失败）、scene_changed（场景摘要已变）、report_limit（超出实时检查上限）。错误不附带配对材料或堆栈；传输断开不伪装为最新场景。

握手结构（略去内部认证数据）：

    {
      "host": "maya",
      "dcc_version": "2025",
      "capabilities": ["scene.snapshot", "connection.ping"],
      "endpoint_id": "<host-instance-id>"
    }

真实场景快照结构：

    {
      "scene_id": "<scene-session-id>",
      "name": "Untitled Maya scene",
      "path": "",
      "dirty": true,
      "mode": "maya",
      "frame": 1002.5,
      "playback": [1001.0, 1120.0],
      "fps": 30.0,
      "selection": ["|Character|Body"],
      "selection_count": 1,
      "selection_truncated": false
    }

未保存场景的 path 为空；dirty 允许 null 表示宿主无法确认；帧数允许小数和负数。选择列表保留精确名称，最多 256 项且总字节有界，超过范围的名称省略而不是伪造截断后的对象名。selection_count 与 selection_truncated 明示是否完整。新建、打开、切换有效场景或文件路径改变更新 scene_id。Maya/Blender 的实际选择名称遵循各自宿主规则，不互相转换。

## 扩展约定

新增类别不得改变 v1 已确认的字段和语义。在线执行属于独立后续协议与能力扩展，应设计 scene/plan binding、实际预检、事务/回执、取消和结果未知恢复；不能将脚本内容作为 payload 或沿只读接口开放写操作。新 DCC 只添加其宿主适配器，复用受控服务与客户端。


### B2 有限当前场景数量报告（Blender）

只有已验证的 Blender 适配器握手追加固定 `scene.report` 能力；Maya 仍为原只读快照。
旧 hello/ping/snapshot 消息形状不变。inspect 请求需要既有精确 session_id/request_id，
另外仅允许 `binding={host,endpoint_id,scene_id,snapshot_sha256}`；摘要来自先前完整
SceneSnapshot 的 canonical JSON，不含用户提供的程序、对象查询表达式、路径或参数。
服务在宿主主线程中先读取并核对该摘要，再读当前活动 Scene 的有界数量，最后核对摘要；
变更则拒绝并要求用户主动重新读取，不自动重发。摘要仅覆盖快照已公开的上下文，不是
全部场景内容的版本或强事务 CAS；报告是执行当时的实时读取。

返回严格 schema1 数据：
`{schema,host,endpoint_id,scene_id,snapshot_sha256,meshes,cameras,armatures,libraries,fps,playback}`。
四个数量都是非负整数，只读活动场景的对象（不排序、不传名称清单）；对象上限10000，
超限明确拒绝。帧率和播放范围须与绑定快照一致。不更改当前帧、选择、保存状态、对象、
场景文件；不输出报告文件、不执行节点图/MCP/任意命令。

沿用原有单一主线程读取队列、2.5 秒宿主等待和固定环回认证。超时或停止连接取消未执行
的请求；已进入宿主 SDK 的同步只读调用不能承诺中途取消，迟到结果不返回为成功。
旧会话、重复请求、错误身份拒绝；用户看到完成/拒绝/宿主忙/断开，不推断未知结果。
实际隔离 Blender 合成场景和主线程泵已验；真实交互 GUI、Maya 报告、跨主机写入未验。

兼容提醒：新版 Blender 连接器明确公布新增 scene.report 能力；旧版工作台
的严格 v1 客户端仅接受旧的两项能力，可能拒绝配对。更新 Studio 与 Blender
连接器到同一开发修订后使用；新版 Studio 仍支持只发布旧能力的连接器，
只允许原快照，不静默降级执行检查。绑定摘要仅为已读取场景上下文（名称、
时间、选择等）的精确核对，不是整份场景几何/任意内容的版本哈希。


## 固定 Blender 目标资格检查（仅本机只读）

新增明确能力 `scene.target-check`，仅 Blender 原生主线程适配器公布。固定操作 `check_targets` 除当前端点/场景/快照摘要绑定外，接受 `checks` 数组，每项仅有 `format`（严格 fbx 或 obj-snapshot）和 `name`（精确对象名），最多 128 个不同格式/名称组合，名称总字节 ≤32 KiB，单项沿用名称上限。无路径、通用 RPC、任意脚本或选择写入能力。固定回执逐项按原顺序返回格式、名称与状态（eligible、missing、hidden、unselectable、not_mesh；not_mesh 仅适用于 OBJ），不返回任意宿主异常文本。服务端主线程前后核对场景快照摘要，且必须为物体模式；客户端核对原请求精确绑定、数量、格式、名称、状态。新客户端仍识别旧快照/数量报告能力；旧客户端可能拒绝新增能力，请两端同步升级。

检查语义与当前场景 FBX / OBJ 执行器的对象解析一致：活动 view layer 精确查找、可见性、可选性、OBJ 网格要求。不进行实际选择、输出或时间求值，也不检测最终操作是否成功。选中对象未截断才能完整作为当前选择；明确名称可独立查询。摘要不是完整几何/可见性版本；每次检查实时计算，结果仅表示此次读取得到的资格，不代表以后仍然有效。禁止以其替代实际执行前的授权与验证。
