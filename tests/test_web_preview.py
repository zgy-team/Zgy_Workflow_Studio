"""Contract checks for the pure-core Web snapshot and static-only HTTP entry."""
import json
from pathlib import Path
import threading
import unittest
import urllib.request
import urllib.error

from launch_web_studio import server_for
from tools.export_web_snapshot import snapshot
from workflow_studio.graph import GraphWorkflow

ROOT = Path(__file__).resolve().parents[1]


class WebPreviewTests(unittest.TestCase):
    def test_catalog_matches_generated_snapshot(self):
        actual = snapshot()
        self.assertEqual(actual, json.loads((ROOT / "desktop/web/src/snapshot.json").read_text(encoding="utf8")))
        self.assertGreaterEqual(len(actual["modules"]), 50)
        for row in actual["templates"]:
            graph = GraphWorkflow.parse(row["graph"])
            self.assertEqual(graph.name, row["name"])

    def test_static_server_rejects_unmapped_paths_and_foreign_host(self):
        with server_for() as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            base = "http://127.0.0.1:" + str(server.server_port)
            try:
                with urllib.request.urlopen(base + "/") as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn("Content-Security-Policy", response.headers)
                for path in ("/config", "/../README.md", "/assets/", "/api/execute"):
                    with self.assertRaises(urllib.error.HTTPError) as error:
                        urllib.request.urlopen(base + path)
                    self.assertEqual(error.exception.code, 404)
                req = urllib.request.Request(base + "/", headers={"Host":"example.com"})
                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(req)
                self.assertEqual(error.exception.code, 403)
            finally:
                server.shutdown()
                thread.join(3)


if __name__ == "__main__":
    unittest.main()
