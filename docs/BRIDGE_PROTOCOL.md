
# 本机只读桥接协议 v1

本协议仅用于独立工作台读取用户主动连接的本机 DCC。不是远程脚本接口、不负责执行工作流、不允许场景写入。Python 客户端和未来桌面外壳的核心服务均从 runtime/bridge 导入，不直接依赖宿主 SDK。

## 公开客户端契约

| API | 行为 |
| --- | --- |
| ConnectionHub.attach(pairing_code, expected_host=None) | 显式配对，返回本地 connection ID，新的配对替换同一 endpoint 旧会话 |
| ConnectionHub.list_connections() | 返回无凭据的 id、host、dcc_version、endpoint_id 与 state |
| ConnectionHub.snapshot(connection_id) | 返回严格类型校验的 SceneSnapshot，使用 document() 获取 JSON 数据 |
| ConnectionHub.ping(connection_id) | 核对当前会话是否还可用 |
| ConnectionHub.disconnect(connection_id) | 丢弃客户端会话，不关闭对方 DCC 或其监听器 |
| ConnectionHub.close() | 清除本客户端所有连接 |

配对码只通过用户明确操作取得，不自动发现其他进程，不持久化、不进入日志。各宿主显式停止连接才关闭监听。新桌面端应让受控 Python sidecar 管理配对码；不要把配对码暴露给不可信网页、日志、模块清单或分享文件。

## 传输与消息命名

- 固定 IPv4 环回、随机端口。长度前缀 JSON，单帧最多 128 KiB；连接、收包及宿主读取都有独立超时。
- 每次本机连接使用新的随机挑战；请求与响应分别认证，拒绝重复 JSON 字段、未知字段、超限数据、协议版本差异和未配对请求。无反序列化 Python 对象接口。
- 允许操作仅 hello、ping、snapshot。每次请求必须有 request_id，hello 不接受旧会话；其他操作需要当前 session_id，重复 ID 拒绝。连接器重启生成新的 endpoint_id 和配对身份。
- 公开错误状态为 protocol（协议不兼容）、session（会话过期）、duplicate（重复请求）、busy（宿主忙）、host_read（读取失败）、closed（已停止）、disconnected（客户端连接失败）、bad_request（格式无效）、auth（认证失败）。错误不附带配对材料或堆栈；传输断开不伪装为最新场景。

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
