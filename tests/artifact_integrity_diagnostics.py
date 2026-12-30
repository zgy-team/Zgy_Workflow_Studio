"""Bounded, test-only artifact witness failure diagnostics (no private values)."""
from contextlib import contextmanager, ExitStack
import json
import os
from pathlib import Path
import re
import stat
import sys
import threading
from unittest.mock import patch

from workflow_studio.module_paths import safe_path
from workflow_studio.runtime import artifact_binding as binding
from workflow_studio import web_artifact_integrity as integrity

STAGES = frozenset(("producer","output-root","output-path","receipt","receipt-binding",
                    "output-digest","receipt-readback"))
_MESSAGES = {
    "产物路径不是精确本地路径":"path-not-canonical",
    "授权产物目录不安全":"root-not-canonical",
    "产物不是独立普通文件，无法验证":"not-independent-file",
    "文件打开时身份已变化":"path-fd-identity",
    "读取时文件已变化":"readback-identity",
    "产物文件身份已变化":"expected-identity",
    "本次授权产物目录已变化":"root-identity",
    "后台原始回执不匹配":"receipt-binding",
    "后台原始回执已变化":"receipt-readback",
    "读取超过本次验证时间预算":"time-budget",
    "此产物没有可核对的完整性凭据（旧记录或超出预算），不会重新执行":"missing-witness",
}


def category(error):
    if isinstance(error, str):
        return _MESSAGES.get(error,"unclassified")
    name = type(error).__name__
    return _MESSAGES.get(str(error), name if name in (
        "ValidationError","OSError","FileNotFoundError","PermissionError",
        "ValueError","TypeError","KeyError","AttributeError","UnicodeError","FileExistsError","RuntimeError") else "unclassified")


def _role(path):
    name = Path(path).name.lower()
    if name == "receipt.json":return "receipt"
    if name == "web.json":return "journal"
    if name == "ledger.json":return "ledger"
    if name == "artifact-integrity.json":return "seal"
    if Path(path).suffix.lower() in (".fbx",".obj"):return "output"
    return "root-or-other"


def _flags(path):
    # Only invoked on an actual synthetic test path after a failed operation.
    # All values logged are booleans/categories, never the path or file identity.
    p = Path(path)
    absolute = p.is_absolute()
    canonical = safe = False
    native_equal = "unchecked"
    try:canonical = str(p.resolve(strict=True)) == str(p)
    except (OSError,ValueError):pass
    try:
        safe_path(p)
        safe = True
    except (OSError,ValueError):pass
    if os.name == "nt" and safe:
        try:
            if stat.S_ISREG(p.lstat().st_mode):
                from workflow_studio.runtime.windows_artifact_identity import record_path,record_fd
                with p.open("rb") as stream:
                    native_equal = "yes" if record_path(p) == record_fd(stream.fileno()) else "no"
        except (OSError,ValueError):native_equal = "unavailable"
    return "absolute=%s canonical=%s linkSafe=%s sameNativeID=%s" % (
        str(absolute).lower(),str(canonical).lower(),str(safe).lower(),native_equal)


def _emit(text):
    print("ARTIFACT_TEST_DIAGNOSTIC "+text,file=sys.stderr,flush=True)


def _entry_stage(entry):
    if not isinstance(entry,dict):return "missing"
    if "error" not in entry:return "ready"
    stage = entry.get("stage")
    return "capture-error-"+(stage if stage in STAGES else "unclassified")


def witness_status(journal, run_id, node_index):
    """Summarize known test-owned persisted seal/ledger without exporting content."""
    if not isinstance(run_id,str) or re.fullmatch(r"[a-f0-9]{32}",run_id) is None:
        return "selector-invalid"
    folder = Path(journal)/run_id
    def read_fixed(filename):
        path = safe_path(folder/filename)
        try:
            info = path.lstat()
        except FileNotFoundError:return "missing",None
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= 1024*1024:
            return "invalid",None
        with path.open("rb") as f:raw = f.read(1024*1024+1)
        if len(raw) != info.st_size:return "invalid",None
        try:doc=json.loads(raw)
        except (ValueError,TypeError,UnicodeError):return "invalid",None
        return ("ready",doc) if isinstance(doc,dict) else ("invalid",None)
    try:
        ledger_status,ledger=read_fixed("ledger.json")
        if ledger_status=="ready":
            state=ledger.get("state")
            ledger_status=state if state in ("succeeded","failed","cancelled","unknown") else "unclassified"
        seal_status,seal=read_fixed("artifact-integrity.json")
        entry_status="unavailable"
        if seal_status=="ready":
            payload=seal.get("payload")
            entries=payload.get("artifacts") if isinstance(payload,dict) else None
            entry_status=_entry_stage(entries.get(str(node_index))) if isinstance(entries,dict) else "invalid"
        return "ledger=%s seal=%s entry=%s" % (ledger_status,seal_status,entry_status)
    except (ValueError,OSError,TypeError,KeyError):return "witness-read-unavailable"


@contextmanager
def observe_witness_failures():
    """Observe actual private capture/seal calls; behavior and exceptions unchanged."""
    active = threading.local()
    capture, seal = binding.ArtifactWitness.capture, integrity.seal
    regular, digest, root_identity = binding._regular, binding.digest_regular, binding.root_identity

    def file_operation(original, operation):
        def observed(path,*args,**kwargs):
            try:return original(path,*args,**kwargs)
            except (OSError,ValueError,TypeError,KeyError,AttributeError) as exc:
                if getattr(active,"phase",None) in ("capture","seal"):
                    _emit("phase=%s operation=%s role=%s category=%s %s" % (
                        active.phase,operation,_role(path),category(exc),_flags(path)))
                raise
        return observed

    def observed_capture(witness,index,node,request):
        active.phase="capture"
        try:return capture(witness,index,node,request)
        except Exception as exc:
            _emit("phase=capture exception="+category(exc))
            raise
        finally:
            status=_entry_stage(witness.entries.get(str(index)))
            if status not in ("ready","missing"):_emit("phase=capture entry="+status)
            active.phase=None

    def observed_seal(history,witness,ledger):
        active.phase="seal"
        try:return seal(history,witness,ledger)
        except Exception as exc:
            # The runner's normal close may revisit an already completed,
            # exclusively created seal; that expected second attempt isn't
            # evidence of a missing witness.
            if not isinstance(exc,FileExistsError):
                _emit("phase=seal exception="+category(exc))
            raise
        finally:active.phase=None

    with ExitStack() as stack:
        stack.enter_context(patch.object(binding.ArtifactWitness,"capture",observed_capture))
        stack.enter_context(patch.object(integrity,"seal",observed_seal))
        stack.enter_context(patch.object(binding,"_regular",file_operation(regular,"regular")))
        stack.enter_context(patch.object(binding,"root_identity",file_operation(root_identity,"root")))
        stack.enter_context(patch.object(binding,"digest_regular",file_operation(digest,"digest")))
        stack.enter_context(patch.object(integrity,"digest_regular",file_operation(digest,"digest")))
        yield
