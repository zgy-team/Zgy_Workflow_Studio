"""Optional single-window trusted developer DCC reader, without WebView or IPC.

Tk owns local input only; one serial non-daemon worker owns the bridge. No DCC
credentials, scene names, paths or receipt IDs are sent to the result widget.
"""
import queue
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.companion_status import status
from workflow_studio.runtime.bridge.owner import HostViewOwner, RECEIPT_SECONDS
from workflow_studio.runtime.bridge.protocol import new_id
from workflow_studio.runtime.bridge.view_projection import validate_view

ACTIONS = frozenset(("pair", "read", "report", "fbx", "obj", "disconnect", "clear"))
LABELS = {"maya": "Maya", "blender": "Blender"}
ERRORS = {
    "invalid": "配对码或请求无效。请核对宿主与配对码。",
    "auth": "本机配对未通过。",
    "unpaired": "尚未连接宿主。",
    "session": "配对会话已失效，请重新连接。",
    "disconnected": "无法连接宿主，请核对连接器。",
    "busy": "宿主暂未响应，请稍后重新读取。",
    "stale": "读取已过期，请重新读取。",
    "scene_changed": "场景状态已变化，请重新读取。",
    "unsupported": "当前宿主不支持此只读操作。",
    "mode": "请切换 Blender 到物体模式，再重新读取。",
    "selection_truncated": "当前选择已截断，请缩小选择后重新读取。",
    "empty_selection": "当前场景没有选中的对象。",
}


@dataclass(frozen=True)
class PanelResult:
    status: str
    view: object = None
    host: str = ""
    report: bool = False
    targets: bool = False
    expires: float = 0.0


class PanelWorker:
    """Own every bridge operation and the read receipt on one private thread."""

    def __init__(self, *, clock=time.monotonic):
        self.clock = clock
        self.requests = queue.Queue(1)
        self.results = queue.Queue(1)
        self.stop = threading.Event()
        self.closed_ok = threading.Event()
        self.closed = threading.Event()
        self._admission = threading.Lock()
        self._outstanding = False
        self.thread = threading.Thread(target=self._loop, name="studio-host-panel", daemon=False)
        self.thread.start()

    def submit(self, action, *, host=None, code=None):
        # Fixed private UI actions, not an external command protocol.
        if self.stop.is_set() or action not in ACTIONS:
            return False
        if action == "pair":
            if host not in LABELS or type(code) is not str or len(code) > 128:
                return False
        elif host is not None or code is not None:
            return False
        with self._admission:
            if self.stop.is_set() or self._outstanding:
                return False
            try:
                self.requests.put_nowait((action, host, code))
                self._outstanding = True
                return True
            except queue.Full:
                return False

    def take_result(self):
        with self._admission:
            value = self.results.get_nowait()
            self._outstanding = False
            return value

    def request_close(self):
        with self._admission:
            self.stop.set()
            # Revoke already posted views even if the GUI has not read them.
            try:
                while True:
                    self.results.get_nowait()
            except queue.Empty:
                pass

    def _loop(self):
        owner = None
        host = ""
        report = targets = False
        receipt = None
        expires = 0.0

        def clear_receipt():
            nonlocal receipt, expires
            receipt = None
            expires = 0.0
            owner.forget_read()

        def send(op, body):
            try:
                return owner.dispatch(dict(nonce=owner.nonce, window=owner.window,
                                           id=new_id(), op=op, body=body))
            finally:
                body.clear()

        def project(message, view=None):
            with self._admission:
                if not self.stop.is_set():
                    self.results.put_nowait(PanelResult(message, validate_view(view), host,
                                                       report, targets, expires))

        try:
            owner = HostViewOwner(new_id(), new_id(), clock=self.clock)
            while not self.stop.is_set():
                try:
                    action, requested_host, code = self.requests.get(timeout=.05)
                except queue.Empty:
                    if receipt is not None and self.clock() >= expires:
                        clear_receipt()
                    continue
                try:
                    if self.stop.is_set():
                        break
                    if action == "clear":
                        clear_receipt()
                        project("已清空结果；重新读取后可进行检查。" if host else "未连接宿主。")
                        continue
                    if action == "disconnect":
                        clear_receipt()
                        result = send("disconnect", {})
                        host, report, targets = "", False, False
                    elif action == "pair":
                        # Explicit new pairing replaces old authority even if the new
                        # code is invalid. Do not leave a seemingly live old session.
                        clear_receipt()
                        host, report, targets = "", False, False
                        old = send("disconnect", {})
                        if not old["ok"]:
                            project("旧连接未确认清除，请关闭面板后重试。")
                            continue
                        if self.stop.is_set():
                            break
                        result = send("pair", {"host": requested_host, "pairing_code": code})
                        code = None
                    elif action == "read":
                        clear_receipt()
                        if not host:
                            project("请先连接宿主。")
                            continue
                        started = self.clock()
                        result = send("read", {})
                        if result["ok"]:
                            receipt = result["receipt"]
                            expires = started + RECEIPT_SECONDS
                    else:
                        if receipt is None or self.clock() >= expires:
                            clear_receipt()
                            project("读取已过期或未读取，请重新读取。")
                            continue
                        if action == "report":
                            if not report:
                                project("当前宿主不支持数量报告。")
                                continue
                            result = send("report", {"receipt": receipt})
                        else:
                            if not targets:
                                project("当前宿主不支持对象资格检查。")
                                continue
                            result = send("check_selected", {"receipt": receipt,
                                          "format": "fbx" if action == "fbx" else "obj-snapshot"})
                        if result["ok"] and result["receipt"] != receipt:
                            clear_receipt()
                            project("结果未确认，请重新读取。")
                            continue

                    if not result["ok"]:
                        clear_receipt()
                        message = ERRORS.get(result["error"], "只读操作未完成，请重新读取或连接。")
                        project(message)
                        continue
                    view = validate_view(result["view"])
                    if action == "pair":
                        host = view["host"]
                        report, targets = view["report"], view["targets"]
                        project("配对成功；点击读取当前场景。", view)
                    elif action == "disconnect":
                        project("已断开本机连接；宿主连接器仍可单独管理。")
                    elif self.clock() >= expires or receipt is None:
                        clear_receipt()
                        project("读取已过期，请重新读取。")
                    else:
                        project("只读数据已核对；有效期最多 30 秒。", view)
                finally:
                    # No raw frame, code or private receipt is retained by UI results.
                    code = None
        except Exception:
            # Never display traceback/raw exception text: those may contain
            # a private pairing value, endpoint or scene identifiers.
            self.stop.set()
        finally:
            # Clear any unstarted private input before retiring.
            try:
                while True:
                    self.requests.get_nowait()
            except queue.Empty:
                pass
            try:
                if owner is not None:
                    owner.close()
                # Owner construction itself performs no I/O or pairing.
                self.closed_ok.set()
            except Exception:
                pass
            finally:
                self.closed.set()


def render_view(view):
    """Only the existing redacted typed view, never raw names or paths."""
    view = validate_view(view)
    if view is None or view["kind"] == "disconnected":
        return "暂无结果。"
    kind = view["kind"]
    if kind == "paired":
        return "{} 连接已建立\n请读取当前场景。".format(LABELS[view["host"]])
    if kind == "snapshot":
        modified = "未知" if view["dirty"] is None else "是" if view["dirty"] else "否"
        return ("宿主：{}    模式：{}\n已保存：{}    有修改：{}\n当前帧：{:g}    帧率：{:g}\n"
                "播放范围：{:g} – {:g}\n选择数量：{}{}").format(
                    LABELS[view["host"]], "物体" if view["mode"] == "object" else "其他",
                    "是" if view["saved"] else "否", modified,
                    view["frame"], view["fps"], *view["playback"], view["selection_count"],
                    "（已截断）" if view["selection_truncated"] else "")
    if kind == "report":
        return "Blender 场景统计\n网格：{}    相机：{}\n骨架：{}    外部库：{}".format(
            view["meshes"], view["cameras"], view["armatures"], view["libraries"])
    labels = {"eligible": "符合资格", "missing": "对象不存在", "not_mesh": "不是网格",
              "hidden": "已隐藏", "unselectable": "不可选中"}
    return "当前选择 · 导出资格（仅检查，不执行）\n" + "\n".join(
        "{:>3}   {}    {}".format(row["index"], "FBX" if row["format"] == "fbx" else "OBJ",
                                 labels.get(row["status"], "不符合资格"))
        for row in view["checks"])


class HostViewPanel:
    """Real trusted local Tk widgets. One window, no Web child or browser."""

    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk
        self.root = root
        root.title("Workflow Studio · 宿主只读控制（开发版）")
        root.geometry("600x500")
        root.minsize(480, 420)
        root.protocol("WM_DELETE_WINDOW", self.request_close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.busy = self.closing = False
        self.close_started = 0.
        self.result = PanelResult("未连接宿主。")
        self.status_var = tk.StringVar(root, value=self.result.status)
        self.connection_var = tk.StringVar(root, value="会话：未连接")
        self.host_var = tk.StringVar(root, value="Blender")
        body = ttk.Frame(root, padding=20)
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(5, weight=1)
        ttk.Label(body, text="宿主连接", font=("TkDefaultFont", 16, "bold")).grid(row=0, column=0, sticky="w")
        header = ttk.Frame(body)
        header.grid(row=1, column=0, sticky="ew", pady=(4, 14))
        ttk.Label(header, text="本机显式配对 · 仅查询").pack(side="left")
        ttk.Label(header, textvariable=self.connection_var).pack(side="right")

        form = ttk.Frame(body)
        form.grid(row=2, column=0, sticky="ew")
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="连接目标").grid(row=0, column=0, sticky="w", padx=(0, 10), pady=4)
        self.host_choice = ttk.Combobox(form, width=16, values=("Blender", "Maya"),
                                        textvariable=self.host_var, state="readonly")
        self.host_choice.grid(row=0, column=1, sticky="w")
        ttk.Label(form, text="配对码").grid(row=1, column=0, sticky="w", padx=(0, 10), pady=4)
        self.code_entry = ttk.Entry(form, show="•", exportselection=False)
        self.code_entry.grid(row=1, column=1, sticky="ew", padx=(0, 8))
        # The user may explicitly paste a code. Do not read the clipboard
        # automatically or copy/cut the secret from this local field.
        for event in ("<<Copy>>", "<<Cut>>", "<Control-c>", "<Control-x>", "<Control-Insert>", "<Shift-Delete>"):
            self.code_entry.bind(event, lambda _event: "break")
        self.code_entry.bind("<Return>", lambda _event: self.action("pair"))
        self.buttons = {}
        self.buttons["pair"] = ttk.Button(form, text="连接", command=lambda: self.action("pair"))
        self.buttons["pair"].grid(row=1, column=2, sticky="e")

        controls = ttk.Frame(body)
        controls.grid(row=3, column=0, sticky="ew", pady=(12, 8))
        for i, (action, label) in enumerate((("read", "读取场景"), ("disconnect", "断开"), ("clear", "清空结果"),
                                              ("report", "数量报告"), ("fbx", "FBX 资格"), ("obj", "OBJ 资格"))):
            r, c = divmod(i, 3)
            controls.columnconfigure(c, weight=1)
            btn = self.buttons[action] = ttk.Button(controls, text=label, command=lambda a=action: self.action(a))
            btn.grid(row=r, column=c, sticky="ew", padx=2, pady=3)

        ttk.Label(body, textvariable=self.status_var, wraplength=470).grid(row=4, column=0, sticky="ew", pady=(2, 10))
        result_frame = ttk.LabelFrame(body, text="当前只读结果", padding=8)
        result_frame.grid(row=5, column=0, sticky="nsew")
        result_frame.columnconfigure(0, weight=1)
        result_frame.rowconfigure(0, weight=1)
        self.result_text = tk.Text(result_frame, height=9, wrap="word", relief="flat", borderwidth=0,
                                   font=("TkDefaultFont", 11), padx=7, pady=6, state="disabled")
        self.result_text.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(result_frame, orient="vertical", command=self.result_text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.result_text.configure(yscrollcommand=scroll.set)
        self._show(None)
        self.session = PanelWorker()
        self.worker = self.session.thread
        try:
            self._controls()
            # Do not let Tk print arbitrary exceptions from private input handlers.
            root.report_callback_exception = self._callback_error
            root.after(40, self._poll)
        except BaseException:
            self.session.request_close()
            self.worker.join(timeout=8)
            raise

    def _callback_error(self, *_):
        # No traceback or raw input. Retire only this panel's owner; the DCC
        # remains running. Keep the visible close state until cleanup succeeds.
        try:
            self.request_close()
        except Exception:
            self.session.request_close()
        if not self.closing:
            self.closing = True
            self.close_started = time.monotonic()
        try:
            self.status_var.set("界面操作异常，正在安全断开本机连接。")
            self.root.after(40, self._poll)
        except Exception:
            pass

    def _show(self, view):
        self.result_text.configure(state="normal")
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", render_view(view))
        self.result_text.configure(state="disabled")

    def _controls(self):
        idle = not self.busy and not self.closing and not self.session.stop.is_set()
        fresh = self.result.expires > time.monotonic()
        enabled = {"pair": idle, "clear": idle and bool(self.result.host),
                   "read": idle and bool(self.result.host), "disconnect": idle and bool(self.result.host),
                   "report": idle and fresh and self.result.report,
                   "fbx": idle and fresh and self.result.targets, "obj": idle and fresh and self.result.targets}
        for action, button in self.buttons.items():
            button.configure(state="normal" if enabled[action] else "disabled")
        self.host_choice.configure(state="readonly" if idle else "disabled")
        self.code_entry.configure(state="normal" if idle else "disabled")

    def action(self, action):
        if action not in self.buttons or self.busy or self.closing or self.buttons[action].instate(("disabled",)):
            return
        code = None
        if action == "pair":
            code = self.code_entry.get()
            self.code_entry.delete(0, "end")
            # Overlong input is replaced by a deliberately invalid empty code;
            # explicit new pairing must retire the previous receipt/session.
            if len(code) > 128:
                code = ""
            host = self.host_var.get().lower()
        else:
            host = None
            self.code_entry.delete(0, "end")
        self._show(None)
        self.busy = True
        self._controls()
        self.status_var.set("正在核对本机宿主…" if action != "clear" else "正在清空结果…")
        try:
            accepted = self.session.submit(action, host=host, code=code)
        finally:
            code = None
        if not accepted:
            self.busy = False
            self.status_var.set("本机操作未受理，请重试。")
            self._controls()

    def _poll(self):
        if self.closing:
            if self.session.closed.is_set():
                self.worker.join(timeout=0)
                if not self.worker.is_alive() and self.session.closed_ok.is_set():
                    self.root.destroy()
                    return
                if not self.session.closed_ok.is_set():
                    self.status_var.set("本机连接清退未确认，窗口保留。")
            elif time.monotonic() - self.close_started >= 8:
                self.status_var.set("本机操作尚未结束，正在等待安全断开（不会强制结束）。")
        elif self.session.stop.is_set():
            self.busy = False
            self._show(None)
            self.status_var.set("本机连接已停止；请关闭面板。")
            self._controls()
        else:
            try:
                self.result = self.session.take_result()
            except queue.Empty:
                if self.result.expires and self.result.expires <= time.monotonic() and not self.busy:
                    self.result = PanelResult("读取已过期，请重新读取。", None, self.result.host,
                                              self.result.report, self.result.targets)
                    self.status_var.set(self.result.status)
                    self._show(None)
                    self._controls()
            else:
                self.busy = False
                if self.result.expires and self.result.expires <= time.monotonic():
                    self.result = PanelResult("读取已过期，请重新读取。", None, self.result.host,
                                              self.result.report, self.result.targets)
                self.status_var.set(self.result.status)
                self.connection_var.set("会话：{}（以读取结果为准）".format(LABELS[self.result.host])
                                        if self.result.host else "会话：未连接")
                if self.result.host:
                    self.host_var.set(LABELS[self.result.host])
                self._show(self.result.view)
                self._controls()
        self.root.after(40, self._poll)

    def request_close(self):
        if self.closing:
            return
        self.closing = True
        self.close_started = time.monotonic()
        # Clear even if the entry was disabled while a request was in flight.
        self.code_entry.configure(state="normal")
        self.code_entry.delete(0, "end")
        self._show(None)
        self.result = PanelResult("")
        self.connection_var.set("会话：正在断开")
        self.status_var.set("正在断开本机连接，请稍候…")
        self._controls()
        self.session.request_close()


def main(argv=None):
    # No path/host/pairing-code arguments; Tk is an optional existing Python component.
    if (sys.argv[1:] if argv is None else argv):
        status("此面板不接收任何命令参数。", "This panel accepts no command arguments.", stream=sys.stderr)
        return 2
    try:
        import tkinter as tk
    except (ImportError, RuntimeError, OSError):
        status("需要已安装 Python 的 Tk 支持及可用桌面，不会自动安装。",
               "An installed Python with Tk and an available desktop is required; nothing was installed.", stream=sys.stderr)
        return 2
    try:
        root = tk.Tk()
        panel = HostViewPanel(root)
    except Exception:
        status("无法打开可信本机窗口，请检查 Python Tk 与桌面环境。",
               "Unable to open the trusted local window; check Python Tk and the desktop.", stream=sys.stderr)
        return 2
    exit_ok = True
    try:
        root.mainloop()
    except Exception:
        exit_ok = False
        status("本机窗口异常，正在断开连接。", "Local panel failed; disconnecting.", stream=sys.stderr)
    finally:
        panel.session.request_close()
        panel.worker.join(timeout=8)
    return 0 if exit_ok and panel.session.closed_ok.is_set() and not panel.worker.is_alive() else 2


if __name__ == "__main__":
    raise SystemExit(main())
