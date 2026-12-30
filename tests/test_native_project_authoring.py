"""Exercise the fixed native child through its real stdin/stdout, never a user checkout."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
HELLO = {"kind": "native-hello", "protocol": 1, "nonce": "ab" * 16}


class NativeAuthoringTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "临时项目"
        for name in ("workflow_studio", "desktop/web/dist"):
            shutil.copytree(str(ROOT / name), str(self.root / name))
        (self.root / "tools").mkdir()
        self.entry = self.root / "tools/studio_native_authoring.py"
        shutil.copy2(str(ROOT / "tools" / self.entry.name), str(self.entry))
        shutil.copy2(str(ROOT / "launch_web_studio.py"), str(self.root))

    def invoke(self, raw, *args):
        return subprocess.run([sys.executable, "-I", "-S", "-B", str(self.entry), *args],
                              input=raw, capture_output=True, timeout=8, cwd=str(self.root.parent))

    def test_bad_hello_never_announces_port(self):
        cases = [b'', b'{', b'x' * 1025 + b'\n',
                 b'{"kind":"native-hello","protocol":1,"nonce":"bad","nonce":"' + b'ab'*16 + b'"}\n']
        for bad in (dict(HELLO, kind="hello"), dict(HELLO, protocol=True),
                    dict(HELLO, protocol=2), dict(HELLO, nonce="A"*32),
                    dict(HELLO, executable="ignored"), dict(HELLO, url="https://example.invalid"),
                    dict(HELLO, execution=True), dict(HELLO, version="0.1.28-dev")):
            cases.append(json.dumps(bad).encode() + b'\n')
        for raw in cases:
            with self.subTest(raw=raw[:120]):
                result = self.invoke(raw)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b'')

    def test_extra_arguments_are_not_a_launcher(self):
        for flag in ("--url", "--execution", "--draft-directory", "--executable"):
            with self.subTest(flag=flag):
                result = self.invoke(json.dumps(HELLO).encode() + b'\n', flag, "ignored")
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b'')

    def test_stale_or_missing_assets_never_announce_ready(self):
        index = self.root / "desktop/web/dist/index.html"
        original = index.read_text(encoding="utf8")
        for replace in ('name="irrelevant-version"', 'content="0.1.28-dev" name="studio-product-version" data-original'):
            with self.subTest(replace=replace):
                index.write_text(original.replace('name="studio-product-version"', replace), encoding="utf8")
                result = self.invoke(json.dumps(HELLO).encode() + b'\n')
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, b'')
