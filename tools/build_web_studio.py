"""Build the Web preview from pinned upstream UI Kit source and locked JS deps."""
import os
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".ui-kit-web-cache"
KIT = json.loads((ROOT / "desktop/web/kit-lock.json").read_text(encoding="utf8"))
KIT_COMMIT = KIT["commit"]
KIT_URL = KIT["repository"]


def run(args, cwd=ROOT):
    subprocess.run(args, cwd=str(cwd), check=True)


def main():
    pnpm = shutil.which("pnpm.cmd" if os.name == "nt" else "pnpm")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not pnpm or not npm:
        raise RuntimeError("Build requires Node.js, npm and pnpm 11.7.0")
    if not CACHE.exists():
        run(["git", "clone", "--depth", "1", "--branch", "v" + KIT["version"], KIT_URL, str(CACHE)])
    actual = subprocess.check_output(["git", "-C", str(CACHE), "rev-parse", "HEAD"], text=True).strip()
    if actual != KIT_COMMIT:
        raise RuntimeError("UI Kit cache commit differs from the pinned release")
    status = subprocess.check_output(["git", "-C", str(CACHE), "status", "--porcelain", "--untracked-files=no"], text=True)
    if status.strip():
        raise RuntimeError("UI Kit source has local modifications")
    web = CACHE / "web"
    run([pnpm, "install", "--frozen-lockfile", "--ignore-scripts"], web)
    run([pnpm, "--filter", "@zgy-ui/tokens", "build"], web)
    run([pnpm, "--filter", "@zgy-ui/vue", "build"], web)
    app = ROOT / "desktop/web"
    run([sys.executable, str(ROOT / "tools/export_web_snapshot.py"), str(app / "src/snapshot.json")])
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
