"""Build the Web preview from pinned upstream UI Kit source and locked JS deps."""
import argparse
import hashlib
import os
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from .kit_build_release import prepare as prepare_release
else:
    from kit_build_release import prepare as prepare_release

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ui-kit-web-cache"
KIT = json.loads((ROOT / "desktop/web/kit-lock.json").read_text(encoding="utf8"))
KIT_COMMIT = KIT["commit"]
KIT_URL = KIT["repository"]


def run(args, cwd=ROOT):
    subprocess.run(args, cwd=str(cwd), check=True)


def verify_source_bytes(cache):
    # Git status can report a CRLF checkout as clean even though Vue's content
    # based chunk hashes change. Never reset a user's existing cache.
    entries = subprocess.check_output(["git","-C",str(cache),"ls-tree","-r","-l","-z","HEAD","--","web","LICENSE","NOTICE"])
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        meta,name=entry.split(b"\t",1)
        mode,kind,blob,size=meta.decode("ascii").split()
        path=cache/name.decode("utf8")
        if path.suffix.lower() not in (".vue",".ts",".js",".mjs",".css",".json",".yaml",".yml") and path.name not in ("LICENSE","NOTICE"):
            continue
        if kind!="blob" or path.is_symlink() or not path.is_file():
            raise RuntimeError("Unexpected UI Kit source file: " + str(path))
        if path.stat().st_size!=int(size) or int(size)>8*1024*1024:
            raise RuntimeError("UI Kit source checkout size differs from Git objects; preserve the existing cache: " + str(path.relative_to(cache)))
        data=path.read_bytes()
        actual=hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
        if actual!=blob:
            raise RuntimeError("UI Kit source checkout bytes differ from Git objects; preserve the existing cache and use a clean LF checkout: " + str(path.relative_to(cache)))


def main():
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--kit-runtime", choices=("source","release"), default="source",
                        help="source build (default), or exact official build-time release inputs")
    parser.add_argument("--kit-release-dir", type=Path,
                        help="Optional offline folder of the exact three pinned release assets")
    parser.add_argument("--prepare-only", action="store_true", help="Prepare pinned build inputs; verify tracked snapshot without rewriting ordinary dist")
    parser.add_argument("--offline", action="store_true", help="Prepare only using existing pinned Kit runtime and npm cache (no downloads)")
    args=parser.parse_args()
    if args.offline and (not args.prepare_only or args.kit_runtime!="release" or args.kit_release_dir is not None):
        parser.error("--offline requires --prepare-only --kit-runtime release and an existing exact runtime")
    if args.kit_release_dir is not None and args.kit_runtime!="release":
        parser.error("--kit-release-dir requires --kit-runtime release")
    pnpm = shutil.which("pnpm.cmd" if os.name == "nt" else "pnpm")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm or (args.kit_runtime=="source" and not pnpm):
        raise RuntimeError("Build requires Node.js and npm; source mode also requires pnpm 11.7.0")
    if not CACHE.exists():
        if args.offline:
            raise RuntimeError("Offline build requires existing pinned UI Kit checkout and runtime; run explicit online build once")
        run(["git","clone","--config","core.autocrlf=false","--config","core.eol=lf",
             "--depth","1","--branch","v"+KIT["version"],KIT_URL,str(CACHE)])
    actual = subprocess.check_output(["git", "-C", str(CACHE), "rev-parse", "HEAD"], text=True).strip()
    tag=subprocess.check_output(["git","-C",str(CACHE),"rev-parse","refs/tags/v"+KIT["version"]+"^{commit}"],text=True).strip()
    if actual != KIT_COMMIT or tag != KIT_COMMIT:
        raise RuntimeError("UI Kit cache commit/tag differs from the pinned release")
    status = subprocess.check_output(["git", "-C", str(CACHE), "status", "--porcelain", "--untracked-files=no"], text=True)
    if status.strip():
        raise RuntimeError("UI Kit source has local modifications")
    verify_source_bytes(CACHE)
    if args.kit_runtime=="release":
        if not args.offline:
            prepare_release(CACHE,KIT,args.kit_release_dir)
    else:
        web = CACHE / "web"
        run([pnpm, "install", "--frozen-lockfile", "--ignore-scripts"], web)
        run([pnpm, "--filter", "@zgy-ui/tokens", "build"], web)
        run([pnpm, "--filter", "@zgy-ui/vue", "build"], web)
    app = ROOT / "desktop/web"
    snapshot = app / "src/snapshot.json"
    if args.prepare_only:
        # Never rewrite shared Web source or ordinary production dist when
        # preparing an explicitly separate developer bundle.
        with tempfile.TemporaryDirectory(prefix="studio-snapshot-check-") as scratch:
            expected = Path(scratch) / "snapshot.json"
            run([sys.executable, str(ROOT / "tools/export_web_snapshot.py"), str(expected)])
            if json.loads(expected.read_text(encoding="utf8")) != json.loads(snapshot.read_text(encoding="utf8")):
                raise RuntimeError("Tracked Web snapshot is stale; regenerate and review it before building developer resources")
        # Validate the same pinned runtime gate Vite uses before reporting
        # offline readiness (no fallback retrieval).
        run(["node", "--input-type=module", "-e",
             "import {verifyKitBuild} from './build/kit-identity.mjs'; import {readFileSync} from 'node:fs'; "
             "verifyKitBuild('../../.ui-kit-web-cache',JSON.parse(readFileSync('kit-lock.json','utf8')))"], app)
        run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund", *(["--offline"] if args.offline else [])], app)
        return
    run([sys.executable, str(ROOT / "tools/export_web_snapshot.py"), str(snapshot)])
    run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], app)
    run([npm, "run", "build"], app)
    # Keep third-party notices with the bundled static distribution.
    shutil.copy2(CACHE / "LICENSE", app / "dist/UI-KIT-LICENSE.txt")
    shutil.copy2(app / "node_modules/vue/LICENSE", app / "dist/VUE-LICENSE.txt")
    notice = CACHE / "NOTICE"
    if notice.is_file():
        shutil.copy2(notice, app / "dist/UI-KIT-NOTICE.txt")


if __name__ == "__main__":
    main()
