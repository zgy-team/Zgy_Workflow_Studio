"""Read-only local Web update status for the project-mode desktop host.

All inputs are supplied by the launcher, never by a release or a Web page.
The projection deliberately has no "active", serving path, or install action:
an intact local choice does not prove the WebView loaded that choice.
"""
from typing import Literal, Optional, TypedDict, Union

from . import web_release
from .web_selection import read_selected_version


class VerifiedChoice(TypedDict):
    version: str
    manifestSha256: str
    nativeApi: int


class VerifiedResourceChoice(VerifiedChoice):
    coreVersion: str
    kitVersion: str
    kitCommit: str


Choice = Union[VerifiedChoice, VerifiedResourceChoice]


UpdateState = Literal["publisher_unconfigured", "no_selection", "selection_unverified",
                      "verification_unavailable", "core_mismatch", "verified_pending"]


class UpdateStatus(TypedDict):
    state: UpdateState
    coreVersion: str
    selection: Optional[Choice]


def inspect_selected_update(*, cache_root, core_version, trusted_public_key=None,
                            native_api=web_release.NATIVE_API) -> UpdateStatus:
    """Project a reverified pending choice without creating a cache or acquiring assets.

    Running native project mode requires the page to match the local Python core
    version exactly; a valid candidate for another core is not a ready update.
    Return only verified identity, never raw exception messages or local paths.
    """
    if type(core_version) is not str or not web_release.VERSION.fullmatch(core_version):
        raise ValueError("An exact local Studio core version is required")
    if type(native_api) is not int or native_api < 1:
        raise ValueError("A positive native API is required")

    def result(state: UpdateState, selected: Optional[Choice] = None) -> UpdateStatus:
        return {"state": state, "coreVersion": core_version, "selection": selected}

    if trusted_public_key is None:
        return result("publisher_unconfigured")
    if type(trusted_public_key) is not bytes or len(trusted_public_key) != 32:
        raise ValueError("Invalid pinned publisher key")
    try:
        chosen = read_selected_version(cache_root=cache_root,
                                       trusted_public_key=trusted_public_key,
                                       native_api=native_api)
    except (FileNotFoundError, ValueError):
        # The reader itself handles absent pointers. Missing evidence after a
        # pointer was found must not be projected as a clean empty installation.
        return result("selection_unverified")
    except (OSError, RuntimeError):
        # May be temporary I/O, permissions, or unavailable verification backend.
        return result("verification_unavailable")
    if chosen is None:
        return result("no_selection")
    if chosen.get("coreVersion", chosen["version"]) != core_version:
        return result("core_mismatch", chosen)
    return result("verified_pending", chosen)
