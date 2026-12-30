"""Session-local coordinator for explicit trusted Web resource operations.

No route serves a remote payload. A selected resource becomes only a pending
preference; the actual HTTP resource mapping remains frozen for this session.
"""
import copy
import threading
import time

from . import web_release, web_selection
from .web_download import download_and_prepare


class ResourceBusy(RuntimeError):
    """An unrelated operation is already running."""
    def __init__(self, status):
        self.status = status


class WebResourceManager:
    def __init__(self, config, *, core_version, loaded):
        from .web_release_index import OfficialReleaseIndex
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
        self._closed = False

    @property
    def _trust(self):
        return dict(cache_root=self._config.cache_root,
                    trusted_public_key=self._config.public_key,
                    native_api=self._config.native_api)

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
                self._config.public_key, self._config.native_api)
            return (actual.get("coreVersion") == self._core
                    and actual.get("kitVersion") == entry["kitVersion"]
                    and actual.get("kitCommit") == entry["kitCommit"])
        except Exception:
            return False

    def _status(self):
        return copy.deepcopy(dict(api=1,state=self._state,operation=self._operation,
                                  message=self._message,entries=self._entries,truncated=self._truncated,
                                  validForSeconds=max(0,min(60,int(self._valid_until-time.monotonic()))),
                                  selection=self._pending,selectionState=self._pending_state,
                                  loaded=self._loaded))

    def dispatch(self, request):
        if not isinstance(request, dict) or type(request.get("api")) is not int or request["api"] != 1:
            raise ValueError("Unsupported Web resource request")
        action = request.get("action")
        if action not in ("status", "check", "prepare", "select"):
            raise ValueError("Unsupported Web resource action")
        expected = {"api", "action"} | ({"version", "manifestSha256"} if action in ("prepare", "select") else set())
        if set(request) != expected:
            raise ValueError("Unexpected Web resource fields")
        version = request.get("version")
        digest = request.get("manifestSha256")
        if action in ("prepare", "select") and (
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
            if action in ("prepare", "select"):
                selected = next((row for row in self._entries if
                                 row["version"] == version and row.get("manifestSha256") == digest
                                 and row["state"] == "verified_compatible_manifest"), None)
                if selected is None:
                    raise ValueError("Check this compatible signed resource before choosing it")
                if action == "prepare" and time.monotonic() >= self._valid_until:
                    raise ValueError("Release check expired; check again before downloading")
                if action == "select" and not selected["prepared"]:
                    raise ValueError("Prepare this resource before choosing it")
            if action == "check":
                self._entries = []
                self._valid_until = 0
                self._truncated = False
            self._running = identity
            self._operation = action
            self._state = "running"
            self._message = ""
            try:
                threading.Thread(target=self._perform,args=(identity,copy.deepcopy(selected)),daemon=True).start()
            except RuntimeError:
                self._running = None
                self._state = "failed"
                self._message = "无法开始资源操作。"
                return self._status()
            return self._status()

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
                       "select":"已记录待选资源，本次界面不会切换。"}[action]
        except Exception:
            message = {"check":"检查失败，旧列表已失效。",
                       "prepare":"下载或验证资源失败，当前界面不变。",
                       "select":"选择失败，未强制覆盖原待选记录。"}[action]
        pending_state, pending = self._read_pending()
        prepared = self._is_prepared(selected) if selected is not None else False
        with self._lock:
            self._pending_state, self._pending = pending_state,pending
            if action == "check" and success:
                self._entries, self._valid_until = entries,deadline
                self._truncated = index["truncated"]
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
