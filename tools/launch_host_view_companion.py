"""Opt-in real, read-only developer host viewer.

The terminal is the trusted user input. No browser input, credentials in
arguments/environment, pairing persistence, execution or ordinary Studio IPC.
"""
import argparse,os,queue,subprocess,sys,threading,time
from contextlib import nullcontext
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from workflow_studio.runtime.bridge.owner import HostViewOwner,RECEIPT_SECONDS
from workflow_studio.runtime.bridge.protocol import new_id,MAX_TARGET_CHECKS
from workflow_studio.runtime.bridge.view_projection import ViewerError,validate_view,read_frame,write_frame,ack,user_closed
from workflow_studio.version import __version__
from workflow_studio.runtime.bridge.terminal_input import read_terminal,TerminalCancelled
from tools.companion_status import status as show_status

ERRORS={
    "scene_changed":"场景状态已变化，请重新读取。",
    "stale":"读取已过期，请重新读取。",
    "session":"配对会话已失效，请重新连接。",
    "disconnected":"宿主已断开，请重新连接。",
    "unpaired":"请先连接宿主。",
    "unsupported":"当前宿主或连接版本不支持该只读能力。",
    "busy":"宿主暂未响应，请重新读取。",
    "mode":"请切换 Blender 到物体模式后重新读取。",
    "selection_truncated":"当前选择已截断，请缩小选择或输入精确名称。",
    "empty_selection":"当前场景无选择，可使用明确对象名称。",
}

class ViewerProcess:
    """Owns only fixed child command and output-only private frames."""
    def __init__(self,kind,scope):
        if kind=="browser":
            command=[sys.executable,"-I","-B",str(ROOT/"tools"/"host_view_browser.py")]
        elif kind=="native" and os.name=="nt":
            exe=ROOT/"desktop"/"native"/"target"/"release"/"examples"/"host-view-companion.exe"
            if not exe.is_file():raise ViewerError("请先按文档构建独立 host-view-companion。")
            command=[str(exe)]
        else:raise ViewerError("当前系统请使用 --browser 开发查看器。")
        self.scope=dict(scope);self.sequence=0;self.dead=threading.Event()
        self._inbox=queue.Queue(2);self.proc=None;self.reader=None;self._invalid=False;self._retired=False;self._close_notice=False;self.was_user_close=False
        try:
            # No user input/credentials in argv or environment. This child only
            # receives the finite redacted projection pipe.
            self.proc=subprocess.Popen(command,cwd=str(ROOT),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            self.reader=threading.Thread(target=self._read,daemon=True);self.reader.start()
            write_frame(self.proc.stdin,dict(kind="host-view-start",**self.scope))
            self._wait("ready",0,45)
        except Exception:
            self._abort();raise ViewerError("独立查看器未就绪，请检查构建或浏览器依赖。") from None

    def _read(self):
        try:
            while True:
                frame=read_frame(self.proc.stdout)
                if frame is None:break
                if self._close_notice:raise ViewerError("unexpected frame after close")
                if frame==user_closed(self.scope):self._close_notice=True;continue
                self._inbox.put_nowait(frame)
        except Exception:
            self._invalid=True
        finally:self.dead.set()

    def _wait(self,kind,seq,timeout=8):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            try:frame=self._inbox.get(timeout=min(.2,max(.01,end-time.monotonic())))
            except queue.Empty:
                if self.dead.is_set():raise ViewerError("查看器已关闭。") from None
                continue
            if frame!=ack(self.scope,kind,seq):raise ViewerError("查看器返回不一致。")
            return
        raise ViewerError("查看器响应超时。")

    def project(self,view):
        validate_view(view)
        if self.dead.is_set() or self.proc.poll() is not None:raise ViewerError("查看器已关闭。")
        self.sequence+=1
        if self.sequence>100_000:raise ViewerError("查看会话达到上限。")
        try:
            write_frame(self.proc.stdin,dict(kind="project",sequence=self.sequence,view=view,**self.scope))
            self._wait("projected",self.sequence)
        except Exception:raise ViewerError("查看器未接收结果，连接将关闭。") from None

    def _abort(self):
        self._retired=True
        if self.proc is None:return
        try:
            if self.proc.stdin and not self.proc.stdin.closed:self.proc.stdin.close()
        except OSError:pass
        if self.proc.poll() is None:
            # Only failure-path cleanup of the process created here; never pass.
            self.proc.terminate()
            try:self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait(timeout=5)
        if self.reader:self.reader.join(timeout=2)
        if self.proc.stdout:self.proc.stdout.close()

    def retire(self):
        # A user X/page-close is a distinct outcome, not normal q/EOF and
        # never established by simply killing the child or losing its pipe.
        if self._close_notice and self.dead.is_set() and not self._invalid:
            end=time.monotonic()+8
            try:
                if self.proc.wait(timeout=max(.01,end-time.monotonic()))==4:
                    self.reader.join(timeout=max(.01,end-time.monotonic()))
                    if not self.reader.is_alive() and self._inbox.empty() and self.dead.is_set() and time.monotonic()<=end:
                        self._retired=True;self.was_user_close=True
                        try:self.proc.stdin.close()
                        except OSError:pass
                        self.proc.stdout.close()
                        return
            except Exception:pass
        self._abort()

    def close(self):
        if self._retired:raise ViewerError("查看器已退役。")
        end=time.monotonic()+8
        try:
            if not self.proc.stdin.closed:self.proc.stdin.close()
            self._wait("closed",self.sequence,max(.01,end-time.monotonic()))
            if self.proc.wait(timeout=max(.01,end-time.monotonic()))!=0:raise ViewerError("查看器退出异常。")
            self.reader.join(timeout=max(.01,end-time.monotonic()))
            if self.reader.is_alive() or self._invalid or not self._inbox.empty() or time.monotonic()>end:
                raise ViewerError("查看器收尾未确认。")
            self.proc.stdout.close()
        except Exception:self._abort();raise ViewerError("查看器未确认正常退出。") from None


class HostViewConsole:
    """Serialized trusted actions. Only safe views leave this owner."""
    def __init__(self,kind,*,viewer_factory=ViewerProcess,clock=time.monotonic,watch=True):
        self.owner=HostViewOwner(new_id(),new_id(),clock=clock)
        self.lock=threading.RLock();self.clock=clock;self.receipt=None;self.until=None;self.closed=False
        self.status="";self.retired_by_viewer=threading.Event();self.stop=threading.Event()
        try:self.viewer=viewer_factory(kind,dict(nonce=self.owner.nonce,window=self.owner.window,version=__version__))
        except BaseException:self.owner.close();raise
        self.watcher=None
        if watch:self.watcher=threading.Thread(target=self._watch,daemon=True);self.watcher.start()

    def _watch(self):
        while not self.stop.wait(.2):
            with self.lock:
                if self.closed:return
                if self.viewer.dead.is_set():
                    self.owner.close();self.receipt=None;self.until=None;self.closed=True
                    # Publish cancellation *before* cleanup. A user may be
                    # waiting at any terminal prompt, including hidden input.
                    self.retired_by_viewer.set();self.stop.set()
                    self.viewer.retire();return
                if self.until is not None and self.clock()>=self.until:
                    try:self._clear()
                    except ViewerError:return

    def _project(self,view):
        if self.closed:raise ViewerError("查看器已关闭。")
        try:self.viewer.project(validate_view(view))
        except Exception:
            self.owner.close();self.receipt=None;self.until=None;self.closed=True
            self.stop.set();self.viewer.retire()
            if self.viewer.was_user_close:
                self.retired_by_viewer.set()
                raise TerminalCancelled("查看器已关闭。") from None
            raise ViewerError("查看器已退役，本机配对已关闭。") from None

    def _clear(self):
        self.receipt=None;self.until=None;self._project(None)

    def _request(self,op,body):
        return self.owner.dispatch(dict(nonce=self.owner.nonce,window=self.owner.window,id=new_id(),op=op,body=body))

    def _run(self,op,body):
        if self.closed:raise ViewerError("查看器已关闭。")
        # Immediately clear previous projection before a new query. No stale
        # result remains displayed when owner rejects or times out.
        self._project(None)
        started=self.clock();result=self._request(op,body)
        if not result["ok"]:
            self.receipt=None;self.until=None
            self.status=ERRORS.get(result["error"],"只读操作未完成，请检查本机连接。")
            return None
        view=validate_view(result["view"]);receipt=result["receipt"]
        if op=="read":
            self.receipt=receipt;self.until=started+RECEIPT_SECONDS
        elif op in ("report","check","check_selected"):
            if receipt!=self.receipt or self.until is None or self.clock()>=self.until:
                self._clear();self.status="读取已过期，请重新读取。";return None
        else:self.receipt=None;self.until=None
        self._project(view)
        if self.until is not None and self.clock()>=self.until:
            self._clear();self.status="读取已过期，请重新读取。";return None
        self.status="已更新只读查看窗口。"
        return view

    def pair(self,host,code):
        with self.lock:
            # Invalid new pairing must never leave the old session looking live.
            self._request("disconnect",{});self._clear()
            return self._run("pair",dict(host=host,pairing_code=code))

    def read(self):
        with self.lock:return self._run("read",{})

    def report(self):
        with self.lock:return self._with_receipt("report",{})

    def check(self,fmt,names=None):
        with self.lock:
            if names is None:return self._with_receipt("check_selected",dict(format=fmt))
            return self._with_receipt("check",dict(checks=[dict(format=fmt,name=n) for n in names]))

    def _with_receipt(self,op,body):
        if self.receipt is None or self.until is None or self.clock()>=self.until:
            self._clear();self.status="读取已过期或尚未读取，请重新读取。";return None
        return self._run(op,dict(receipt=self.receipt,**body))

    def disconnect(self):
        with self.lock:return self._run("disconnect",{})

    def close(self):
        self.stop.set()
        with self.lock:
            self.owner.close();self.closed=True;self.receipt=None;self.until=None
        if self.watcher:
            self.watcher.join(timeout=11)
            if self.watcher.is_alive():raise ViewerError("查看器监视线程未结束。")
        if self.retired_by_viewer.is_set():
            # The observer already revoked credentials and reaped the child.
            # Treat a verified user close separately from failure retirement.
            if self.viewer.was_user_close:return
            raise ViewerError("查看器异常退役，本机连接已关闭。")
        self.viewer.close()


def read_pairing(stop=None):
    try:return read_terminal("本机配对码（隐私输入）：",secret=True,stop=stop)
    except (TerminalCancelled,EOFError,KeyboardInterrupt):raise
    except RuntimeError as exc:raise ViewerError(str(exc)) from None


def menu_prompt(console,text):
    try:return read_terminal(text,stop=console.stop)
    except (TerminalCancelled,EOFError,KeyboardInterrupt):raise
    except RuntimeError as exc:raise ViewerError(str(exc)) from None


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser",action="store_true",help="Independent Playwright browser viewer (developer mode)")
    args=parser.parse_args(argv)
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        show_status("请使用真实交互终端启动。","Start this companion in a real interactive terminal.",stream=sys.stderr);return 2
    kind="browser" if args.browser or os.name!="nt" else "native"
    try:
        if kind=="native":
            from tools.host_view_companion_launcher import local_run_lock
            lock=local_run_lock(ROOT)
        else:lock=nullcontext()
        with lock:return interactive(kind)
    except (OSError,RuntimeError,ValueError):
        show_status("独立查看器本地构建未就绪或正在使用，请执行 StartHostViewCompanion.cmd check。","Companion build not ready or already in use; run StartHostViewCompanion.cmd check.",stream=sys.stderr)
        return 2


def interactive(kind):
    console=None;status=0
    try:
        console=HostViewConsole(kind)
        show_status("宿主只读查看器已启动。仅控制台可发起只读操作。","Read-only host viewer started. Only the console can request read-only operations.",flush=True)
        while not console.closed:
            action=menu_prompt(console,"c连接 r读取 i报告 f检查FBX o检查OBJ d断开 q退出 > ").strip().lower()
            if action=="q":break
            if console.closed:break
            if action=="c":
                host=menu_prompt(console,"blender / maya > ").strip().lower()
                if host not in ("blender","maya"):show_status("请选择 Blender 或 Maya。","Choose Blender or Maya.");continue
                code=read_pairing(console.stop)
                try:console.pair(host,code)
                finally:del code
            elif action=="r":console.read()
            elif action=="i":console.report()
            elif action in ("f","o"):
                fmt="fbx" if action=="f" else "obj-snapshot"
                use=menu_prompt(console,"s当前选择 e精确名称 > ").strip().lower()
                if use=="s":console.check(fmt)
                elif use=="e":
                    names=[]
                    show_status("逐行输入精确对象名，空行结束（最多128项）。名称不发送到查看窗口。","Enter exact object names, one per line (max 128); blank line ends. Names are not sent to the viewer.")
                    for _ in range(MAX_TARGET_CHECKS):
                        name=menu_prompt(console,"对象名 > ")
                        if not name:break
                        names.append(name)
                    console.check(fmt,names)
                else:show_status("请选择 s 或 e。","Choose s or e.");continue
            elif action=="d":console.disconnect()
            else:show_status("未知操作。","Unknown action.");continue
            show_status(console.status,flush=True)
    except TerminalCancelled:
        show_status("\n查看窗口已关闭，正在结束本机只读连接。","\nViewer closed; ending the local read-only connection.",flush=True)
    except (KeyboardInterrupt,EOFError):
        show_status("\n正在关闭只读连接。","\nClosing read-only connection.",flush=True)
    except ViewerError as exc:
        show_status(str(exc),stream=sys.stderr);status=2
    except Exception:
        show_status("只读查看器停止。","Read-only viewer stopped.",stream=sys.stderr);status=2
    finally:
        if console:
            try:console.close()
            except ViewerError as exc:show_status(str(exc),stream=sys.stderr);status=2
    return status

if __name__=="__main__":raise SystemExit(main())
