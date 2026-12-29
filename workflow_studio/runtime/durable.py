"""Durable batch completion proof. Hash once before publication; recheck on resume."""
import hashlib
import json
import os
from pathlib import Path
import re
import time
import shutil
import stat
from contextlib import contextmanager
from .model import read_document
from .receipt import validate_request

CHUNK=4*1024*1024
HEX=re.compile(r"[0-9a-f]{64}\Z")
TOKEN=re.compile(r"[0-9a-f]{32}\Z")
PREFIX="[ZGY_BATCH_PROGRESS] "

def progress(stage,done=None,total=None,detail=""):
    print(PREFIX+json.dumps(dict(stage=stage,done=done,total=total,detail=detail),ensure_ascii=True),flush=True)

def stat_record(path):
    p=Path(path)
    if p.is_symlink() or not p.is_file():raise OSError("Expected a regular artifact: "+str(p))
    s=p.stat()
    if s.st_size<=0:raise OSError("Empty artifact: "+str(p))
    return dict(size=s.st_size,mtime_ns=s.st_mtime_ns)

def digest_file(path,notify=None,cancel=None):
    before=stat_record(path);h=hashlib.sha256();done=0
    with Path(path).open("rb") as f:
        while True:
            if cancel and cancel():raise InterruptedError("Integrity verification paused")
            block=f.read(CHUNK)
            if not block:break
            h.update(block);done+=len(block)
            if notify:notify(len(block))
    if done!=before["size"] or stat_record(path)!=before:raise OSError("Artifact changed during verification: "+str(path))
    return dict(before,sha256=h.hexdigest())

def hash_staged(stage,names,outputs):
    total=sum(stat_record(Path(stage)/n)["size"] for n in names);done=0
    result=[];last=time.monotonic();progress("校验产物",0,total)
    def tick(n):
        nonlocal done,last
        done+=n
        now=time.monotonic()
        if done==total or now-last>=.1:
            progress("校验产物",done,total);last=now
    for name,dst in zip(names,outputs):
        proof=digest_file(Path(stage)/name,tick)
        result.append(dict(proof,path=str(Path(dst).absolute())))
    return result

def _write_new(path,value):
    p=Path(path)
    with p.open("xb") as f:
        f.write(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf8"));f.flush();os.fsync(f.fileno())

def write_started(token,receipt,started):
    validate_request(token,receipt)
    p=Path(started)
    if p!=Path(receipt).parent/"started.json" or os.path.lexists(p):raise ValueError("Invalid batch start marker")
    _write_new(p,dict(schema=1,run_id=token,pid=os.getpid()))

def write_receipt(token,path,proofs):
    target=validate_request(token,path)
    for row in proofs:
        if stat_record(row["path"])!={k:row[k] for k in ("size","mtime_ns")}:raise OSError("Output changed before completion proof")
    _write_new(target,dict(schema=2,run_id=token,artifacts=proofs))

def read_proof(token,path,outputs):
    p=Path(path)
    if not TOKEN.fullmatch(token) or p.is_symlink() or p.stat().st_size>1024*1024:raise ValueError("Invalid durable receipt")
    doc=read_document(p)
    if not isinstance(doc,dict) or set(doc)!={"schema","run_id","artifacts"} or type(doc["schema"]) is not int or doc["schema"]!=2 or doc["run_id"]!=token:
        raise ValueError("Wrong durable receipt identity")
    rows=doc["artifacts"]
    if not isinstance(rows,list) or len(rows)!=len(outputs):raise ValueError("Wrong artifact count")
    for row,path in zip(rows,outputs):
        if not isinstance(row,dict) or set(row)!={"path","size","mtime_ns","sha256"} or row["path"]!=str(Path(path).absolute()) or type(row["size"]) is not int or type(row["mtime_ns"]) is not int or not isinstance(row["sha256"],str) or not HEX.fullmatch(row["sha256"]):
            raise ValueError("Wrong artifact receipt")
        if stat_record(path)!={k:row[k] for k in ("size","mtime_ns")}:raise OSError("Artifact size/time changed: "+str(path))
    return rows

def verify_full(token,path,outputs,notify=None,cancel=None):
    rows=read_proof(token,path,outputs)
    total=sum(r["size"] for r in rows);done=0
    def tick(n):
        nonlocal done
        done+=n
        if notify:notify(done,total)
    for row in rows:
        got=digest_file(row["path"],tick,cancel)
        if got!={k:row[k] for k in ("size","mtime_ns","sha256")}:raise OSError("Artifact digest mismatch: "+row["path"])
    return rows


def _stage_path(root,token):
    if not isinstance(token,str) or not TOKEN.fullmatch(token):raise ValueError("Invalid batch stage token")
    root=Path(root)
    if not root.is_absolute() or not root.is_dir():raise ValueError("Missing output directory")
    root=root.resolve()
    return root/(".zgy-batch-"+token)

def _reparse(path):
    info=path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info,"st_file_attributes",0)&0x400)

def cleanup_owned_stage(root,token):
    """Only delete the exact private directory created for this attempt, never final files."""
    stage=_stage_path(root,token)
    if not os.path.lexists(stage):return False
    if _reparse(stage) or not stage.is_dir() or stage.resolve().parent!=Path(root).resolve():
        raise OSError("Unexpected batch stage path; cleanup refused")
    marker=stage/".zgy-owner.json"
    if not marker.is_file() or _reparse(marker) or marker.stat().st_size>4096:
        raise OSError("Missing safe ownership marker; cleanup refused")
    if read_document(marker)!={"schema":1,"run_id":token,"root":str(stage.parent)}:
        raise OSError("Batch stage ownership marker mismatch")
    entries=[p for p in stage.iterdir() if p!=marker]
    # Never traverse reparse points; preflight each directory tree before any deletion.
    for entry in entries:
        if _reparse(entry) or stage.resolve() not in entry.resolve().parents:
            raise OSError("Unexpected link in private batch stage")
        if entry.is_dir():
            for base,dirs,files in os.walk(entry,followlinks=False):
                for name in dirs+files:
                    if _reparse(Path(base)/name):raise OSError("Unexpected nested link in private batch stage")
    for entry in entries:
        if entry.is_dir():shutil.rmtree(entry)
        else:entry.unlink()
    marker.unlink();stage.rmdir()
    return True

@contextmanager
def stage_directory(root,token):
    stage=_stage_path(root,token);stage.mkdir(exist_ok=False)
    marker=stage/".zgy-owner.json"
    _write_new(marker,dict(schema=1,run_id=token,root=str(stage.parent)))
    try:yield stage
    finally:
        try:cleanup_owned_stage(root,token)
        except (OSError,ValueError) as exc:
            print("[BATCH] Retained private stage for inspection: "+str(exc),flush=True)
