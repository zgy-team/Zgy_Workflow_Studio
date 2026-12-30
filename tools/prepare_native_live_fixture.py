"""Create an isolated test-only live resource manager fixture; never an issuer build."""
import argparse
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    target = args.root.resolve()
    if target.exists() or ROOT == target or ROOT in target.parents:
        raise ValueError("Choose a new disposable fixture directory outside the checkout")
    sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
    from test_native_live_resource_authoring import NativeLiveResourceTests, Ed25519PrivateKey
    fixture = NativeLiveResourceTests("test_runtime_rejection_then_valid_check_prepare_select")
    try:
        fixture.setUp()
        # Publicly known test-only seed used by the Rust ignored test. The key
        # is intentionally not secret and MUST NEVER be a production issuer.
        signature = Ed25519PrivateKey.from_private_bytes(bytes([7]) * 32).sign(fixture.manifest)
        (fixture.root / "manifest.sig").write_bytes(signature)
        shutil.copytree(fixture.root, target, ignore=shutil.ignore_patterns("__pycache__"))
    finally:
        fixture.doCleanups()


if __name__ == "__main__":
    main()
