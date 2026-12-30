"""Personal authoring preferences must never mutate a workflow or a damaged file."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from workflow_studio.authoring.service import GraphAuthoring
from workflow_studio.model import ValidationError


class NodeFavoritesTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "preferences" / "node-favorites.json"
        self.service = GraphAuthoring(self.root)
        self.pin = ["maya", "installed", "test.node@1.0.0", "a" * 64]

    def apply(self, pin, selected=True):
        return self.service.dispatch(dict(api=1, action="favorite-set", pin=pin, selected=selected))["pins"]

    def test_idempotent_pins_survive_restart_without_creating_a_workspace(self):
        self.apply(self.pin)
        original = self.path.read_bytes()
        self.apply(self.pin)
        self.assertEqual(original, self.path.read_bytes())
        variants = [list(self.pin) for _ in range(4)]
        for i, value in enumerate(("blender", "embedded", "test.node@1.1.0", "b"*64)):
            variants[i][i] = value
        for pin in variants:
            self.apply(pin)
        self.apply(self.pin, False)
        result = GraphAuthoring(self.root).dispatch(dict(api=1, action="favorites-list"))["pins"]
        self.assertEqual(set(result), {tuple(p) for p in variants})
        self.assertEqual([p.name for p in self.root.iterdir()], ["preferences"])

    def test_bad_input_and_bad_files_do_not_modify_bytes(self):
        self.apply(self.pin)
        original = self.path.read_bytes()
        for idx, bad in enumerate(("multi", "mystery", "bad@latest", "z"*64)):
            pin = list(self.pin)
            pin[idx] = bad
            with self.assertRaises(ValidationError):
                self.apply(pin)
        for selected in (None, "true", 1):
            with self.assertRaises(ValidationError):
                self.apply(self.pin, selected)
        for action, extra in (("favorites-list", {}), ("favorite-set", {"pin": self.pin, "selected": False})):
            for field in ("path", "workspace", "revision"):
                with self.assertRaises(ValidationError):
                    self.service.dispatch(dict(api=1, action=action, **extra, **{field: "unused"}))
        self.assertEqual(original, self.path.read_bytes())
        for data in (b"{", b'{"schema":true,"pins":[]}', b'{"schema":1,"pins":[4]}', b" "*(512*1024+1)):
            self.path.write_bytes(data)
            with self.assertRaises(ValidationError):
                self.apply(self.pin)
            self.assertEqual(self.path.read_bytes(), data)

    def test_independent_sets_are_merged_and_limit_allows_removal(self):
        pins = [[p[0], p[1], "test.node%d@1.0.0" % i, p[3]] for i, p in enumerate([self.pin]*24)]
        with ThreadPoolExecutor(6) as pool:
            list(pool.map(self.apply, pins))
        self.assertEqual(24, len(self.apply(pins[0])))
        with patch("workflow_studio.authoring.favorites._LIMIT", 24):
            with self.assertRaises(ValidationError):
                self.apply(self.pin)
            self.apply(pins[-1], False)
            self.assertEqual(24, len(self.apply(self.pin)))

    def test_failed_replace_preserves_previous_data(self):
        self.apply(self.pin)
        original = self.path.read_bytes()
        with patch("workflow_studio.authoring.favorites._replace", side_effect=OSError("I/O")):
            with self.assertRaises(ValidationError):
                self.apply(self.pin, False)
        self.assertEqual(original, self.path.read_bytes())
