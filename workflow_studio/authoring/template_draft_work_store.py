"""Independent CAS work copies of indexed immutable template snapshots.

The source snapshot, index, original workflow and installed module library
are never written here. Only a known draft's own state and dedicated lock
can be created. Reads, invalid operations and same-value changes are inert.
"""
import copy
import uuid
from contextlib import contextmanager
from pathlib import Path

from workflow_studio.model import ValidationError
from workflow_studio.module_paths import decode_json
from workflow_studio.runtime.task_profile import _replace
from workflow_studio.storage import _module_lock, _safe_path
from .template_draft_store import (
    TemplateDraftStore, TemplateDraftConflict, _sha, _index_revision,
    _revision, _read_file, _check_lock,
)
from .template_draft_work import TemplateDraftWork, MAX_WORK_BYTES, bounded_work_bytes


class TemplateDraftWorkStore:
    def __init__(self, directory):
        self.root=Path(directory)
        self.frozen=TemplateDraftStore(self.root)

    def _workdir(self, ident):
        return self.root/"workspaces"/_sha(ident)

    def _path(self, ident):
        return self._workdir(ident)/"state.json"

    def _base(self, ident, snapshot_sha256):
        # This is the independently verified *indexed* immutable snapshot.
        # No fallback to an unindexed orphan, installed module or source graph.
        entry,data=self.frozen.load_with_bytes(ident,snapshot_sha256)
        return entry,data,TemplateDraftWork(entry,data)

    def _confirm_base(self, entry, data):
        # Unrelated appended index entries are allowed; this exact member and
        # its raw bytes must still match. load_with_bytes itself checks the
        # index's actual read scope before and after verifying its snapshots.
        try:
            actual,raw=self.frozen.load_with_bytes(entry["id"],entry["snapshot_sha256"])
        except (ValidationError,OSError) as exc:
            raise TemplateDraftConflict("Working draft base could not be reconfirmed") from exc
        if actual!=entry or raw!=data:
            raise TemplateDraftConflict("Working draft base changed during the operation")

    def _raw(self, ident):
        return _read_file(self._path(ident),MAX_WORK_BYTES,missing=True)

    def _read(self, ident, model):
        raw=self._raw(ident)
        return raw,None if raw is None else model.validate(decode_json(raw))

    def _confirm_raw(self, ident, expected):
        try:
            current=self._raw(ident)
        except (ValidationError,OSError) as exc:
            raise TemplateDraftConflict("Working draft revision could not be reconfirmed") from exc
        if current!=expected:
            raise TemplateDraftConflict("Working draft changed during the operation")
        return current

    @contextmanager
    def _locked(self, ident):
        directory=self._workdir(ident)
        lock=directory/".modules.lock"
        _check_lock(lock,missing=True)
        try:
            with _module_lock(directory):
                _check_lock(lock)
                yield
        except RuntimeError as exc:
            if isinstance(exc,TemplateDraftConflict):
                raise
            raise TemplateDraftConflict("Working draft is busy or changed; reread explicitly") from exc

    @staticmethod
    def _result(entry,model,raw,status=None):
        result=dict(id=entry["id"],snapshotSha256=entry["snapshot_sha256"],revision=_revision(raw),
                    eligible=copy.deepcopy(model.eligible))
        if status is not None:
            result["status"]=status
        return result,raw

    def load(self, ident, expected_snapshot_sha256):
        entry,base,model=self._base(ident,expected_snapshot_sha256)
        raw,_=self._read(ident,model)
        self._confirm_base(entry,base)
        confirmed=self._confirm_raw(ident,raw)
        return self._result(entry,model,confirmed)

    def edit(self, ident, expected_snapshot_sha256, expected_revision, operation):
        expected_revision=_index_revision(expected_revision)
        entry,base,model=self._base(ident,expected_snapshot_sha256)
        raw,state=self._read(ident,model)
        if _revision(raw)!=expected_revision:
            raise TemplateDraftConflict("Working draft revision changed; reread explicitly")
        try:
            proposal=model.transition(state,operation)
        except ValidationError:
            # Even a terminal refusal belongs to a real read scope, not a
            # stale empty history. No dedicated directory/lock is created.
            self._confirm_base(entry,base)
            self._confirm_raw(ident,raw)
            raise
        if proposal is None:
            # Same-value is a verified readback, never a saved generation or
            # undo entry, and never creates a lock/workspace just to decline.
            self._confirm_base(entry,base)
            confirmed=self._confirm_raw(ident,raw)
            return self._result(entry,model,confirmed,"unchanged")
        generation=uuid.uuid4().hex
        if state is not None and generation==state["generation"]:
            raise ValidationError("Working draft generation must change")
        candidate=model.document(proposal,generation)
        candidate_bytes=bounded_work_bytes(candidate)
        with self._locked(ident):
            # Same per-draft CAS under the lock. The expensive pure proposal
            # was derived from this exact previously validated raw state.
            self._confirm_base(entry,base)
            self._confirm_raw(ident,raw)
            _replace(_safe_path(self._path(ident)),candidate_bytes)
            try:
                committed,checked=self._read(ident,model)
                if committed!=candidate_bytes or checked!=candidate:
                    raise TemplateDraftConflict("Working draft commit could not be confirmed")
                self._confirm_base(entry,base)
                confirmed=self._confirm_raw(ident,committed)
            except (ValidationError,OSError) as exc:
                # A real replace might already have committed: never return
                # a validation-only refusal or automatically replay.
                raise TemplateDraftConflict("Working draft commit could not be confirmed") from exc
            return self._result(entry,model,confirmed,"saved")
