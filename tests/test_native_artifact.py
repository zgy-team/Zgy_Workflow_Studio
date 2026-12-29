"""The native shell and its offline fallback are independently versioned."""
import hashlib
import json
from pathlib import Path
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]


class NativeArtifactTests(unittest.TestCase):
    def test_verified_binary_provenance(self):
        folder = ROOT / "launchers/windows/native"
        info = json.loads((folder / "BUILD_INFO.json").read_text(encoding="utf8"))
        binary = (folder / "ZgyWorkflowStudio.exe").read_bytes()
        self.assertEqual(len(binary), info["size"])
        self.assertEqual(hashlib.sha256(binary).hexdigest(), info["sha256"])
        self.assertEqual((folder / "SHA256SUMS.txt").read_text().split()[0], info["sha256"])
        pe = struct.unpack_from("<I", binary, 0x3c)[0]
        self.assertEqual(binary[pe:pe+4], b"PE\0\0")
        self.assertEqual(struct.unpack_from("<H", binary, pe+24+68)[0], 2)
        conf = json.loads((ROOT / "desktop/native/tauri.conf.json").read_text(encoding="utf8"))
        self.assertEqual(conf["version"], info["shell_version"])
        self.assertEqual(conf["build"]["frontendDist"], "embedded")
        self.assertTrue((ROOT / "desktop/native/embedded/index.html").is_file())
        workflow = (ROOT / ".github/workflows/native-desktop.yml").read_text(encoding="utf8")
        self.assertNotIn("desktop/web/dist/**", workflow)
        self.assertIn("desktop/native/**", workflow)


if __name__ == "__main__":
    unittest.main()
