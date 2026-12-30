"""Explicit Windows source developer owner launcher. No arbitrary path/command input."""
from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
try:
    import tomllib
except ImportError:
    tomllib = None

# Check/run do not leave generated local Python caches.
sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    # The Windows wrapper uses -I; restore only our trusted fixed tools dir.
    sys.path.insert(0, str(ROOT / "tools"))
MARKER = ".p4-owner-dev"
CI_MARKER = ".p4-owner-dev-ci"
IDENTITY = ".p4-owner-dev-build.json"
LOCK = ".p4-owner-dev.lock"
WEB = "desktop/web"
DEV_DIST = WEB + "/owner-dev-dist"
STAGE_DIST = DEV_DIST + ".stage"
PREVIOUS_DIST = DEV_DIST + ".previous"
NATIVE = "desktop/native"
EXE = "launchers/windows/native/ZgyWorkflowStudio.DevOwner.exe"
FIXED = "launchers/windows/native/ZgyWorkflowStudio.exe"
STAGE_EXE = EXE + ".stage"
PREVIOUS_EXE = EXE + ".previous"
TARGET = NATIVE + "/target"
BUILD_EXE = TARGET + "/x86_64-pc-windows-msvc/release/examples/owner-window-dev.exe"
PYTHON = ".venv/Scripts/python.exe"
PROFILE = ".owner-dev-profile"
SCHEMA = 1
MARK = b"developer-safe-close"
HOOK = b"__STUDIO_DEV_OWNER_CLOSE__"
MAX_META = 1024 * 1024
REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)
SOURCE_DIRS = (
    "workflow_studio", "workflow_studio_blender", "registry",
    NATIVE + "/src", NATIVE + "/examples", NATIVE + "/protocol/src",
    NATIVE + "/capabilities", NATIVE + "/embedded", NATIVE + "/icons",
    WEB + "/src", WEB + "/build", WEB + "/tools", WEB + "/public",
)
SOURCE_FILES = (
    "launch_web_studio.py", "tools/studio_native_authoring.py", "tools/export_web_snapshot.py",
    "tools/owner_dev_launcher.py", "tools/build_web_studio.py", "tools/kit_build_release.py",
    "launchers/windows/StartDevOwner.cmd",
    NATIVE + "/Cargo.toml", NATIVE + "/Cargo.lock", NATIVE + "/protocol/Cargo.toml",
    NATIVE + "/build.rs", NATIVE + "/tauri.conf.json",
    WEB + "/index.html", WEB + "/package.json", WEB + "/package-lock.json",
    WEB + "/vite.config.js", WEB + "/kit-lock.json",
)


class LaunchError(RuntimeError):
    pass


def require(ok, reason):
    if not ok:
        raise LaunchError(reason)


def safe(root, rel, *, exists=True, directory=False):
    """Only fixed project-relative paths; reject links/reparse points."""
    path = root / rel
    for part in (path, *path.parents):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info, "st_file_attributes", 0) & REPARSE,
                "Path contains a link/reparse point: " + rel)
    if exists:
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode), "Unexpected path type: " + rel)
    return path


def bounded(root, rel, limit):
    path = safe(root, rel)
    require(path.stat().st_size <= limit, "Local record too large: " + rel)
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    require(len(raw) <= limit, "Local record too large: " + rel)
    return raw


def file_digest(root, rel):
    path = safe(root, rel)
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return {"sha256": h.hexdigest(), "size": path.stat().st_size}


def tree_digest(root, rel, *, source=False):
    start = safe(root, rel, directory=True)
    entries = {}
    for directory, dirs, files in os.walk(start, followlinks=False):
        if source:
            dirs[:] = [d for d in dirs if d not in ("__pycache__", ".git", "node_modules", "target", "gen")]
        for d in dirs:
            safe(root, (Path(directory) / d).relative_to(root).as_posix(), directory=True)
        for name in files:
            if source and (name.endswith((".pyc", ".pyo")) or name.startswith(".")):
                continue
            path = Path(directory) / name
            key = path.relative_to(start).as_posix()
            entries[key] = file_digest(root, path.relative_to(root).as_posix())
    require(entries, "Empty tree: " + rel)
    return {k: entries[k] for k in sorted(entries)}


def json_load(raw):
    def unique(pairs):
        out = {}
        for k, v in pairs:
            require(k not in out, "Duplicate JSON identity field")
            out[k] = v
        return out
    return json.loads(raw, object_pairs_hook=unique)


def version(root):
    require(tomllib is not None, "Developer launcher requires Python 3.11+ (no automatic installation)")
    tree = ast.parse(bounded(root, "workflow_studio/version.py", 8192).decode("utf8"))
    values = [n.value.value for n in tree.body if isinstance(n, ast.Assign)
              and any(isinstance(t, ast.Name) and t.id == "__version__" for t in n.targets)
              and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)]
    require(len(values) == 1 and re.fullmatch(r"0\.1\.[0-9]+-dev", values[0]), "Invalid unique core source version")
    value = values[0]
    native = tomllib.loads(bounded(root, NATIVE + "/Cargo.toml", 65536).decode("utf8"))
    tauri = json_load(bounded(root, NATIVE + "/tauri.conf.json", 65536))
    package = json_load(bounded(root, WEB + "/package.json", 65536))
    snapshot = json_load(bounded(root, WEB + "/src/snapshot.json", 8 * MAX_META))
    lock = json_load(bounded(root, WEB + "/package-lock.json", 8 * MAX_META))
    require(value == native["package"]["version"] == tauri["version"] == package["version"]
            == snapshot["productVersion"] == lock["version"] == lock["packages"][""]["version"],
            "Core/native/Web source versions differ; synchronize source before building")
    return value


def source_identity(root):
    entries = {}
    for name in SOURCE_FILES:
        entries[name] = file_digest(root, name)
    for name in SOURCE_DIRS:
        path = safe(root, name, exists=False)
        # Web public is optional in this project; any actual extra files count.
        if name in (WEB + "/public", "workflow_studio_blender") and not path.exists():
            continue
        for key, digest in tree_digest(root, name, source=True).items():
            entries[name + "/" + key] = digest
    raw = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode("utf8")
    return hashlib.sha256(raw).hexdigest()


def kit_identity(root):
    if __package__:
        from .kit_build_release import validate_lock
    else:
        from kit_build_release import validate_lock
    data = json_load(bounded(root, WEB + "/kit-lock.json", MAX_META))
    validate_lock(data)
    return {"version": data["version"], "commit": data["commit"],
            "lock": file_digest(root, WEB + "/kit-lock.json")}


class ResourceHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.assets = []
        self.invalid = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "meta":
            name = attrs.get("name")
            if name and name.startswith("studio-"):
                self.meta.setdefault(name, []).append(attrs.get("content"))
        if tag == "script":
            path = attrs.get("src", "")
            if not path.startswith("./assets/") or not re.fullmatch(r"\./assets/[A-Za-z0-9_.-]+\.js", path):
                self.invalid = True
            else:
                self.assets.append(path[2:])
        if tag == "link" and attrs.get("rel") in ("stylesheet", "modulepreload"):
            path = attrs.get("href", "")
            suffix = "css" if attrs.get("rel") == "stylesheet" else "js"
            if not re.fullmatch(r"\./assets/[A-Za-z0-9_.-]+\." + suffix, path):
                self.invalid = True
            else:
                self.assets.append(path[2:])


def generated_resource_tree(root, rel):
    tree = tree_digest(root, rel)
    require(set(tree) and len(tree) <= 128 and "index.html" in tree, "Developer resource file set is invalid")
    require(all(name == "index.html" or re.fullmatch(r"assets/[A-Za-z0-9_.-]+\.(js|css|svg|png|woff2)", name)
                or name in ("UI-KIT-LICENSE.txt", "UI-KIT-NOTICE.txt", "VUE-LICENSE.txt") for name in tree),
            "Developer bundle includes unexpected files; preserve it and move aside manually")
    return tree


def resource_identity(root, rel, core, kit):
    tree = generated_resource_tree(root, rel)
    require({"UI-KIT-LICENSE.txt", "VUE-LICENSE.txt"} <= set(tree), "Developer bundle is missing dependency licence notices")
    parser = ResourceHTML()
    parser.feed(bounded(root, rel + "/index.html", MAX_META).decode("utf8"))
    require(parser.meta == {
        "studio-product-version": [core], "studio-ui-kit-version": [kit["version"]],
        "studio-ui-kit-commit": [kit["commit"]], "studio-owner-dev": ["enabled"],
    }, "Developer bundle identity/version/Kit differs")
    require(not parser.invalid and parser.assets and all(p in tree for p in parser.assets)
            and any(p.endswith(".js") for p in parser.assets), "Developer bundle has invalid/missing entry")
    require(any(HOOK in bounded(root, rel + "/" + p, 8 * MAX_META) for p in tree if p.endswith(".js")),
            "Developer owner hook missing from built bundle")
    return tree


def pe_identity(root, rel):
    p = safe(root, rel)
    with p.open("rb") as f:
        lead = f.read(64)
        require(len(lead) == 64 and lead[:2] == b"MZ", "Developer EXE is not a PE image")
        offset = struct.unpack_from("<I", lead, 60)[0]
        require(64 <= offset <= 1024 * 1024, "Invalid PE header")
        f.seek(offset)
        header = f.read(26)
        require(len(header) == 26 and header[:4] == b"PE\0\0"
                and struct.unpack_from("<H", header, 4)[0] == 0x8664
                and struct.unpack_from("<H", header, 24)[0] == 0x20B, "Developer EXE is not Windows x64 PE32+")
    return file_digest(root, rel)


def ordinary_proof(root):
    # Ensure an explicit developer build never rewrites these existing assets.
    return {"fixedExe": file_digest(root, FIXED),
            "normalDist": tree_digest(root, WEB + "/dist"),
            "snapshot": file_digest(root, WEB + "/src/snapshot.json")}


def compiled_identity(core, source, ci):
    return {"schema": 1, "kind": "source-dev-owner", "core": core, "protocol": 4,
            "profile": "ci-fixture" if ci else "developer", "sourceSha256": source}


def record(root, ci, bundle=DEV_DIST, binary=EXE):
    core = version(root)
    kit = kit_identity(root)
    source = source_identity(root)
    return {"schema": SCHEMA, "kind": "local-source-build-not-signature",
            "core": core, "kit": kit, "sourceSha256": source,
            "compiled": compiled_identity(core, source, ci), "exe": pe_identity(root, binary),
            "resources": resource_identity(root, bundle, core, kit)}


def marker_ok(root):
    return bounded(root, MARKER, 64) == MARK


def verify(root, ci):
    require(marker_ok(root), "Developer opt-in missing or invalid; explicitly build first")
    before = ordinary_proof(root)
    require(not any(safe(root, p, exists=False).exists() for p in (STAGE_DIST, STAGE_EXE, PREVIOUS_DIST, PREVIOUS_EXE)),
            "Previous developer staging/recovery files remain; inspect before rebuilding or running")
    actual = record(root, ci)
    saved = json_load(bounded(root, IDENTITY, MAX_META))
    require(saved == actual, "Developer build identity stale or mismatched: explicitly rebuild, never use fixed EXE as fallback")
    # Normal assets are not launch inputs; this proof is only read locally.
    require(ordinary_proof(root) == before, "Ordinary resources changed during check")
    return actual


def command(name):
    value = shutil.which(name)
    require(value is not None, "Missing build dependency: " + name)
    return value


def run_command(args, *, root, env=None):
    subprocess.run([str(x) for x in args], cwd=str(root), env=env, check=True)


@contextlib.contextmanager
def workspace_lock(root, action):
    path = safe(root, LOCK, exists=False)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise LaunchError("DevOwner build/run lock exists. Confirm no developer process is active before manual recovery; lock not removed automatically") from None
    try:
        os.write(fd, f"{action} pid={os.getpid()}\n".encode("ascii"))
        os.close(fd)
        fd = None
        yield
    finally:
        if fd is not None:
            os.close(fd)
        path.unlink()


def ensure_venv(root):
    venv = safe(root, ".venv", exists=False)
    if not venv.exists():
        run_command([sys.executable, "-m", "venv", "--without-pip", venv], root=root)
    require(safe(root, PYTHON).is_file(), "Existing .venv incomplete; repair manually (not overwritten)")
    check_python(root)


def check_python(root):
    p = safe(root, PYTHON)
    out = subprocess.check_output([str(p), "-I", "-S", "-B", "-c",
                                   "import sys;print('.'.join(map(str,sys.version_info[:3])))"],
                                  cwd=str(root), text=True, timeout=15).strip()
    require(re.fullmatch(r"\d+\.\d+\.\d+", out) is not None and
            tuple(map(int, out.split("."))) >= (3, 8, 0), "Developer sidecar .venv must use Python 3.8+")
    return out


def atomic_json(root, name, value):
    path = safe(root, name, exists=False)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=path.parent,
                                     prefix=path.name + ".", suffix=".tmp", delete=False) as f:
        tmp = Path(f.name)
        json.dump(value, f, ensure_ascii=True, sort_keys=True, indent=2)
        f.write("\n")
    try:
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def ensure_marker(root):
    p = safe(root, MARKER, exists=False)
    if p.exists():
        require(marker_ok(root), "Developer opt-in marker exists but is invalid; not overwritten")
    else:
        with p.open("xb") as f:
            f.write(MARK)


def publish(root, meta):
    """Swap only dedicated generated developer outputs; rollback caught failures."""
    active_dist, staged_dist, old_dist = (safe(root, x, exists=False) for x in (DEV_DIST, STAGE_DIST, PREVIOUS_DIST))
    active_exe, staged_exe, old_exe = (safe(root, x, exists=False) for x in (EXE, STAGE_EXE, PREVIOUS_EXE))
    require(not old_dist.exists() and not old_exe.exists(), "Previous developer recovery artifacts already exist")
    # Never delete or replace non-generated content under the developer names.
    if active_dist.exists():
        generated_resource_tree(root, DEV_DIST)
    if active_exe.exists():
        pe_identity(root, EXE)
    moved_dist = moved_exe = new_dist = new_exe = False
    try:
        if active_dist.exists():
            active_dist.rename(old_dist)
            moved_dist = True
        if active_exe.exists():
            active_exe.rename(old_exe)
            moved_exe = True
        staged_dist.rename(active_dist)
        new_dist = True
        staged_exe.rename(active_exe)
        new_exe = True
        require(record(root, meta["compiled"]["profile"] == "ci-fixture") == meta, "Activated developer resources changed")
        atomic_json(root, IDENTITY, meta)
    except BaseException:
        if new_exe:
            active_exe.rename(staged_exe)
        if new_dist:
            active_dist.rename(staged_dist)
        if moved_exe:
            old_exe.rename(active_exe)
        if moved_dist:
            old_dist.rename(active_dist)
        raise
    # Only after the new identity is installed; previous derived files can
    # be removed. An interrupted cleanup leaves recovery paths and fails safe.
    if moved_exe:
        old_exe.unlink()
    if moved_dist:
        shutil.rmtree(old_dist)


def build(root, *, offline, ci):
    marker = safe(root, MARKER, exists=False)
    created = not marker.exists()
    try:
        _build(root, offline=offline, ci=ci)
    except BaseException:
        # If this first explicit build could not complete, preserve the
        # previous opt-in state. Hard interruption leaves the lock so the
        # caller still cannot run an unverified build.
        if created and marker.exists() and marker_ok(root):
            marker.unlink()
        raise


def _build(root, *, offline, ci):
    print("Explicit source build; pinned dependencies " + ("offline cache only." if offline else "may be downloaded."))
    print("Back up this independent checkout's config/workflow_studio before use; no official EXE is changed.")
    ordinary = ordinary_proof(root)
    for p in (STAGE_DIST, STAGE_EXE, PREVIOUS_DIST, PREVIOUS_EXE):
        require(not safe(root, p, exists=False).exists(), "Previous developer staging/recovery exists: " + p)
    core = version(root)
    source = source_identity(root)
    kit = kit_identity(root)
    git, node, npm, cargo = (command(n) for n in ("git", "node", "npm.cmd", "cargo"))
    ensure_venv(root)
    ensure_marker(root)
    # The standard build prep itself is pinned; explicitly avoids normal
    # dist/snapshot writes. Offline mode only uses existing verified runtime.
    args = [sys.executable, "-B", str(root / "tools/build_web_studio.py"), "--kit-runtime", "release", "--prepare-only"]
    if offline:
        args.append("--offline")
    run_command(args, root=root)
    run_command([node, str(root / "desktop/web/tools/build-owner-dev.mjs"), "--staged"], root=root)
    resource_identity(root, STAGE_DIST, core, kit)
    env = dict(os.environ, CARGO_TARGET_DIR=str(root / TARGET), STUDIO_DEV_BUILD_SOURCE_SHA256=source,
               RUSTUP_AUTO_INSTALL="0")
    # Do not allow inherited Rust compiler flags/wrappers to silently alter the
    # intended source-built binary. Cargo project configuration is trusted.
    for name in ("RUSTFLAGS", "CARGO_ENCODED_RUSTFLAGS", "RUSTC_WRAPPER", "RUSTC_WORKSPACE_WRAPPER", "RUSTC"):
        env.pop(name, None)
    args = [cargo, "build", "--manifest-path", str(root / NATIVE / "Cargo.toml"), "--release", "--locked",
            "--target", "x86_64-pc-windows-msvc", "--example", "owner-window-dev",
            "--features", "custom-protocol,owner-window-dev-ci" if ci else "custom-protocol,owner-window-dev"]
    if offline:
        args.append("--offline")
    run_command(args, root=root, env=env)
    pe_identity(root, BUILD_EXE)
    identity = json_load(subprocess.check_output([str(safe(root, BUILD_EXE)), "--build-identity"],
                                                 cwd=str(root), timeout=15))
    require(identity == compiled_identity(core, source, ci), "Actually compiled developer binary identity differs")
    require(source_identity(root) == source and ordinary_proof(root) == ordinary,
            "Source or ordinary assets changed during build; no developer publication")
    with safe(root, STAGE_EXE, exists=False).open("xb") as f, safe(root, BUILD_EXE).open("rb") as src:
        shutil.copyfileobj(src, f)
    meta = record(root, ci, STAGE_DIST, STAGE_EXE)
    require(meta["compiled"] == identity and meta["sourceSha256"] == source, "Staged build identity changed")
    publish(root, meta)
    verify(root, ci)
    require(ordinary_proof(root) == ordinary, "Ordinary assets changed")
    print("Developer build verified: " + core + " (local unsigned identity). Run explicitly.")


def run(root, ci):
    info = verify(root, ci)
    check_python(root)
    p = safe(root, PROFILE, exists=False)
    if not p.exists():
        p.mkdir()
    safe(root, PROFILE, directory=True)
    print("Starting verified developer EXE " + info["core"] + "; official launcher unchanged.", flush=True)
    env = dict(os.environ, WEBVIEW2_USER_DATA_FOLDER=str(p),
               STUDIO_DEV_OWNER_RUN_SOURCE_SHA256=info["sourceSha256"])
    rc = subprocess.run([str(safe(root, EXE))], cwd=str(root), env=env).returncode
    require(rc == 0, "Developer window exited unsuccessfully (code %s); preserve local config and investigate" % rc)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("check", "build", "run"), nargs="?", default="check")
    parser.add_argument("--offline", action="store_true", help="Explicit build using existing pinned cache only")
    parser.add_argument("--ci-fixture", action="store_true", help=argparse.SUPPRESS)
    a = parser.parse_args(argv)
    try:
        require(tomllib is not None, "Developer launcher requires Python 3.11+ (no automatic installation)")
        require(os.name == "nt", "Windows x64 developer launcher requires Windows; use Python 3.11+ and WebView2")
        require(not a.offline or a.action == "build", "--offline is only for explicit build")
        if a.ci_fixture:
            require(os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("CI") == "true"
                    and bounded(ROOT, CI_MARKER, 64) == b"isolated-ci", "CI fixture requires explicit isolated test marker")
        else:
            require(not safe(ROOT, CI_MARKER, exists=False).exists(), "CI-only marker present; ordinary developer launch refused")
        if a.action == "check":
            # No downloads, no lock writes, no .venv creation, no artifact repair.
            core = version(ROOT)
            kit = kit_identity(ROOT)
            print("Source " + core + ", Kit " + kit["version"] + " (" + kit["commit"] + ")")
            print("Build tools: " + ", ".join(n + ("=available" if shutil.which(n) else "=missing")
                                             for n in ("git", "node", "npm.cmd", "cargo")))
            require(not safe(ROOT, LOCK, exists=False).exists(), "DevOwner build/run in progress or stale lock; not changed")
            info = verify(ROOT, a.ci_fixture)
            print("Developer build identity valid: " + info["compiled"]["profile"] + "; Python " + check_python(ROOT))
            print("Local source SHA256: " + info["sourceSha256"])
            print("Developer EXE SHA256: " + info["exe"]["sha256"] + "; resources: " + str(len(info["resources"])))
            print("Run explicitly; no network retrieval was attempted.")
        elif a.action == "build":
            with workspace_lock(ROOT, "build"):
                build(ROOT, offline=a.offline, ci=a.ci_fixture)
        else:
            with workspace_lock(ROOT, "run"):
                run(ROOT, a.ci_fixture)
        return 0
    except (LaunchError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print("DevOwner: " + str(exc), file=sys.stderr)
        print("Check dependencies/identity; do not overwrite the official EXE or remove config. "
              "See docs/NATIVE_CLOSE_CONTRACT.md for staged recovery.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
