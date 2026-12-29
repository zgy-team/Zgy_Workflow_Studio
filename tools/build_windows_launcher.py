"""Rebuild the tiny Windows launcher with the installed .NET Framework compiler."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "launchers" / "windows" / "launcher.cs"


def build(output, console=False):
    if os.name != "nt":
        raise RuntimeError("Windows is required")
    framework = Path(os.environ["WINDIR"]) / "Microsoft.NET"
    compiler = next((p for p in (
        framework / "Framework64" / "v4.0.30319" / "csc.exe",
        framework / "Framework" / "v4.0.30319" / "csc.exe",
    ) if p.is_file()), None)
    if compiler is None:
        raise RuntimeError(".NET Framework C# compiler not found")
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=str(output.parent)) as directory:
        built = Path(directory) / output.name
        subprocess.run([
            str(compiler), "/nologo", "/optimize+", "/platform:anycpu",
            "/target:" + ("exe" if console else "winexe"), "/out:" + str(built),
            "/reference:System.Windows.Forms.dll", "/reference:System.Web.Extensions.dll",
            "/reference:System.Drawing.dll", str(SOURCE)
        ], check=True)
        os.replace(str(built), str(output))
    print("{} ({} bytes)".format(output, output.stat().st_size))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=SOURCE.with_name("ZgyWorkflowStudio.exe"))
    parser.add_argument("--console", action="store_true")
    args = parser.parse_args()
    build(args.output, args.console)
