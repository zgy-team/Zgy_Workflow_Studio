"""Windows launcher checks against the currently running Python/Qt environment."""
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "launchers/windows/ZgyWorkflowStudio.exe"


def run(exe, *args, success=True):
    result = subprocess.run([str(exe), *args], cwd=str(exe.parent),
                            capture_output=True, timeout=95,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    assert (result.returncode == 0) == success, (result.returncode, result.stdout, result.stderr)
    if success:
        return json.loads(result.stdout.decode("utf-8-sig"))


def main():
    if os.name != "nt":
        return
    data = EXE.read_bytes()
    pe = struct.unpack_from("<I", data, 0x3c)[0]
    assert data[pe:pe + 4] == b"PE\0\0"
    assert struct.unpack_from("<H", data, pe + 24 + 68)[0] == 2  # GUI, no console
    assert len(data) < 64 * 1024
    with tempfile.TemporaryDirectory(prefix="Zgy Studio launcher ") as folder:
        root = Path(folder)
        for name in ("workflow_studio", "zgy_ui"):
            shutil.copytree(ROOT / name, root / name,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name in ("tools/probe_windows_runtime.py", "launch_workflow_studio.py", "launchers/windows/ZgyWorkflowStudio.exe"):
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target)
        exe = root / "launchers/windows/ZgyWorkflowStudio.exe"
        info = run(exe, "--check", "--python", sys.executable)
        assert Path(info["root"]).samefile(root), (info["root"], str(root))
        assert Path(info["python"]).samefile(sys.executable)
        assert json.loads(info["probe"])["qt"]
        assert run(exe, "--smoke-test", "--python", sys.executable)["smoke"]
        run(exe, "--check", "--python", str(root / "missing.exe"), success=False)
        assert not (root / "config").exists(), "checks must not persist config"
        # Rebuild from the checked-in source and check the same runtime.
        rebuilt = root / "launchers/windows/Rebuilt.exe"
        subprocess.run([sys.executable, str(ROOT / "tools/build_windows_launcher.py"),
                        "--output", str(rebuilt)], check=True, timeout=45)
        assert run(rebuilt, "--check", "--python", sys.executable)["python"]
    print("Windows EXE: PE/size, space path, check/smoke, invalid runtime, no persistence, source rebuild passed")


if __name__ == "__main__":
    main()
