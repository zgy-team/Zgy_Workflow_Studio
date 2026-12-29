# -*- coding: utf-8 -*-
"""Project-local FIFO; atomic state, inter-process lock and safe restart."""
import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field, asdict
from . import preferences


def acquire_file_lock(path):
    os.makedirs(os.path.dirname(path),exist_ok=True)
    handle=open(path,"a+b")
    try:
        handle.seek(0,os.SEEK_END)
        if handle.tell()==0:
            handle.write(b"\0");handle.flush()
        handle.seek(0)
        if os.name=="nt":
            import msvcrt
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        return handle
    except Exception:
        handle.close()
        raise


@dataclass
class Entry:
    label: str
    output_key: str
    directory: str
    config: dict
    job: dict
    state: str = "等待"
    error: str = ""
    log: str = ""
    result: list = field(default_factory=list)


class Queue:
    def __init__(self, project=None):
        self.entries = []
        self.active = None
        self.running = False
        self.pause_requested = False
        self.continue_on_error = False
        self.path = os.path.join(project,"config","abc_hair_exporter_queue.json") if project else None
        self.jobs_root = os.path.join(project,"config","queue_jobs") if project else None
        self._signature = None
        self._handle = None
        self.error = ""
        self.read_error = False
        if self.path:
            try:
                self._read()
                if any(e.state=="导出中" for e in self.entries):
                    try:
                        self._acquire()
                    except (OSError, RuntimeError):
                        # Other Maya may still own the running job.
                        self.error = "其他 Maya 正在处理该项目队列，暂不能修改。"
                    else:
                        try:
                            for e in self.entries:
                                if e.state=="导出中":
                                    e.state="中断"
                                    e.error="上次 Maya 退出或监控中断；可选择原任务续传"
                            self._commit()
                        finally:
                            self._release()
            except Exception as exc:
                self.error = "队列配置读取失败，原文件未覆盖：" + str(exc)
                self.read_error = True

    def new_directory(self):
        if not self.jobs_root:
            return tempfile.mkdtemp(prefix="abcExp_queue_")
        os.makedirs(self.jobs_root,exist_ok=True)
        return tempfile.mkdtemp(prefix="abcExp_queue_",dir=self.jobs_root)

    def _bytes(self):
        try:
            with open(self.path,"rb") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def _sig(self):
        data = self._bytes()
        return hashlib.sha256(data).hexdigest() if data is not None else None

    def _read(self):
        raw = self._bytes()
        if raw is None:
            return
        self._signature = hashlib.sha256(raw).hexdigest()
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data,dict) or data.get("schema")!=1 or not isinstance(data.get("entries"),list):
            raise ValueError("无法识别的队列配置格式")
        restored = []
        for row in data["entries"]:
            if not isinstance(row,dict):
                raise ValueError("队列项无效")
            token = row.get("directory","")
            if not isinstance(token,str) or os.path.basename(token)!=token or not token.startswith("abcExp_queue_"):
                raise ValueError("队列临时目录不合法")
            directory = os.path.join(self.jobs_root,token)
            if os.path.islink(directory):
                raise ValueError("拒绝队列目录链接")
            entry = Entry(**dict(row,directory=directory))
            if not isinstance(entry.job,dict) or not isinstance(entry.config,dict) or not isinstance(entry.state,str):
                raise ValueError("队列任务参数无效")
            entry.job["snapshot"] = os.path.join(directory,"scene.mb")
            entry.job["queue_worker_lock"] = os.path.join(self.jobs_root,"worker.lock")
            if entry.log:
                entry.log = os.path.join(directory,"export.log")
            if entry.state=="等待" and not entry.job.get("source_file") and not os.path.isfile(entry.job["snapshot"]):
                entry.state="中断"
                entry.error="当前场景快照已缺失，请重新添加"
            restored.append(entry)
        self.entries = restored

    def _acquire(self):
        if not self.path or self._handle is not None:
            return
        if self.read_error:
            raise RuntimeError(self.error)
        lock=acquire_file_lock(self.path+".lock")
        try:
            if self._sig()!=self._signature:
                raise RuntimeError("队列已被其他 Maya 更新，请点击刷新队列")
        except Exception:
            lock.close()
            raise
        self._handle=lock

    def _release(self):
        if self._handle is not None:
            self._handle.close()
            self._handle=None

    def _commit(self):
        if not self.path:
            return
        rows = []
        for entry in self.entries:
            row = asdict(entry)
            row["directory"] = os.path.basename(entry.directory)
            rows.append(row)
        preferences._write(self.path,{"schema":1,"entries":rows})
        self._signature=self._sig()
        self.error=""

    def add(self, entry):
        self.add_many([entry])

    def add_many(self, entries, allow_running=False):
        """Append a batch atomically. Disk inputs may join our own running FIFO."""
        entries = list(entries)
        if not entries:
            return 0
        if self.running and (not allow_running or any(not e.job.get("source_file") for e in entries)):
            raise RuntimeError("导出中只能追加磁盘场景")
        if self.active is not None and not self.running:
            raise RuntimeError("当前任务尚未结束")
        # Running queues already own this lock; never release it during an append.
        was_running = self.running
        self._acquire()
        try:
            used = {e.output_key for e in self.entries}
            for entry in entries:
                if entry.output_key in used:
                    raise ValueError("队列已有相同输出名称和目录，请调整文件名以避免覆盖")
                used.add(entry.output_key)
            start = len(self.entries)
            self.entries.extend(entries)
            try:
                self._commit()
            except Exception:
                del self.entries[start:]
                raise
            return len(entries)
        finally:
            if not was_running:
                self._release()

    def remove(self, indexes):
        if self.running or self.active is not None:
            raise RuntimeError("请先暂停队列")
        self._acquire()
        prior=list(self.entries)
        removed=[]
        try:
            for i in sorted(set(indexes),reverse=True):
                if 0<=i<len(self.entries):
                    removed.append(self.entries.pop(i))
            try:
                self._commit()
            except Exception:
                self.entries=prior
                raise
        finally:
            self._release()
        # Preserve executed logs/results and original scenes.
        for item in removed:
            if item.state=="等待":
                if self.jobs_root and os.path.dirname(os.path.realpath(item.directory))!=os.path.realpath(self.jobs_root):
                    continue
                shutil.rmtree(item.directory,ignore_errors=True)

    def move(self,index,direction):
        if self.running or self.active is not None:
            raise RuntimeError("请先暂停队列")
        waiting=[i for i,e in enumerate(self.entries) if e.state=="等待"]
        if index not in waiting or direction not in (-1,1):
            return False
        position=waiting.index(index)+direction
        if not (0<=position<len(waiting)):
            return False
        other=waiting[position]
        self._acquire()
        try:
            self.entries[index],self.entries[other]=self.entries[other],self.entries[index]
            try:
                self._commit()
            except Exception:
                self.entries[index],self.entries[other]=self.entries[other],self.entries[index]
                raise
        finally:
            self._release()
        return True

    def retry(self, index):
        if self.running or self.active is not None:
            raise RuntimeError("请先暂停队列")
        self._acquire()
        try:
            entry = self.entries[index]
            if entry.state not in ("中断", "失败", "部分完成"):
                raise ValueError("只可续传中断、失败或部分完成的任务")
            from . import resume
            path = os.path.join(entry.directory,"job.json")
            with open(path,encoding="utf-8") as handle:
                job = json.load(handle)
            if job.get("resume_version") != resume.SCHEMA or not job.get("queued"):
                raise ValueError("此旧任务没有可续传断点，请重新入队")
            if os.path.realpath(job.get("snapshot","")) != os.path.realpath(os.path.join(entry.directory,"scene.mb")):
                raise ValueError("任务快照路径不匹配")
            if not job.get("source_file") and not os.path.isfile(job["snapshot"]):
                raise ValueError("任务快照已缺失")
            probe=acquire_file_lock(os.path.join(entry.directory,"resume.lock"))
            probe.close()
            old=(entry.state,entry.error,entry.job)
            entry.state="等待";entry.error="继续原断点";entry.job=job
            try:
                self._commit()
            except Exception:
                entry.state,entry.error,entry.job=old
                raise
            return True
        finally:
            self._release()

    def begin(self, continue_on_error=False):
        if self.running or self.active is not None:
            return False
        if not any(e.state=="等待" for e in self.entries):
            return False
        self._acquire()
        try:
            if self.jobs_root:
                # A previous GUI may have exited while its worker is still exporting.
                probe=acquire_file_lock(os.path.join(self.jobs_root,"worker.lock"))
                probe.close()
        except Exception:
            self._release()
            raise RuntimeError("已有后台队列进程仍在运行，暂不能继续")
        self.running=True
        self.pause_requested=False
        self.continue_on_error=bool(continue_on_error)
        return True

    def request_pause(self):
        if self.running:
            self.pause_requested=True
            if self.active is None:
                self.running=False
                self._release()

    def next(self):
        if not self.running or self.pause_requested or self.active is not None:
            return None
        item=next((e for e in self.entries if e.state=="等待"),None)
        if item is None:
            self.running=False
            self._release()
            return None
        self.active=item
        item.state="导出中"
        try:
            self._commit()  # Record before launching; an interrupted job is never auto-retried.
        except Exception as exc:
            self.error="队列状态无法保存，未启动任务："+str(exc)
            item.state="等待"
            self.active=None
            self.running=False
            self._release()
            return None
        return item

    def finish(self,item,result,error,partial,log,cancelled=False):
        if self.active is not item:
            return False
        item.result=list(result or [])
        item.error=str(error or "")
        item.log=log or ""
        item.state="中断" if cancelled and not result else "部分完成" if result and partial else "完成" if result else "失败"
        self.active=None
        if self.pause_requested or (item.state!="完成" and not self.continue_on_error):
            self.running=False
        if not any(e.state=="等待" for e in self.entries):
            self.running=False
        try:
            self._commit()
        except Exception as exc:
            self.error="任务已结束但队列状态写入失败，已暂停："+str(exc)
            self.running=False
        if not self.running:
            self._release()
        return True

    def counts(self):
        return {status:sum(e.state==status for e in self.entries)
                for status in ("等待","导出中","完成","部分完成","失败","中断")}
