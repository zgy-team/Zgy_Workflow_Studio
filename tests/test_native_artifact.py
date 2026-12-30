"""The native shell and its offline fallback are independently versioned."""
import hashlib
import json
from pathlib import Path
import re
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
        # BUILD_INFO identifies the binary already shipped, not an unbuilt shell.
        self.assertEqual((info["shell_version"], info["embedded_web_version"]),
                         ("0.1.51-dev", "0.1.28-dev"))
        self.assertEqual(info["sha256"], "dad430b74039ad30aa28cbfb76f601c3be931ba4e59a536f57709cfd0fe47366")
        cargo = (ROOT / "desktop/native/Cargo.toml").read_text(encoding="utf8").split("[build-dependencies]")[0]
        self.assertEqual(re.search(r'^version = "([^"]+)"$', cargo, re.M)[1], conf["version"])
        version_key = lambda value: tuple(map(int, re.fullmatch(r"(\d+)\.(\d+)\.(\d+)-dev", value).groups()))
        self.assertGreaterEqual(version_key(conf["version"]), version_key(info["shell_version"]))
        self.assertEqual(info["commit"], "138e3d71d8ac20d4476e5c8fb4528110f39b9e28")
        self.assertEqual((info["actions_run"], info["artifact_id"]), (52714585907, 18225677143))
        self.assertIn(info["shell_version"], (folder / "README.md").read_text(encoding="utf8"))
        self.assertEqual(conf["build"]["frontendDist"], "embedded")
        self.assertTrue((ROOT / "desktop/native/embedded/index.html").is_file())
        workflow = (ROOT / ".github/workflows/native-desktop.yml").read_text(encoding="utf8")
        self.assertNotIn("desktop/web/dist/**", workflow)
        self.assertIn("desktop/native/**", workflow)


if __name__ == "__main__":
    unittest.main()
