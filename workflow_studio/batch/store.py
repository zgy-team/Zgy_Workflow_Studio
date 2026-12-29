"""Transactional queue, pinned task payload, per-output reservation and attempt history."""
from contextlib import contextmanager
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import uuid
from ..paths import PROJECT_ROOT as ROOT
from ..runtime.task_profile import preflight
from workflow_studio.runtime.model import ValidationError
from ..compiler import compile_workflow
from ..module_paths import safe_path

MAX_TASKS=2000
MAX_SOURCES=256
MAX_DRAFT=1024*1024
STATES=("queued","running","paused","failed","unknown","succeeded","removed","archived")
TOKEN=re.compile(r"[0-9a-f]{32}\Z")

def encode(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)

def digest(text):
    return hashlib.sha256(text.encode("utf8")).hexdigest()

def source_identity(path):
    p=Path(path)
    if not p.is_absolute() or not p.is_file():raise ValidationError("Missing source scene: "+str(p))
    s=p.stat()
    return [s.st_size,s.st_mtime_ns]

def norm(path):
    return os.path.normcase(str(Path(path).absolute())).casefold()

def workload(draft):
    f=draft.get("frames")
    return encode([draft["host"],draft["formats"],len(draft["targets"]),None if f is None else f[1]-f[0]+1])

def _task(node,draft,workflow_name):
    preview=preflight(draft)
    if preview.conflicts:raise FileExistsError("Queue output exists: "+str(preview.conflicts[0]))
    actual=copy.deepcopy(draft)
    return dict(draft=actual,source_id=source_identity(actual["source"]),
                outputs=[str(p) for p in preview.outputs],label=node.label,ref=node.ref,
                workflow=workflow_name,workload=workload(actual))

def collect_scenes(paths,host=None):
    allowed={".ma",".mb"} if host=="maya" else {".blend"} if host=="blender" else {".ma",".mb",".blend"}
    found={};ignored=[]
    for value in paths:
        p=Path(value).absolute()
        candidates=sorted(p.iterdir(),key=lambda x:x.name.casefold()) if p.is_dir() else [p]
        for item in candidates:
            if item.is_file() and item.suffix.lower() in allowed:
                resolved=item.resolve();found.setdefault(norm(resolved),resolved)
                if len(found)>MAX_SOURCES:raise ValidationError("Each batch can contain at most 256 scenes")
            elif item.is_file() or item==p:ignored.append(str(item))
    if not found:raise ValidationError("No supported scene files in selection")
    return list(found.values()),ignored

def scene_folder(source):
    stem=re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',source.stem).strip(" .")[:72] or "scene"
    return stem+"--"+digest(norm(source))[:10]

class QueueStore:
    def __init__(self,config=None,host=None):
        if host not in (None,"maya","blender"):raise ValidationError("Invalid queue host scope")
        self.host=host
        self.directory=safe_path(Path(config or ROOT/"config"/"workflow_studio")/"batch_queue"/(host or "standalone"))
        self.directory.mkdir(parents=True,exist_ok=True)
        self.db=safe_path(self.directory/"queue.sqlite3")
        self.attempts=safe_path(self.directory/"attempts");self.attempts.mkdir(exist_ok=True)
        with self.connect() as c:
            version=c.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0,1):raise ValidationError("Unsupported batch database schema")
            if version==0:
                c.executescript("""
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS tasks(
                  id INTEGER PRIMARY KEY AUTOINCREMENT, position INTEGER NOT NULL, group_id TEXT NOT NULL, workflow TEXT NOT NULL,
                  label TEXT NOT NULL, ref TEXT NOT NULL, draft TEXT NOT NULL, draft_sha TEXT NOT NULL,
                  source_id TEXT NOT NULL, expected TEXT NOT NULL, workload TEXT NOT NULL,
                  state TEXT NOT NULL, attempt TEXT, elapsed REAL, message TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS outputs(
                  path_key TEXT PRIMARY KEY, task INTEGER NOT NULL REFERENCES tasks(id));
                CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS attempts(
                  token TEXT PRIMARY KEY, task INTEGER NOT NULL REFERENCES tasks(id),
                  pid INTEGER, started REAL NOT NULL, ended REAL, state TEXT NOT NULL, message TEXT);
                PRAGMA user_version=1;
                COMMIT;
                """)
    @contextmanager
    def connect(self):
        safe_path(self.db)
        for name in ("-journal","-wal","-shm"):safe_path(str(self.db)+name)
        try:c=sqlite3.connect(str(self.db),timeout=.75)
        except sqlite3.Error as exc:raise RuntimeError("Queue storage unavailable: "+str(exc)) from exc
        c.row_factory=sqlite3.Row
        try:
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA synchronous=FULL")
            yield c
            c.commit()
        except sqlite3.Error as exc:
            try:c.rollback()
            except sqlite3.Error:pass
            raise RuntimeError("Queue storage unavailable; transaction failed: "+str(exc)) from exc
        except BaseException:
            try:c.rollback()
            except sqlite3.Error:pass
            raise
        finally:c.close()

    def _row(self,row):
        obj=dict(row)
        if obj["state"] not in STATES or digest(encode([obj["draft"],obj["source_id"],obj["expected"]]))!=obj["draft_sha"]:raise ValidationError("Queue task data changed")
        obj["draft"]=json.loads(obj["draft"]);obj["source_id"]=json.loads(obj["source_id"]);obj["expected"]=json.loads(obj["expected"])
        return obj

    def rows(self,removed=False):
        with self.connect() as c:
            sql="SELECT t.*,a.pid,a.started AS attempt_started FROM tasks t LEFT JOIN attempts a ON a.token=t.attempt"
            if not removed:sql+=" WHERE t.state!='removed'"
            return [self._row(r) for r in c.execute(sql+" ORDER BY t.position,t.id")]

    def attempt_path(self,token):
        if not isinstance(token,str) or not TOKEN.fullmatch(token):raise ValidationError("Invalid queue attempt id")
        return safe_path(self.attempts/token)

    def append(self,groups):
        """Reserve all output paths atomically, no overwrite or duplicate executions."""
        ids=[]
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            count=c.execute("SELECT count(*) FROM tasks WHERE state!='removed'").fetchone()[0]
            if count+sum(len(g) for g in groups)>MAX_TASKS:raise ValidationError("Queue capacity exceeded")
            position=c.execute("SELECT coalesce(max(position),0) FROM tasks").fetchone()[0]
            for group in groups:
                gid=uuid.uuid4().hex
                for task in group:
                    raw=encode(task["draft"])
                    if len(raw.encode("utf8"))>MAX_DRAFT:raise ValidationError("Task document too large")
                    if self.host and task["draft"]["host"]!=self.host:raise ValidationError("Queue scope rejects another DCC")
                    if source_identity(task["draft"]["source"])!=task["source_id"]:raise ValidationError("Source changed while adding")
                    if any(os.path.lexists(p) for p in task["outputs"]):raise FileExistsError("Output already exists")
                    position+=1
                    source_raw=encode(task["source_id"]);output_raw=encode(task["outputs"])
                    row=c.execute("INSERT INTO tasks(position,group_id,workflow,label,ref,draft,draft_sha,source_id,expected,workload,state,message) VALUES(?,?,?,?,?,?,?,?,?,?,'queued','等待执行')",
                      (position,gid,task["workflow"],task["label"],task["ref"],raw,digest(encode([raw,source_raw,output_raw])),source_raw,output_raw,task["workload"]))
                    ident=row.lastrowid
                    try:c.executemany("INSERT INTO outputs(path_key,task) VALUES(?,?)",[(norm(p),ident) for p in task["outputs"]])
                    except sqlite3.IntegrityError as exc:raise ValidationError("Output already reserved by queue; rename or choose another directory") from exc
                    ids.append(ident)
        return ids

    def add_workflow(self,wf):
        plan=compile_workflow(wf)
        return self.append([[_task(n,n.draft,plan.name) for n in plan.tasks]])

    def add_scenes(self,wf,paths):
        plan=compile_workflow(wf)
        sources={norm(n.draft["source"]) for n in plan.tasks}
        hosts={n.draft["host"] for n in plan.tasks}
        if len(sources)!=1 or len(hosts)!=1:raise ValidationError("Batch scene replacement needs one source scene and one DCC in the template")
        host=next(iter(hosts))
        if self.host and host!=self.host:raise ValidationError("Template is for another DCC")
        selected,ignored=collect_scenes(paths,host)
        groups=[];created=[]
        try:
            for src in selected:
                group=[]
                for n in plan.tasks:
                    d=copy.deepcopy(n.draft);d["source"]=str(src)
                    root=Path(d["output_dir"]).resolve();dst=safe_path(root/scene_folder(src))
                    if not dst.exists():
                        dst.mkdir();created.append(dst)
                    if not dst.is_dir():raise ValidationError("Batch destination is not a folder")
                    d["output_dir"]=str(dst);group.append(_task(n,d,plan.name))
                groups.append(group)
            return self.append(groups),ignored
        except BaseException:
            for path in reversed(created):
                try:path.rmdir()
                except OSError:pass
            raise

    def claim(self,ident):
        token=uuid.uuid4().hex;folder=self.attempt_path(token);folder.mkdir(exist_ok=False)
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT state FROM tasks WHERE id=?",(ident,)).fetchone()
            if row is None or row["state"] not in ("queued","paused","failed"):raise RuntimeError("Task cannot be started")
            if c.execute("SELECT 1 FROM tasks WHERE state='running'").fetchone():raise RuntimeError("Another queue task is running")
            c.execute("INSERT INTO attempts(token,task,started,state) VALUES(?,?,?,'running')",(token,ident,time.time()))
            c.execute("UPDATE tasks SET state='running',attempt=?,elapsed=NULL,message=? WHERE id=?",(token,"启动中",ident))
        return token,folder

    def pid(self,token,pid):
        if type(pid) is not int or pid<=0:raise ValidationError("Invalid worker PID")
        with self.connect() as c:
            if c.execute("UPDATE attempts SET pid=? WHERE token=? AND state='running'",(pid,token)).rowcount!=1:raise RuntimeError("Attempt no longer active")

    def finish(self,ident,token,state,message,elapsed=None):
        if state not in ("paused","failed","unknown","succeeded"):raise ValidationError("Invalid terminal queue state")
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT state,attempt FROM tasks WHERE id=?",(ident,)).fetchone()
            if row is None or row["attempt"]!=token or row["state"] not in ("running","unknown","succeeded"):
                raise RuntimeError("Stale queue result")
            c.execute("UPDATE tasks SET state=?,message=?,elapsed=? WHERE id=?",(state,str(message)[:2000],elapsed,ident))
            if token:c.execute("UPDATE attempts SET state=?,message=?,ended=? WHERE token=?",(state,str(message)[:2000],time.time(),token))

    def block(self,ident,message):
        with self.connect() as c:
            c.execute("UPDATE tasks SET state='failed',message=? WHERE id=? AND state IN ('queued','paused','failed')",(str(message)[:2000],ident))

    def remove(self,ident):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            r=c.execute("SELECT * FROM tasks WHERE id=?",(ident,)).fetchone()
            if r is None or r["state"] not in ("queued","paused","failed"):raise ValidationError("Only uncompleted, inactive jobs can be removed")
            row=self._row(r)
            if any(os.path.lexists(p) for p in row["expected"]):raise ValidationError("Outputs exist; cannot remove reservation")
            c.execute("DELETE FROM outputs WHERE task=?",(ident,))
            c.execute("UPDATE tasks SET state='removed',message=? WHERE id=?",("Removed by user",ident))

    def move_group(self,ident,delta):
        if delta not in (-1,1):raise ValidationError("Invalid queue direction")
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            rows=list(c.execute("SELECT id,group_id,state FROM tasks WHERE state NOT IN ('removed','archived') ORDER BY position,id"))
            groups={}
            for r in rows:groups.setdefault(r["group_id"],[]).append(r)
            order=list(groups)
            gid=next((r["group_id"] for r in rows if r["id"]==ident),None)
            if gid is None:raise ValidationError("Task no longer exists")
            i=order.index(gid);j=i+delta
            if not 0<=j<len(order):return False
            movable={"queued","paused","failed"}
            if any(r["state"] not in movable for g in (gid,order[j]) for r in groups[g]):
                raise ValidationError("Only groups without verified/active/uncertain tasks can be reordered")
            order[i],order[j]=order[j],order[i]
            pos=0
            for group in order:
                for r in groups[group]:
                    pos+=1;c.execute("UPDATE tasks SET position=? WHERE id=?",(pos,r["id"]))
            return True

    def archive_unknown(self,ident):
        # Only an explicit operator action can skip an uncertain job. Keep
        # reservations and history; never treat unknown bytes as successful.
        from .runner import started_pid,pid_alive
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            r=c.execute("SELECT t.*,a.pid FROM tasks t LEFT JOIN attempts a ON t.attempt=a.token WHERE t.id=?",(ident,)).fetchone()
            if r is None or r["state"]!="unknown" or not r["attempt"]:raise ValidationError("Only an uncertain task can be archived")
            pid=started_pid(self.attempt_path(r["attempt"]),r["attempt"],r["pid"])
            if pid is None or pid_alive(pid):raise ValidationError("Previous worker is not confirmed stopped; archive blocked")
            c.execute("UPDATE tasks SET state='archived',message=? WHERE id=?",("用户归档；保留现有文件和输出保留记录",ident))

    def programs(self):
        with self.connect() as c:
            return {r["key"][4:]:r["value"] for r in c.execute("SELECT key,value FROM settings WHERE key LIKE 'exe.%'")}

    def save_programs(self,values):
        if not isinstance(values,dict) or set(values)-{"maya","blender"} or any(not isinstance(v,str) or any(ch in v for ch in "\x00\r\n") for v in values.values()):
            raise ValidationError("Invalid queue host executable preferences")
        with self.connect() as c:
            for host,value in values.items():
                c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",("exe."+host,value))

    def timing_history(self):
        with self.connect() as c:
            rows=c.execute("SELECT workload,elapsed,state FROM tasks WHERE state IN ('succeeded','removed') AND elapsed>0 ORDER BY id DESC LIMIT 1000")
            return list(reversed([dict(r) for r in rows]))

    def clear_verified(self):
        """Hide verified task history without removing receipts or any output file."""
        from .runner import Lease
        lease=Lease(self.directory/"run.lock");lease.acquire()
        try:return self._clear_verified()
        finally:lease.release()

    def _clear_verified(self):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            ids=[r[0] for r in c.execute("SELECT id FROM tasks WHERE state='succeeded'")]
            c.executemany("DELETE FROM outputs WHERE task=?",[(i,) for i in ids])
            c.executemany("UPDATE tasks SET state='removed',message='Verified history hidden by user' WHERE id=?",[(i,) for i in ids])
        return len(ids)
