"""Opt-in local Web execution. The browser confirms plans, never supplies programs."""
from pathlib import Path
import os
import secrets
import subprocess
import threading
import time

from .authoring import RevisionConflict
from .graph import GraphWorkflow
from .web_queue import WebQueue, approval_digest, PUBLIC, MAX_ITEMS
from . import web_queue_recovery as recovery
from . import web_report_preview as reports
from . import web_artifact_integrity as artifacts
from .runtime.artifact_binding import ArtifactWitness
from .graph_compiler import compile_graph
from .graph_composite import flatten_graph
from .model import Registry
from .native_run import NativeWorkflowRun
from .web_run_history import RunHistory
from .runtime.model import ValidationError
from .runtime.task_profile import resolve_program
from .runtime.transform_report import validate_request as validate_transform_request


def _under(path, root):
    return path == root or root in path.parents


def _root(value):
    if not value or not Path(value).is_absolute() or not Path(value).is_dir():
        raise ValidationError("请指定一个已存在的绝对目录")
    path = Path(value).resolve()
    if path == Path(path.anchor):
        raise ValidationError("不能将整个磁盘设为执行目录")
    return path


def _inside(path, root):
    resolved = Path(path).resolve()
    if not _under(resolved, root):
        raise ValidationError("路径超出本次授权的目录：" + str(path))


def _signature(plan):
    # The revision binds parameters/graph; these fields additionally bind the
    # filesystem snapshot the user reviewed, including individual task inputs.
    return tuple((n.path, n.ref, n.source, tuple(n.artifacts), n.draft) for n in plan.nodes)


class WebExecution:
    """One active worker, ephemeral one-use approvals, retained latest ledger."""
    def __init__(self, authoring, source_root, output_root, executables):
        self.authoring = authoring
        self.source_root, self.output_root = _root(source_root), _root(output_root)
        if (_under(self.output_root, self.source_root) or _under(self.source_root, self.output_root)):
            raise ValidationError("输入和输出必须是彼此独立的目录")
        if not executables or set(executables) - {"blender", "maya"}:
            raise ValidationError("必须显式指定可信 Maya 或 Blender 可执行文件")
        self.programs = {}
        for host, name in executables.items():
            if not name or not Path(name).is_absolute() or not os.access(name, os.X_OK):
                raise ValidationError("宿主程序必须是可信的绝对可执行路径")
            self.programs[host] = resolve_program(host, str(name))
        self.runner = NativeWorkflowRun(authoring.directory / ".execution", managed_stage=True)
        self.history = RunHistory(self.runner.directory)
        self.queue = WebQueue(self.runner.directory)
        self.queue_id = self.batch_id = self._running_item = None
        self.queue_tail = []
        self.queue_fault = False
        self.batch_states = {}  # Only the last locally confirmed batch, never persisted.
        self.run_clock = None  # (run_id, monotonic start, optional monotonic end)
        self.lock = threading.RLock()
        self.artifact_verify_lock = threading.Lock()
        self.retry_ticket = None
        self.ticket = self.run_id = self.workspace = self.revision = None
        self.thread = None
        self.closed = False

    def _plan(self, host, graph):
        if host not in self.programs:
            raise ValidationError("本次未配置该宿主的可信程序")
        # Reject outside-root source/output paths, capture programs and reference
        # nodes before even invoking their ordinary authoring preflight helpers.
        # Graph composites with safe leaves are supported; old opaque sequential
        # composites are deliberately not an escape hatch into another executor.
        flat, _ = flatten_graph(graph)
        registry = Registry(flat.composites)
        prefix = "builtin." + host + "."
        tasks = {
            prefix + "export.fbx@1.0.0": ("export.cli", "fbx"),
            prefix + "export.obj-snapshot@1.0.0": ("export.cli", "obj-snapshot"),
            prefix + "inspect.transform@1.0.0": ("export.cli", "transform-report"),
            prefix + "inspect.timing@1.0.0": ("export.cli", "timing-report"),
            prefix + "inspect.scene@1.1.0": ("export.cli", "scene-report"),
        }
        if host == "blender":
            tasks["builtin.blender.inspect.mesh-budget@1.0.0"] = ("export.cli", "mesh-budget-report")
            tasks["builtin.blender.inspect.mesh-topology@1.0.0"] = ("export.cli", "mesh-topology-report")
            tasks["builtin.blender.inspect.mesh-material@1.0.0"] = ("export.cli", "mesh-material-report")
            tasks["builtin.blender.inspect.skin-coverage@1.0.0"] = ("export.cli", "skin-coverage-report")
            tasks["builtin.blender.inspect.armature-action@1.0.0"] = ("export.cli", "armature-action-report")
        contexts = {
            prefix + "scene.source@1.0.0": "context.scene",
            prefix + "context.frames@1.0.0": "context.frames",
            prefix + "context.selection@1.0.0": "context.selection",
            "builtin.context.output@1.0.0": "context.output",
        }
        for leaf in flat.nodes:
            inst = leaf.instance
            spec = registry.get(inst.ref)
            executor = getattr(spec, "executor", None)
            if inst.ref in contexts and executor != contexts[inst.ref]:
                raise ValidationError("内置上下文与授权执行器不一致")
            if inst.ref not in contexts and (executor, getattr(spec, "format_id", None)) != tasks.get(inst.ref):
                raise ValidationError("当前仅允许基础 FBX、指定帧 OBJ、场景检查、动画范围、对象变换采样、Blender 基础网格规模/拓扑/材质分配及其上下文节点")
            if executor == "context.scene":
                if inst.params["host"] != host:
                    raise ValidationError("场景与工作区宿主不一致")
                _inside(inst.params["source"], self.source_root)
            elif executor == "context.output":
                _inside(inst.params["directory"], self.output_root)
            elif executor in {"context.selection", "context.frames"}:
                continue
            elif inst.params.get("options") != {} or inst.params.get("zip"):
                raise ValidationError("后台导出不允许高级选项或 ZIP")
        plan = compile_graph(graph)
        if plan.conflicts:
            raise ValidationError("输出已存在，请更换名称；不会覆盖文件")
        # Re-check compiled tasks independently: in particular no arbitrary
        # options, external media tools, reference-replacement or custom code.
        for node in plan.nodes:
            if (node.ref not in contexts and node.ref not in tasks
                    or node.executor != (contexts[node.ref] if node.ref in contexts else tasks[node.ref][0])
                    or (node.draft is not None) != (node.ref in tasks)):
                raise ValidationError("此节点尚未开放 Web 后台执行：" + node.label)
            if node.source is not None:
                _inside(node.source.path, self.source_root)
            if node.draft is not None:
                d = node.draft
                fmt = tasks[node.ref][1]
                if d["host"] != host or d["formats"] != [fmt] or d["options"] != {}:
                    raise ValidationError("后台导出计划含未授权格式或选项")
                if fmt == "scene-report" and (d["targets"] or d["frames"] is not None):
                    raise ValidationError("场景检查报告只能读取整个已保存的场景，不接受对象或帧范围")
                if fmt == "armature-action-report":
                    from .runtime.armature_action_report import validate_request
                    validate_request(d["targets"], d["frames"])
                if fmt == "skin-coverage-report":
                    from .runtime.skin_coverage_report import validate_request
                    validate_request(d["targets"], d["frames"])
                if fmt == "mesh-material-report":
                    from .runtime.mesh_material_report import validate_request
                    validate_request(d["targets"], d["frames"])
                if fmt == "mesh-topology-report":
                    from .runtime.mesh_topology_report import validate_request
                    validate_request(d["targets"], d["frames"])
                if fmt == "mesh-budget-report":
                    from .runtime.mesh_budget_report import validate_request
                    validate_request(d["targets"], d["frames"])
                if fmt == "transform-report":
                    frames, targets = d["frames"], d["targets"]
                    if not (isinstance(frames, (list, tuple)) and len(frames) == 2
                            and all(type(value) is int and abs(value) <= 1000000 for value in frames)
                            and isinstance(targets, (list, tuple)) and targets
                            and all(isinstance(name, str) and name.strip() for name in targets)):
                        raise ValidationError("对象变换采样需要明确的对象清单与整数起止帧（±1000000）")
                    validate_transform_request(targets, frames)
                if fmt == "timing-report":
                    frames = d["frames"]
                    if d["targets"] or (frames is not None and not (
                        isinstance(frames, (list, tuple)) and len(frames) == 2
                        and all(type(value) is int and abs(value) <= 1000000 for value in frames)
                        and frames[0] <= frames[1]
                    )):
                        raise ValidationError("动画范围报告不接受对象；自定义范围需要有序的整数起止帧（±1000000）")
                if fmt == "obj-snapshot":
                    frames = d["frames"]
                    if not (d["targets"] and frames and len(frames) == 2 and frames[0] == frames[1]):
                        raise ValidationError("指定帧 OBJ 需要明确的网格对象和单帧范围")
                _inside(d["source"], self.source_root)
                _inside(d["output_dir"], self.output_root)
        for a in plan.outputs:
            _inside(a.path, self.output_root)
        return plan

    def _history_page(self, req):
        with self.lock:
            if self.closed:
                raise RuntimeError("后台运行服务已关闭")
            ids, next_cursor = self.history.page(req.get("limit", 10), req.get("cursor"))
            live = (self.run_id, self.workspace, self.revision, self.runner.state)
        # Read bounded receipts outside the worker lock: browsing old runs
        # should never delay cancellation or a child-process poll.
        items = []
        for ident in ids:
            if ident == live[0]:
                _, ws, rev, state = live
            else:
                try:
                    _, ws, rev, state, _, _ = self.history.read(ident)
                except (ValueError, OSError):
                    # One damaged receipt must not hide the other runs.
                    ws, rev, state = None, None, "unknown"
            items.append(dict(runId=ident, workspace=ws, revision=rev, status=state))
        return dict(api=1, ok=True, items=items, nextCursor=next_cursor)

    def _queue_view(self):
        doc = self.queue.read()
        items = [{key: item[key] for key in PUBLIC} for item in doc["items"]]
        # Only the owning process has live confirmation. An unverified claim
        # must never look like a fresh job after a crash or service restart.
        marked = self.history.marked_queue()
        for item in items:
            if item["runId"] and (item["id"], item["runId"]) == marked:
                item["canReconcile"] = True
            if item["status"] == "running" and (item["id"] != self.queue_id or self.queue_fault):
                item.update(status="unknown", message="需核实原运行，不会自动重发")
        batch = None
        if self.batch_states:
            by_id = {i["id"]: i["status"] for i in items}
            counts = dict.fromkeys(("pending", "running", "succeeded", "failed", "cancelled", "unknown", "removed"), 0)
            for ident, saved in self.batch_states.items():
                # An item can be removed or retried after this batch ends.
                # Never credit a later batch's work to the old confirmation.
                state = saved
                if self.queue_id and saved == "pending":
                    state = by_id.get(ident, "removed")
                counts[state] += 1
            batch = dict(total=len(self.batch_states), counts=counts,
                         active=bool(self.queue_id and not self.queue_fault))
        return dict(api=1, ok=True, batchProgress=batch, queueRevision=doc["revision"], items=items,
                    active=bool(self.queue_id and not self.queue_fault),
                    batchId=self.batch_id if self.queue_id and not self.queue_fault else None)

    def _digest(self, plan, graph, host):
        return approval_digest(plan, graph, host, self.programs[host], self.source_root, self.output_root)

    def _launch(self, graph, ws, rev, signature, *, queue_item=None):
        # Caller holds a history reservation. Native start only builds a
        # ledger; no child can launch before explicit polling under our lock.
        self.runner.start(graph, self.programs)
        self.run_id = self.runner.run_path.parent.name
        self.workspace, self.revision = ws, rev
        if _signature(self.runner.plan) != signature:
            raise RevisionConflict("准备启动时场景已变，请重新预检")
        self.report_entries = {}
        self.runner.artifact_witness = ArtifactWitness(self.run_id, ws, rev, self.output_root)
        self.history.bind(self.run_id, ws, rev, queue_item=queue_item)
        self.run_clock = (self.run_id, time.monotonic(), None)

    def _start_poll(self):
        self.thread = threading.Thread(target=self._poll, name="zgy-web-run", daemon=True)
        self.thread.start()

    def _checked_queue_plan(self, item):
        graph = GraphWorkflow.parse(item["graph"])
        plan = self._plan(item["host"], graph)
        if (self._digest(plan, graph, item["host"]) != item["digest"]
                or [str(o.path) for o in plan.outputs] != item["outputs"]):
            raise RevisionConflict("入队后场景、输出或授权环境已改变，请重新预检")
        return graph, plan

    def _retry_item(self, doc, req):
        if doc["revision"] != req["queueRevision"]:
            raise RevisionConflict("队列已变化，请刷新后重新预检")
        item = self.queue.item(doc, req["id"])
        if (item["status"] not in {"failed", "cancelled"} or self.history.protects_item(item)
                or any(i["status"] in {"running", "unknown"} for i in doc["items"])):
            raise RevisionConflict("只能重新预检明确失败或已取消的任务；待核实项不会重发")
        if len(doc["items"]) >= MAX_ITEMS:
            raise ValidationError("队列已满，请先移除旧项")
        graph, plan = self._checked_queue_plan(item)
        self.queue.check_destinations(doc, item["outputs"])
        return item, plan

    def _retry(self, req):
        if self.runner.busy or self.history.owned or self.queue_fault:
            raise RevisionConflict("请先结束当前运行并核实原任务")
        approval, self.retry_ticket = self.retry_ticket, None
        with self.history.exclusive():
            if self.history.blocked:
                raise RevisionConflict("后台仍有待核实任务，不能重新预检")
            if req["action"] == "queueReprepare":
                item, plan = self._retry_item(self.queue.read(), req)
                token = secrets.token_hex(24)
                self.retry_ticket = (token, item["id"], req["queueRevision"], time.monotonic() + 120)
                return dict(api=1, ok=True, id=item["id"], queueRevision=req["queueRevision"],
                            ticket=token, workspace=item["workspace"], revision=item["revision"],
                            host=item["host"], outputs=list(item["outputs"]), taskCount=len(plan.tasks))
            if (not approval or not secrets.compare_digest(approval[0].encode(), req["ticket"].encode())
                    or (req["id"], req["queueRevision"]) != approval[1:3]
                    or time.monotonic() >= approval[3]):
                raise RevisionConflict("重新入队确认已失效，请重新预检")
            with self.queue.edit(req["queueRevision"]) as doc:
                item, _ = self._retry_item(doc, req)
                doc["items"].append(dict(item, id=secrets.token_hex(16), status="pending",
                                         runId=None, message=""))
        return self._queue_view()

    def _launch_claim(self, item):
        graph, plan = self._checked_queue_plan(item)
        self._launch(graph, item["workspace"], item["revision"], _signature(plan), queue_item=item)
        with self.queue.edit() as doc:
            self.queue.item(doc, item["id"])["runId"] = self.run_id

    def _claim(self, doc, ident):
        item = self.queue.item(doc, ident)
        if item["status"] != "pending":
            raise RevisionConflict("不能重放非待运行项")
        item.update(status="running", message="已确认，正在重新预检")
        return item

    def _drive_claim(self, item):
        self.queue_id = item["id"]
        self._running_item = item
        try:
            self._launch_claim(item)
            self._start_poll()
        except Exception as exc:
            self.queue_tail = []
            # Child creation is confined to _poll; shutdown requests cancel
            # before polling, so a failed preflight cannot start a process.
            self._shutdown_after_launch_error()
            self._end_claim("failed", str(exc))

    def _start_queue(self, revision):
        self.history.reserve()
        try:
            with self.queue.edit(revision) as doc:
                if any(i["status"] == "running" for i in doc["items"]):
                    raise RevisionConflict("旧队列任务待核实，不能重新启动")
                pending = [i["id"] for i in doc["items"] if i["status"] == "pending"]
                if not pending:
                    raise ValidationError("没有待运行的队列项")
                first = self._claim(doc, pending[0])
            # Capture only IDs visible at this explicit confirmation. Neither
            # subsequent enqueues nor restart can extend the authorized batch.
            self.queue_tail = pending[1:]
            self.batch_states = dict.fromkeys(pending, "pending")
            self.batch_id = secrets.token_hex(16)
        except Exception:
            self.history.release()
            raise
        self._drive_claim(first)

    def _end_claim(self, status, message):
        if not self.queue_id:
            self.history.release()
            return
        try:
            with self.queue.edit() as doc:
                current = self.queue.item(doc, self.queue_id)
                if current["status"] != "running":
                    raise RevisionConflict("队列状态发生冲突，已停止")
                current.update(status=status, message=str(message)[:512])
                next_item = None
                if status == "succeeded" and not self.closed:
                    # Other clients may remove a pending item, but cannot add
                    # anything to this immutable per-confirmation ID list.
                    allowed = set(self.queue_tail)
                    next_id = next((i["id"] for i in doc["items"]
                                    if i["id"] in allowed and i["status"] == "pending"), None)
                    if next_id:
                        next_item = self._claim(doc, next_id)
        except Exception:
            self.queue_tail = []
            self.queue_fault = True
            return  # Retain the history guard; terminal state wasn't persisted.
        self.batch_states[self.queue_id] = status
        present = {i["id"] for i in doc["items"]}
        for ident in self.batch_states:
            if self.batch_states[ident] == "pending" and ident not in present:
                self.batch_states[ident] = "removed"
        self.queue_id = self._running_item = None
        if next_item:
            self.queue_tail.remove(next_item["id"])
            self._drive_claim(next_item)
        else:
            self.queue_tail = []
            self.batch_id = None
            self.history.release()

    def dispatch(self, req):
        shapes = {"prepare": {"workspace", "revision"}, "start": {"workspace", "revision", "ticket"},
                  "cancel": {"runId"}, "status": set(), "history": set(), "queue": set(),
                  "enqueue": {"workspace","revision","ticket"}, "queueStart": {"queueRevision"},
                  "queueReprepare": {"id","queueRevision"},
                  "queueReenqueue": {"id","queueRevision","ticket"},
                  "queueRemove": {"id","queueRevision"}, "queuePause": {"batchId"},
                  "queueReconcile": {"id","runId","queueRevision"}, "log": {"runId"},
                  "reportPreview": {"runId", "nodeIndex"},
                  "artifactVerify": {"runId", "nodeIndex"}}
        if not isinstance(req, dict) or type(req.get("api")) is not int or req["api"] != 1:
            raise ValidationError("不支持的执行协议")
        action = req.get("action")
        if not isinstance(action, str) or action not in shapes:
            raise ValidationError("未知执行操作")
        fields = set(req) - {"api", "action"}
        if not (fields == shapes[action] or action == "history" and fields <= {"limit", "cursor"} or (action == "status" and fields == {"runId"})):
            raise ValidationError("不支持的执行字段")
        if any(not isinstance(req[k], str) or not 1 <= len(req[k]) <= 256 for k in fields if k not in {"limit","nodeIndex"}):
            raise ValidationError("无效执行请求")
        if action == "history":
            return self._history_page(req)
        if action == "reportPreview":
            return reports.preview(self.history, req["runId"], req["nodeIndex"], self.output_root)
        if action == "artifactVerify":
            with self.lock:
                if self.closed:
                    raise RuntimeError("后台运行服务已关闭")
            # A single explicitly requested bounded digest at a time; do not
            # block status/cancel polling with unrelated historical checks.
            if not self.artifact_verify_lock.acquire(blocking=False):
                raise RevisionConflict("已有产物正在校验，请稍后重试")
            try:
                return artifacts.verify(self.history, req["runId"], req["nodeIndex"], self.output_root)
            finally:
                self.artifact_verify_lock.release()
        if action == "log":
            text, truncated = self.history.log_tail(req["runId"])
            return dict(api=1, ok=True, runId=req["runId"], text=text, truncated=truncated)
        with self.lock:
            if self.closed:
                raise RuntimeError("后台运行服务已关闭")
            if action == "queue":
                return self._queue_view()
            if action in {"queueReprepare", "queueReenqueue"}:
                return self._retry(req)
            if action == "queueReconcile":
                if self.runner.busy or self.history.owned or self.queue_fault:
                    raise RevisionConflict("后台服务仍在处理运行，不能接管；异常时请先重启服务")
                with self.history.exclusive():
                    recovery.reconcile(self.history, self.queue, req, self.source_root,
                                       self.output_root, self.programs)
                return self._queue_view()
            if action == "queuePause":
                if not self.queue_id or self.queue_fault or req["batchId"] != self.batch_id:
                    raise RevisionConflict("此批次不再运行，请刷新队列")
                self.queue_tail = []
                self.runner.cancel()
                return self._queue_view()
            if action == "queueRemove":
                with self.queue.edit(req["queueRevision"]) as doc:
                    item = self.queue.item(doc, req["id"])
                    if item["status"] in {"running","unknown"} or self.history.protects_item(item):
                        raise RevisionConflict("不能移除正在运行或待核实项")
                    doc["items"].remove(item)
                return self._queue_view()
            if action in {"status", "cancel"}:
                if action == "status" and (not self.run_id or req.get("runId", self.run_id) != self.run_id
                                           or ("runId" not in req and self.history.blocked)):
                    saved = self.history.read(req.get("runId"))
                    if saved:
                        return self._summary(*saved)
                if "runId" in req and req["runId"] != self.run_id:
                    raise ValidationError("找不到本次服务的活动运行")
                if action == "cancel":
                    self.queue_tail = []
                    self.runner.cancel()
                return self._status()
            if self.history.blocked or self.queue_fault:
                raise RevisionConflict("上次后台状态尚待人工核实，禁止重复启动")
            if self.runner.busy and action not in {"prepare","enqueue"}:
                raise RevisionConflict("已有工作流正在运行，请查看当前运行")
            if action == "queueStart":
                self._start_queue(req["queueRevision"])
                return self._queue_view()
            ws, rev = req["workspace"], req["revision"]
            if action in {"start", "enqueue"}:
                t = self.ticket
                if (not t or not secrets.compare_digest(req["ticket"].encode(), t[0].encode())
                        or (ws, rev) != t[1:3] or time.monotonic() >= t[3]):
                    raise RevisionConflict("预检确认已过期或已使用，请重新预检")
                self.ticket = None
            else:
                self.ticket = None
            with self.authoring.execution_snapshot(ws, rev) as (host, graph):
                plan = self._plan(host, graph)
                if action == "prepare":
                    ticket = secrets.token_hex(24)
                    self.ticket = (ticket, ws, rev, time.monotonic() + 120, _signature(plan))
                    return dict(api=1, ok=True, workspace=ws, revision=rev, host=host, ticket=ticket,
                                outputs=[str(a.path) for a in plan.outputs], taskCount=len(plan.tasks))
                if _signature(plan) != t[4]:
                    raise RevisionConflict("场景或导出计划已更改，请重新预检")
                if action == "enqueue":
                    self.queue.append(dict(id=secrets.token_hex(16), workspace=ws, revision=rev,
                        status="pending", runId=None, message="", host=host, graph=graph.document(),
                        digest=self._digest(plan, graph, host), outputs=[str(a.path) for a in plan.outputs]))
                    return self._queue_view()
                self.history.reserve()
                try:
                    self._launch(graph, ws, rev, t[4])
                    self._start_poll()
                except Exception:
                    self._shutdown_after_launch_error()
                    self.history.release()
                    raise
                return self._status()

    def _poll(self):
        # Poll independently of browser tabs; only the current thread owns this
        # run. Capturing the ID prevents a late thread from touching a later run.
        owner = threading.current_thread()
        while True:
            with self.lock:
                if self.thread is not owner or self.closed or not self.runner.busy:
                    return
                try:
                    index, plan = self.runner.index, self.runner.plan
                    self.runner.poll()
                    if self.runner.index > index and self.runner.ledger["nodes"][index]["state"] == "succeeded":
                        reports.capture(self.report_entries, index, plan.nodes[index], self.output_root)
                except Exception as exc:
                    self._interrupt(exc)
                    return
                if not self.runner.busy:
                    self._finish_polled()
                    return
            time.sleep(.12)

    def _shutdown_after_launch_error(self):
        # Keep launch-error handling and exception semantics unchanged.
        # A terminal duration is only credible when the worker has stopped.
        try:
            self.runner.shutdown()
        finally:
            if self.run_clock and self.run_clock[0] == self.run_id:
                if not self.runner.busy and self.runner.child is None:
                    self._stop_clock()
                else:
                    self.run_clock = None

    def _stop_clock(self):
        if self.run_clock and self.run_clock[0] == self.run_id and self.run_clock[2] is None:
            self.run_clock = (*self.run_clock[:2], time.monotonic())

    def _finish_polled(self):
        self._stop_clock()
        state, message = self.runner.state, self.runner.message
        if self._running_item is not None and state in recovery.VERIFIABLE:
            # poll()/shutdown() has reaped the child and verified the original
            # per-task receipt. Seal its resulting ledger before touching queue.
            try:
                if self.runner.busy or self.runner.child is not None:
                    raise ValidationError("后台子进程尚未确认结束")
                recovery.seal(self.history.directory, self._running_item, self.run_id, state,
                              self.runner.ledger, self.source_root, self.output_root, self.programs)
            except (OSError, ValueError, RuntimeError) as exc:
                state, message = "unknown", "原运行终态未能封存，不会重试：" + str(exc)
        if state == "succeeded":
            try:
                reports.seal(self.history.directory, self.run_id, self.report_entries, self.runner.ledger, self.output_root)
            except (OSError, ValueError):
                pass  # Optional inspection proof must never change the execution verdict.
            try:
                artifacts.seal(self.history, self.runner.artifact_witness, self.runner.ledger)
            except (OSError, ValueError):
                pass  # No witness means integrity unavailable, not execution failure.
        self._end_claim(state, message)

    def _interrupt(self, error):
        # A verifier/ledger error must not re-enter the failing poll() path.
        # Preserve the guard unless any worker has actually been reaped.
        child = self.runner.child
        if child is not None and child.poll() is None:
            try:
                child.kill()
                child.wait(timeout=5)
            except (OSError, TimeoutError, subprocess.TimeoutExpired):
                self.queue_tail = []
                self.queue_fault = True
                self.run_clock = None  # No confirmed terminal instant.
                self.runner.state = "unknown"
                self.runner.message = "无法确认后台进程已停止；禁止重试"
                return
        self._stop_clock()
        self.runner._cleanup()
        self.runner._finish("unknown", "运行状态无法验证：" + str(error))
        self._end_claim("unknown", self.runner.message)

    def _summary(self, run_id, workspace, revision, state, message, source_nodes):
        nodes = [dict(path=list(n["path"]), state=n["state"], ref=n["ref"], message=n["message"],
                      outputs=list(n["outputs"])) for n in source_nodes]
        tasks = [n for n in nodes if n["outputs"]]
        done = sum(n["state"] == "succeeded" for n in tasks)
        outputs = [path for n in tasks if n["state"] == "succeeded" for path in n["outputs"]]
        return dict(api=1, ok=True, runId=run_id, status=state, message=message, blocked=self.history.blocked or self.queue_fault,
                    workspace=workspace, revision=revision, elapsedSeconds=None, progress={"done": done, "total": len(tasks)},
                    outputs=outputs, receipt={"verified": state == "succeeded", "nodes": nodes}
                    if run_id else None)

    def _status(self):
        view = self._summary(self.run_id, self.workspace, self.revision, self.runner.state,
                             self.runner.message, (self.runner.ledger or {}).get("nodes", []))

        if self.run_clock and self.run_clock[0] == self.run_id:
            _, start, end = self.run_clock
            view["elapsedSeconds"] = int((time.monotonic() if end is None else end) - start)
        return view

    def close(self):
        with self.lock:
            self.closed = True
            self.retry_ticket = None
            self.ticket = None
            self.queue_tail = []
            try:
                self.runner.shutdown()
            except Exception as exc:
                self._interrupt(exc)
            if not self.runner.busy and not self.queue_fault:
                self._finish_polled()
            if self.queue_fault:
                # Do NOT clear the durable marker. Dropping this process lease
                # lets a restarted coordinator check a sealed terminal only.
                self.history.detach()
        if self.thread:
            self.thread.join(timeout=6)
