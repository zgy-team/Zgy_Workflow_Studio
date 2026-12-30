"""Session-local coordinator for explicit trusted Web resource operations.

No route serves a remote payload. A selected resource becomes only a pending
preference; the actual HTTP resource mapping remains frozen for this session.
"""
import copy
from contextlib import nullcontext
import threading
import time

from . import web_release, web_selection, web_local_catalog
from .web_download import download_and_prepare


class ResourceBusy(RuntimeError):
    """An unrelated operation is already running."""
    def __init__(self, status):
        self.status = status


class WebResourceManager:
    def __init__(self, config, *, core_version, loaded, activity=None):
        from .web_release_index import OfficialReleaseIndex
        if activity is not None and not callable(activity):
            raise ValueError("Trusted resource activity factory required")
        # Optional private launcher admission lease. Ordinary launchers have
        # no close gate. Do not expose this factory through Web request data.
        self._activity = nullcontext if activity is None else activity
        self._config = config
        self._core = core_version
        self._index = OfficialReleaseIndex(config, core_version=core_version)
        self._lock = threading.Lock()
        self._running = None
        self._entries = []
        self._valid_until = 0
        self._truncated = False
        self._state = "idle"
        self._operation = None
        self._message = ""
        self._loaded = None if loaded is None else dict(
            resourceVersion=loaded.resource_version, kitVersion=loaded.kit_version,
            manifestSha256=loaded.manifest_sha256)
        self._pending_state, self._pending = self._read_pending()
        self._local_entries = []
        self._local_state = "idle"
        self._local_truncated = False
        self._seen_digest = {}
        self._conflict_overflow = False
        if self._loaded is not None:
            self._observe([dict(version=self._loaded["resourceVersion"], manifestSha256=self._loaded["manifestSha256"])])
        if self._pending is not None:
            self._observe([self._pending])
        self._closed = False

    @property
    def _trust(self):
        return dict(cache_root=self._config.cache_root,
                    trusted_public_key=self._config.public_key,
                    native_api=self._config.native_api,verifier=self._config.verifier)

    def _read_pending(self):
        try:
            selection = web_selection.read_selected_version(**self._trust)
        except Exception:
            return "unverified", None
        if selection is None:
            return "none", None
        if selection.get("coreVersion", selection["version"]) != self._core:
            return "incompatible_pending", selection
        return "verified_pending", selection

    def _is_prepared(self, entry):
        if entry["state"] != "verified_compatible_manifest":
            return False
        try:
            actual = web_selection._verified(
                self._config.cache_root, entry["version"], entry["manifestSha256"],
                self._config.public_key, self._config.native_api, verifier=self._config.verifier)
            return (actual.get("coreVersion") == self._core
                    and actual.get("kitVersion") == entry["kitVersion"]
                    and actual.get("kitCommit") == entry["kitCommit"])
        except Exception:
            return False

    def _observe(self, rows):
        # Only identities already authenticated by a trusted backend enter this
        # bounded memory. Expired/failed network checks never erase a conflict.
        for row in rows:
            version, digest = row.get("version"), row.get("manifestSha256")
            if (type(version) is not str or not web_release.RESOURCE_VERSION.fullmatch(version)
                    or type(digest) is not str or not web_release.SHA.fullmatch(digest)):
                continue
            if version in self._seen_digest:
                if self._seen_digest[version] != digest:
                    self._seen_digest[version] = None
            elif len(self._seen_digest) < 128:
                self._seen_digest[version] = digest
            else:
                self._conflict_overflow = True

    def _conflicted(self, version):
        return self._conflict_overflow or (version in self._seen_digest and self._seen_digest[version] is None)

    def _visible_entries(self, rows):
        return [dict(row, state="identity_conflict", prepared=False) if self._conflicted(row["version"]) else row
                for row in rows]

    def _status(self):
        return copy.deepcopy(dict(api=1,state=self._state,operation=self._operation,
                                  message=self._message,entries=self._visible_entries(self._entries),truncated=self._truncated,
                                  localEntries=self._visible_entries(self._local_entries),localState=self._local_state,
                                  localTruncated=self._local_truncated,conflictTrackingFull=self._conflict_overflow,
                                  validForSeconds=max(0,min(60,int(self._valid_until-time.monotonic()))),
                                  selection=self._pending,selectionState=self._pending_state,
                                  loaded=self._loaded))

    def dispatch(self, request):
        if not isinstance(request, dict) or type(request.get("api")) is not int or request["api"] != 1:
            raise ValueError("Unsupported Web resource request")
        action = request.get("action")
        if action not in ("status", "check", "prepare", "select", "check-local", "select-local"):
            raise ValueError("Unsupported Web resource action")
        expected = {"api", "action"} | ({"version", "manifestSha256"} if action in ("prepare", "select", "select-local") else set())
        if set(request) != expected:
            raise ValueError("Unexpected Web resource fields")
        version = request.get("version")
        digest = request.get("manifestSha256")
        if action in ("prepare", "select", "select-local") and (
                type(version) is not str or not web_release.RESOURCE_VERSION.fullmatch(version)
                or type(digest) is not str or not web_release.SHA.fullmatch(digest)):
            raise ValueError("An exact resource version and manifest identity are required")
        identity = (action, version, digest)
        with self._lock:
            if action == "status":
                return self._status()
            if self._closed:
                raise ValueError("Web resource manager is closed")
            if self._running is not None:
                if identity == self._running:
                    return self._status()
                raise ResourceBusy(self._status())
            selected = None
            if action in ("prepare", "select", "select-local"):
                if self._conflicted(version):
                    raise ValueError("Conflicting verified resource identities; selection disabled")
                rows = self._local_entries if action == "select-local" else self._entries
                expected_state = "verified_compatible_local" if action == "select-local" else "verified_compatible_manifest"
                selected = next((row for row in rows if
                                 row["version"] == version and row.get("manifestSha256") == digest
                                 and row["state"] == expected_state), None)
                if selected is None:
                    raise ValueError("Check this compatible signed resource before choosing it")
                if action == "prepare" and time.monotonic() >= self._valid_until:
                    raise ValueError("Release check expired; check again before downloading")
                if action in ("select", "select-local") and not selected["prepared"]:
                    raise ValueError("Prepare this resource before choosing it")
            # Obtain the worker's lease *before* launching the thread.
            # The HTTP request can return while this operation continues;
            # acquiring inside _perform would allow a close seal to race it.
            # The trusted close verifier must not acquire the manager mutex.
            lease = self._activity()
            lease.__enter__()
            try:
                if action == "check":
                    self._entries = []
                    self._valid_until = 0
                    self._truncated = False
                if action == "check-local":
                    self._local_entries = []
                    self._local_state = "checking"
                    self._local_truncated = False
                self._running = identity
                self._operation = action
                self._state = "running"
                self._message = ""
                threading.Thread(target=self._perform_admitted,args=(identity,copy.deepcopy(selected),lease),daemon=True).start()
            except Exception:
                # No worker owns the lease when construction/start fails.
                # The pre-existing manager contract reports failure, never
                # repeats a resource mutation or claims success.
                lease.__exit__(None,None,None)
                self._running = None
                if action == "check-local":
                    self._local_state = "unavailable"
                self._state = "failed"
                self._message = "无法开始资源操作。"
                return self._status()
            return self._status()

    def _perform_admitted(self, identity, selected, lease):
        try:
            self._perform(identity, selected)
        except Exception:
            # A projection failure must not leave a forever-running label,
            # stale selected identity, or a leaked admission reservation.
            # The result is unknown; no additional mutation is attempted.
            with self._lock:
                self._pending_state, self._pending = "unverified",None
                if identity[0] == "check-local":
                    self._local_state = "unavailable"
                self._state = "failed"
                self._message = "资源操作结果未确认，请核对待选记录。"
                self._running = None
        finally:
            lease.__exit__(None,None,None)

    def _perform(self, identity, selected):
        action, version, digest = identity
        result, entries, deadline = None, None, None
        success = False
        message = ""
        try:
            if action == "check":
                index = self._index.read(force=True)
                if index["state"] != "checked":
                    raise ValueError("Official release index unavailable")
                entries = []
                for row in index["entries"]:
                    entry = dict(version=row["resourceVersion"],state=row["state"])
                    for field in ("manifestSha256","coreVersion","kitVersion","kitCommit","nativeApi","archiveSize"):
                        if field in row:
                            entry[field] = row[field]
                    entry["prepared"] = self._is_prepared(entry)
                    entries.append(entry)
                deadline = time.monotonic()+index["validForSeconds"]
            elif action == "check-local":
                local = web_local_catalog.list_prepared_resources(self._config, core_version=self._core)
                if local["state"] != "checked":
                    raise ValueError("Local resource catalog unavailable")
            elif action == "select-local":
                result = web_local_catalog.select_local_resource(self._config, resource_version=version,
                    manifest_sha256=digest, core_version=self._core)
            elif action == "prepare":
                result = download_and_prepare(self._config,resource_version=version,
                                              core_version=self._core,expected_manifest_sha256=digest)
                if (result["manifestSha256"] != digest or result["kitVersion"] != selected["kitVersion"]
                        or result["kitCommit"] != selected["kitCommit"]
                        or not self._is_prepared(selected)):
                    raise ValueError("Prepared resource differs from checked identity")
            else:
                result = web_selection.select_prepared_version(
                    expected_version=version,expected_manifest_sha256=digest,
                    expected_core_version=self._core,**self._trust)
            success = True
            message = {"check":"发布清单已核验。","prepare":"完整资源已准备，尚未选择启用。",
                       "select":"已记录待选资源，本次界面不会切换。",
                       "check-local":"本机完整资源已核验。","select-local":"已记录本机待选资源，本次界面不会切换。"}[action]
        except Exception:
            message = {"check":"检查失败，旧列表已失效。",
                       "prepare":"下载或验证资源失败，当前界面不变。",
                       "select":"选择失败，未强制覆盖原待选记录。",
                       "check-local":"本机资源检查失败。","select-local":"本机选择失败，原待选记录不强制覆盖。"}[action]
        pending_state, pending = self._read_pending()
        prepared = self._is_prepared(selected) if selected is not None else False
        with self._lock:
            self._pending_state, self._pending = pending_state,pending
            if pending is not None:
                self._observe([pending])
            if action == "check" and success:
                self._observe(entries)
                self._entries, self._valid_until = entries,deadline
                self._truncated = index["truncated"]
            elif action == "check-local":
                self._local_state = "checked" if success else "unavailable"
                if success:
                    self._observe(local["entries"])
                    self._local_entries, self._local_truncated = local["entries"],local["truncated"]
            elif action == "select-local":
                # The selection independently reverified the tree and pointer.
                # On failure the prior read-only result is no longer offered.
                if not success:
                    self._local_entries = [dict(version=row["version"], state="local_unverified", prepared=False)
                                           if row["version"] == version else row for row in self._local_entries]
            elif action in ("prepare", "select"):
                for entry in self._entries:
                    if entry["version"] == version and entry.get("manifestSha256") == digest:
                        entry["prepared"] = prepared
            self._state = "complete" if success else "failed"
            self._message = message
            self._running = None

    def close(self):
        # In-flight transfers are bounded and not interrupted mid-publication.
        # No automatic activation, no further jobs admitted.
        with self._lock:
            self._closed = True
