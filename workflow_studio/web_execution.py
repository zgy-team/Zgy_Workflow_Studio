"""Opt-in local Web execution. The browser confirms plans, never supplies programs."""
from pathlib import Path
import os
import secrets
import subprocess
import threading
import time

from .authoring import RevisionConflict
from .graph_compiler import compile_graph
from .graph_composite import flatten_graph
from .model import Registry
from .native_run import NativeWorkflowRun
from .web_run_history import RunHistory
from .runtime.model import ValidationError
from .runtime.task_profile import resolve_program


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
        self.runner = NativeWorkflowRun(authoring.directory / ".execution")
        self.history = RunHistory(self.runner.directory)
        self.lock = threading.RLock()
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
        approved_export = "builtin." + host + ".export.fbx@1.0.0"
        for leaf in flat.nodes:
            inst = leaf.instance
            executor = getattr(registry.get(inst.ref), "executor", None)
            if executor == "context.scene":
                _inside(inst.params["source"], self.source_root)
            elif executor == "context.output":
                _inside(inst.params["directory"], self.output_root)
            elif executor in {"context.selection", "context.frames"}:
                continue
            elif inst.ref != approved_export or inst.params.get("options") or inst.params.get("zip"):
                raise ValidationError("当前仅允许基础 FBX 及其场景、目录、选择和帧范围节点")
        plan = compile_graph(graph)
        if plan.conflicts:
            raise ValidationError("输出已存在，请更换名称；不会覆盖文件")
        # First verified slice: built-in FBX only. In particular no arbitrary
        # options, external media tools, reference-replacement or custom code.
        for node in plan.nodes:
            if node.executor not in {"context.scene", "context.output", "context.selection",
                                     "context.frames", "export.cli"}:
                raise ValidationError("此节点尚未开放 Web 后台执行：" + node.label)
            if node.source is not None:
                _inside(node.source.path, self.source_root)
            if node.draft is not None:
                d = node.draft
                if (d["host"] != host or d["formats"] != ["fbx"] or d["options"]
                        or node.ref != "builtin." + host + ".export.fbx@1.0.0"):
                    raise ValidationError("当前仅支持内置基础 FBX 导出，不支持高级选项、ZIP 或其他执行器")
                _inside(d["source"], self.source_root)
                _inside(d["output_dir"], self.output_root)
        for a in plan.outputs:
            _inside(a.path, self.output_root)
        return plan

    def dispatch(self, req):
        shapes = {"prepare": {"workspace", "revision"}, "start": {"workspace", "revision", "ticket"},
                  "cancel": {"runId"}, "status": set()}
        if not isinstance(req, dict) or type(req.get("api")) is not int or req["api"] != 1:
            raise ValidationError("不支持的执行协议")
        action = req.get("action")
        if not isinstance(action, str) or action not in shapes:
            raise ValidationError("未知执行操作")
        fields = set(req) - {"api", "action"}
        if not (fields == shapes[action] or (action == "status" and fields == {"runId"})):
            raise ValidationError("不支持的执行字段")
        if any(not isinstance(req[k], str) or not 1 <= len(req[k]) <= 256 for k in fields):
            raise ValidationError("无效执行请求")
        with self.lock:
            if self.closed:
                raise RuntimeError("后台运行服务已关闭")
            if action in {"status", "cancel"}:
                if action == "status" and (not self.run_id or req.get("runId", self.run_id) != self.run_id
                                           or ("runId" not in req and self.history.blocked)):
                    saved = self.history.read(req.get("runId"))
                    if saved:
                        return self._summary(*saved)
                if "runId" in req and req["runId"] != self.run_id:
                    raise ValidationError("找不到本次服务的活动运行")
                if action == "cancel":
                    self.runner.cancel()
                return self._status()
            if self.history.blocked:
                raise RevisionConflict("上次后台状态尚待人工核实，禁止重复启动")
            if self.runner.busy:
                raise RevisionConflict("已有工作流正在运行，请查看当前运行")
            ws, rev = req["workspace"], req["revision"]
            if action == "start":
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
                self.history.reserve()  # Exclusive across servers sharing this workspace.
                try:
                    self.runner.start(graph, self.programs)
                    self.run_id = self.runner.run_path.parent.name
                    self.workspace, self.revision = ws, rev
                    if _signature(self.runner.plan) != t[4]:
                        raise RevisionConflict("准备启动时场景已变，请重新预检")
                    self.history.bind(self.run_id, ws, rev)
                    self.thread = threading.Thread(target=self._poll, name="zgy-web-run", daemon=True)
                    self.thread.start()
                except Exception:
                    # No thread may poll until this lock is released.
                    self.runner.shutdown()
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
                    self.runner.poll()
                except Exception as exc:
                    self._interrupt(exc)
                    return
                if not self.runner.busy:
                    self.history.release()
                    return
            time.sleep(.12)

    def _interrupt(self, error):
        # A verifier/ledger error must not re-enter the failing poll() path.
        # Preserve the guard unless any worker has actually been reaped.
        child = self.runner.child
        if child is not None and child.poll() is None:
            try:
                child.kill()
                child.wait(timeout=5)
            except (OSError, TimeoutError, subprocess.TimeoutExpired):
                self.runner.state = "unknown"
                self.runner.message = "无法确认后台进程已停止；禁止重试"
                return
        self.runner._cleanup()
        self.runner._finish("unknown", "运行状态无法验证：" + str(error))
        self.history.release()

    def _summary(self, run_id, workspace, revision, state, message, source_nodes):
        nodes = [dict(path=list(n["path"]), state=n["state"], ref=n["ref"], message=n["message"],
                      outputs=list(n["outputs"])) for n in source_nodes]
        tasks = [n for n in nodes if n["outputs"]]
        done = sum(n["state"] == "succeeded" for n in tasks)
        outputs = [path for n in tasks if n["state"] == "succeeded" for path in n["outputs"]]
        return dict(api=1, ok=True, runId=run_id, status=state, message=message, blocked=self.history.blocked,
                    workspace=workspace, revision=revision, progress={"done": done, "total": len(tasks)},
                    outputs=outputs, receipt={"verified": state == "succeeded", "nodes": nodes}
                    if run_id else None)

    def _status(self):
        return self._summary(self.run_id, self.workspace, self.revision, self.runner.state,
                             self.runner.message, (self.runner.ledger or {}).get("nodes", []))

    def close(self):
        with self.lock:
            self.closed = True
            self.ticket = None
            try:
                self.runner.shutdown()
            except Exception as exc:
                self._interrupt(exc)
            if not self.runner.busy:
                self.history.release()
        if self.thread:
            self.thread.join(timeout=6)
