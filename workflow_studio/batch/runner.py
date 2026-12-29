"""Independent durable queue scheduler shared by Qt and Blender. No host SDK imports."""
import codecs
import json
import os
from pathlib import Path
import queue
import re
import statistics
import subprocess
import threading
import time
from workflow_studio.runtime.task_profile import prepare_run, preflight
from workflow_studio.runtime.model import read_document, ValidationError
from workflow_studio.runtime.durable import read_proof,verify_full,cleanup_owned_stage
from .store import source_identity
from ..module_paths import safe_path

class Lease:
    def __init__(self,path):self.path=safe_path(path);self.file=None
    def acquire(self):
        if self.file is not None:raise RuntimeError("Queue already active")
        f=safe_path(self.path).open("a+b");f.seek(0,os.SEEK_END)
        if f.tell()==0:f.write(b"\0");f.flush()
        f.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except (OSError,BlockingIOError) as exc:
            f.close();raise RuntimeError("Another instance is executing the queue") from exc
        self.file=f
    def release(self):
        if self.file is not None:
            f=self.file;self.file=None
            # Closing the owning descriptor releases the OS lock, including on crash.
            f.close()

def pid_alive(pid):
    """Conservative liveness check only; never signal a PID we do not own."""
    if type(pid) is not int or pid<=0:return True
    if os.name=="nt":
        import ctypes
        from ctypes import wintypes
        k=ctypes.WinDLL("kernel32",use_last_error=True)
        k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD];k.OpenProcess.restype=wintypes.HANDLE
        k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD];k.WaitForSingleObject.restype=wintypes.DWORD
        k.CloseHandle.argtypes=[wintypes.HANDLE]
        handle=k.OpenProcess(0x00100000,False,pid)
        if not handle:return ctypes.get_last_error()!=87
        try:return k.WaitForSingleObject(handle,0)!=0
        finally:k.CloseHandle(handle)
    try:os.kill(pid,0)
    except ProcessLookupError:return False
    except (PermissionError,OSError):return True
    return True

def started_pid(folder,token,parent_pid):
    marker=folder/"started.json"
    if not marker.exists():return parent_pid
    if marker.is_symlink() or marker.stat().st_size>4096:raise ValidationError("Invalid worker start marker")
    doc=read_document(marker)
    if not isinstance(doc,dict) or set(doc)!={"schema","run_id","pid"} or type(doc["schema"]) is not int or doc["schema"]!=1 or doc["run_id"]!=token or type(doc["pid"]) is not int or doc["pid"]<=0:
        raise ValidationError("Invalid worker start marker")
    if parent_pid is not None and doc["pid"]!=parent_pid:raise ValidationError("Worker PID disagreement")
    return doc["pid"]

def recover(store,stop,progress):
    """Reverify successful outputs and interrupted attempts before any new work."""
    for row in store.rows():
        if stop():raise InterruptedError("Queue integrity verification paused")
        state=row["state"];token=row["attempt"]
        if state not in ("succeeded","running","unknown"):continue
        if not token:raise ValidationError("Missing attempt identity; queue cannot resume safely")
        folder=store.attempt_path(token);receipt=folder/"receipt.json"
        def notify(done,total):
            progress(dict(stage="复核历史产物",done=done,total=total,detail=row["label"]))
        try:
            if state!="succeeded":
                pid=started_pid(folder,token,row["pid"])
                # A stale PID may be reused: conservatively block on any live PID.
                if pid is None or pid_alive(pid):
                    raise RuntimeError("Previous worker may still be active; reopen/check after it exits")
                if not receipt.exists():
                    if any(os.path.lexists(p) for p in row["expected"]):
                        raise RuntimeError("Previous attempt published files without a receipt; manual inspection required")
                    cleanup_owned_stage(row["draft"]["output_dir"],token)
                    store.finish(row["id"],token,"paused","Previous worker ended without published files; safe to retry")
                    continue
            verify_full(token,receipt,row["expected"],notify,stop)
            try:cleanup_owned_stage(row["draft"]["output_dir"],token)
            except (OSError,ValueError):pass  # Verified outputs are not invalidated by cleanup.
            if state!="succeeded":
                store.finish(row["id"],token,"succeeded","Recovered and hash-verified durable receipt")
        except InterruptedError:raise
        except (OSError,ValueError,RuntimeError,TypeError) as exc:
            store.finish(row["id"],token,"unknown",str(exc))
            raise RuntimeError("Queue blocked: "+row["label"]+" · "+str(exc)) from exc

def estimate(rows,active_id=None,elapsed=0,history_rows=None):
    """Median of actual comparable completed tasks; unknown remains unknown."""
    history={}
    for r in (rows if history_rows is None else history_rows):
        if r["state"] in ("succeeded","removed") and isinstance(r["elapsed"],(float,int)) and r["elapsed"]>0:
            history.setdefault(r["workload"],[]).append(r["elapsed"])
    total=0.0;covered=0;remaining=0
    for r in rows:
        if r["state"] in ("succeeded","archived","removed"):continue
        remaining+=1
        samples=history.get(r["workload"],[])
        if samples and r["state"]!="unknown":
            seconds=statistics.median(samples[-20:])
            if r["id"]==active_id:seconds=max(0,seconds-elapsed)
            total+=seconds;covered+=1
    return dict(seconds=total if covered==remaining else None,covered=covered,remaining=remaining)

class BatchRunner:
    def __init__(self,store):
        self.store=store;self.lease=Lease(store.directory/"run.lock")
        self.state="idle";self.message="等待开始";self.busy=False
        self.child=None;self.request=None;self.stream=None;self.current=None;self.token=None
        self.started=None;self.deadline=None;self.pause_requested=False;self.cancel_requested=False
        self.verify_thread=None;self.cancel_verify=threading.Event();self.results=queue.Queue()
        self.progress={};self.phase_start=None;self.log_tail="";self.offset=0;self.partial=""
        self.decoder=None;self.log_path=None;self.executables={}

    def start(self,executables):
        if self.busy:raise RuntimeError("Queue already active")
        self.lease.acquire()
        try:self.store.save_programs(executables)
        except BaseException:self.lease.release();raise
        self.busy=True;self.state="verifying";self.message="正在复核已完成产物与中断记录"
        self.executables=dict(executables);self.pause_requested=False;self.cancel_requested=False
        self.cancel_verify.clear();self.deadline=None;self.progress={}
        def worker():
            try:recover(self.store,self.cancel_verify.is_set,self._set_progress);self.results.put(("ok",""))
            except InterruptedError:self.results.put(("paused","复核已暂停"))
            except Exception as exc:self.results.put(("blocked",str(exc)))
        self.verify_thread=threading.Thread(target=worker,daemon=True)
        try:self.verify_thread.start()
        except BaseException:self._finish("failed","无法启动复核");raise

    def _set_progress(self,event):
        if self.progress.get("stage")!=event.get("stage") or self.progress.get("detail")!=event.get("detail") and event.get("done")==0:
            self.phase_start=time.monotonic()
        self.progress=dict(event)

    @property
    def elapsed(self):
        return max(0,time.monotonic()-self.started) if self.started is not None else 0

    @property
    def stage_eta(self):
        e=self.progress;done=e.get("done");total=e.get("total")
        if self.phase_start is None or not isinstance(done,(int,float)) or not isinstance(total,(int,float)) or not 0<done<total:return None
        return (time.monotonic()-self.phase_start)*(total-done)/done

    def _read_log(self):
        if self.log_path is None:return
        try:
            with self.log_path.open("rb") as f:
                f.seek(0,os.SEEK_END);end=f.tell()
                if end-self.offset>524288:
                    self.offset=max(self.offset,end-262144);f.seek(self.offset);f.readline(65536);self.offset=f.tell()
                    self.decoder=codecs.getincrementaldecoder("utf-8")(errors="replace");self.partial=""
                    self.log_tail=(self.log_tail+"\n[快速追踪] 已折叠部分历史日志；完整内容保存在磁盘。\n")[-40000:]
                f.seek(self.offset);raw=f.read(262144);self.offset=f.tell()
        except OSError:return
        if not raw:return
        text=self.decoder.decode(raw);self.log_tail=(self.log_tail+text)[-40000:]
        data=self.partial+text;lines=data.split("\n");self.partial=lines.pop()[-65536:]
        for line in lines:
            line=line.strip()
            for prefix in ("[ABCEXP_PROGRESS] ","[ZGY_BATCH_PROGRESS] "):
                if line.startswith(prefix):
                    try:
                        e=json.loads(line[len(prefix):])
                        if isinstance(e,dict) and isinstance(e.get("stage"),str):self._set_progress(e)
                    except (ValueError,TypeError):pass
            match=re.match(r"\[PREVIEW\] frame (\d+)/(\d+)",line)
            if match:self._set_progress(dict(stage="镜头预览",done=int(match[1]),total=int(match[2]),detail="PNG"))

    def _finish(self,state,message):
        self.state=state;self.message=message;self.busy=False
        self.lease.release();self.verify_thread=None

    def _cleanup(self):
        if self.stream:
            self.stream.close();self.stream=None
        if self.request:
            try:self.request.close()
            except OSError:pass
            self.request=None
        self.child=None

    def _launch(self,row):
        if source_identity(row["draft"]["source"])!=row["source_id"]:
            raise ValidationError("Source changed after queueing; remove and add a new snapshot")
        preview=preflight(row["draft"])
        if [str(p) for p in preview.outputs]!=row["expected"]:raise ValidationError("Pinned output plan changed")
        if preview.conflicts:raise FileExistsError("Output already exists; will not overwrite")
        token,folder=self.store.claim(row["id"]);self.current=row;self.token=token
        try:
            self.request=prepare_run(row["draft"],self.executables.get(row["draft"]["host"],""),attempt=folder)
            if [str(p) for p in self.request.outputs]!=row["expected"]:raise ValidationError("Pinned plan changed before start")
            self.log_path=folder/"worker.log";self.stream=self.log_path.open("xb")
            self.offset=0;self.partial="";self.decoder=codecs.getincrementaldecoder("utf-8")(errors="replace")
            self.started=time.monotonic();self.deadline=None;self.progress={};self.phase_start=None
            self.log_tail=(self.log_tail+"\n--- "+row["label"]+" · "+row["draft"]["source"]+" ---\n")[-40000:]
            env=os.environ.copy();env.update(self.request.env)
            self.child=subprocess.Popen([self.request.program]+self.request.args,cwd=str(self.request.directory),env=env,
                        stdin=subprocess.DEVNULL,stdout=self.stream,stderr=subprocess.STDOUT,shell=False,
                        creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            self.store.pid(token,self.child.pid)
            self.state="running";self.message=row["label"]
        except Exception as exc:
            if self.child is not None:
                # PID persistence failed after launch. Keep ownership until our child terminates.
                self.cancel_requested=True;self.deadline=time.monotonic()+2.5
                self.state="cancelling";self.message="Worker metadata failure: "+str(exc)
                try:self.child.terminate()
                except OSError:pass
                return
            self._cleanup()
            self.store.finish(row["id"],token,"failed",str(exc))
            self.current=None;self.token=None;self.started=None
            raise

    def poll(self):
        if not self.busy:return self.state
        try:
            if self.verify_thread is not None:
                try:result,message=self.results.get_nowait()
                except queue.Empty:return self.state
                self.verify_thread.join();self.verify_thread=None
                if result!="ok":self._finish(result,message);return self.state
                if self.pause_requested or self.cancel_requested:self._finish("paused","队列已暂停");return self.state
                self.state="running";self.progress={}
            if self.child is not None:
                self._read_log()
                code=self.child.poll()
                if code is None:
                    if self.deadline is not None and time.monotonic()>=self.deadline:
                        try:self.child.kill()
                        except OSError:pass
                    return self.state
                self._read_log()
                row=self.current;token=self.token;duration=self.elapsed
                try:
                    read_proof(token,self.request.receipt,row["expected"])
                    terminal="succeeded";message="完整 SHA256 回执已验证"+("" if code==0 else "；宿主退出码 "+str(code))
                    try:cleanup_owned_stage(row["draft"]["output_dir"],token)
                    except (OSError,ValueError) as exc:message+="；私有暂存留待检查"
                except (OSError,ValueError,TypeError):
                    exists=any(os.path.lexists(p) for p in row["expected"])
                    terminal="unknown" if exists or code==0 else "paused" if self.cancel_requested else "failed"
                    message="未获得完整回执；退出码 "+str(code)
                    if terminal in ("paused","failed"):
                        try:cleanup_owned_stage(row["draft"]["output_dir"],token)
                        except (OSError,ValueError) as exc:
                            terminal="unknown";message="私有暂存清理需核对："+str(exc)
                self._cleanup()
                self.store.finish(row["id"],token,terminal,message,duration if terminal=="succeeded" else None)
                self.current=None;self.token=None;self.started=None;self.deadline=None
                if terminal!="succeeded":self._finish(terminal,message);return self.state
                if self.pause_requested or self.cancel_requested:self._finish("paused","保留所有已验证输出，后续任务已暂停");return self.state
            if self.pause_requested or self.cancel_requested:self._finish("paused","队列已暂停");return self.state
            rows=self.store.rows()
            if any(r["state"] in ("running","unknown") for r in rows):
                self._finish("blocked","存在未确认任务，禁止继续以避免重复或覆盖");return self.state
            row=next((r for r in rows if r["state"] in ("queued","paused","failed")),None)
            if row is None:self._finish("succeeded","队列已结束（含人工归档任务）" if any(r["state"]=="archived" for r in rows) else "队列全部完成");return self.state
            try:self._launch(row)
            except (OSError,ValueError,RuntimeError) as exc:
                self.store.block(row["id"],str(exc));self._finish("failed",str(exc))
            return self.state
        except Exception as exc:
            # No further launch on ledger failure. If child is still active, terminate only our handle.
            if self.child is not None and self.child.poll() is None:
                self.cancel_requested=True;self.deadline=self.deadline or time.monotonic()+2.5
                try:self.child.terminate()
                except OSError:pass
                self.state="cancelling";self.message=str(exc);return self.state
            self._cleanup();self._finish("blocked","Queue state update failed: "+str(exc));return self.state

    def pause(self):
        if not self.busy:return
        self.pause_requested=True;self.cancel_verify.set()
        self.message="当前任务完成后暂停"

    def cancel(self):
        if not self.busy:return
        self.cancel_requested=True;self.pause_requested=True;self.cancel_verify.set()
        self.state="cancelling";self.message="正在取消当前任务"
        if self.child is not None:
            self.deadline=self.deadline or time.monotonic()+2.5
            try:self.child.terminate()
            except OSError:pass

    def shutdown(self):
        self.cancel();until=time.monotonic()+8
        while self.busy and time.monotonic()<until:self.poll();time.sleep(.05)
        if self.busy:raise RuntimeError("Queue worker still active; cannot unload safely")
