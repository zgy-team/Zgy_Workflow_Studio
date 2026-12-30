"""Compatible installed modules are immutable candidates, not additions until committed."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest

from test_installed_authoring import install_fixture
from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.catalog import digest
from workflow_studio.model import ValidationError
from workflow_studio.storage import ModuleLibrary


MAYA = "zgy.test.maya.delivery"
SOURCE = "builtin.maya.scene.source@1.0.0"
OUTPUT = "builtin.context.output@1.0.0"


class InstalledChoiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.directory = self.root / "modules"
        self.library = ModuleLibrary(self.directory)
        rows = install_fixture(self.directory)
        original = next(row for row in rows if row["module_id"] == MAYA)
        newer = deepcopy(original)
        newer["version"] = "1.1.0"
        newer["sha256"] = digest({key: val for key, val in newer.items() if key != "sha256"})
        self.library.save(self.library.load() + [newer])
        self.pins = {row["module_id"] + "@" + row["version"]: row["sha256"] for row in (original, newer)}
        self.workspace = "maya-blank"
        self.api = GraphAuthoring(self.root / "drafts", module_directory=self.directory)
        self.file = self.root / "drafts" / self.workspace / "workspace.json"
        self.start = self.req("edit", self.req("load"), operations=[
            dict(kind="add", id="src", ref=SOURCE, params={}, x=12, y=30)])

    def req(self, action, state=None, **fields):
        if state is not None:
            fields["revision"] = state["revision"]
        return self.api.dispatch(dict(api=1, workspace=self.workspace, action=action, **fields))

    def choices(self, state):
        return self.req("choices", state, id="src", port="scene", output=True)["choices"]

    def add_and_link(self, state, row):
        return self.req("edit", state, operations=[
            dict(kind="add-installed", id="deliver", ref=row["ref"], sha256=row["sha256"],
                 params={}, x=90, y=120),
            dict(kind="connect", source="src", output="scene", target="deliver",
                 input=row["port"], replace=False)])

    def test_exact_versions_dcc_types_and_query_does_not_write(self):
        before = self.file.read_bytes()
        rows = self.choices(self.start)
        local = [r for r in rows if r.get("source") == "installed"]
        self.assertEqual({r["ref"]: r["sha256"] for r in local}, self.pins)
        self.assertTrue(all(r["artifact"] == "Scene" and r["output"] is False for r in rows))
        self.assertFalse(any(".blender." in r["ref"] for r in rows))
        self.assertEqual(len(local), 2)
        self.assertEqual(len(rows), len({(r["ref"], r["port"]) for r in rows}))
        self.assertEqual(before, self.file.read_bytes())

    def test_palette_shares_pins_but_not_port_restrictions(self):
        before = self.file.read_bytes()
        almost = self.req("palette", self.start)
        self.assertEqual(almost["revision"], self.start["revision"])
        rows = almost["choices"]
        self.assertEqual({r["ref"]:r["sha256"] for r in rows if r["source"] == "installed"}, self.pins)
        self.assertIn(SOURCE, {r["ref"] for r in rows})
        self.assertFalse(any(".blender." in r["ref"] for r in rows))
        self.assertEqual(len(rows), len({r["ref"] for r in rows}))
        self.assertEqual(self.file.read_bytes(), before)

    def test_atomic_insert_keeps_pin_deduplicates_and_roundtrips_history(self):
        wanted = MAYA + "@1.0.0"
        choice = next(r for r in self.choices(self.start) if r["ref"] == wanted)
        result = self.add_and_link(self.start, choice)
        g = result["graph"]
        self.assertEqual(g["edges"], [dict(source="src", output="scene", target="deliver", input="in_1")])
        self.assertEqual([n["ref"] for n in g["nodes"] if n["id"] == "deliver"], [wanted])
        self.assertIn(self.pins[wanted], {m["sha256"] for m in g["composites"]})
        self.assertNotIn(self.pins[MAYA+"@1.1.0"], {m["sha256"] for m in g["composites"]})
        self.assertEqual(len([r for r in self.choices(result) if r["ref"] == wanted]), 1)
        undone = self.req("undo", result)
        self.assertEqual(undone["graph"], self.start["graph"])
        self.assertEqual(self.req("redo", undone)["graph"], g)

    def test_missing_selected_version_rejects_gesture_without_fallback(self):
        row = next(r for r in self.choices(self.start) if r["ref"] == MAYA+"@1.1.0")
        before = self.file.read_bytes()
        self.directory.rename(self.root / "detached-library")
        install_fixture(self.directory)  # 再挂载只包含旧版的有效库。
        with self.assertRaises(ValidationError):
            self.add_and_link(self.start, row)
        self.assertEqual(self.file.read_bytes(), before)

    def test_corrupt_library_preserves_builtin_and_draft_candidates(self):
        pick = next(r for r in self.choices(self.start) if r["ref"] == MAYA+"@1.0.0")
        saved = self.add_and_link(self.start, pick)
        before = self.file.read_bytes()
        self.library.path.write_text("{}", encoding="utf8")
        refs = {row["ref"] for row in self.choices(saved)}
        self.assertTrue({OUTPUT, pick["ref"]} <= refs)
        self.assertNotIn(MAYA+"@1.1.0", refs)
        palette = self.req("palette", saved)
        self.assertTrue(palette["message"])
        sources = {r["ref"]: r["source"] for r in palette["choices"]}
        self.assertEqual(sources[pick["ref"]], "embedded")
        self.assertEqual(sources[OUTPUT], "builtin")
        self.assertNotIn(MAYA+"@1.1.0", sources)
        self.assertEqual(self.file.read_bytes(), before)

    def test_stale_choice_cannot_overwrite_concurrent_change(self):
        row = next(r for r in self.choices(self.start) if r["ref"] == MAYA+"@1.0.0")
        latest = self.req("edit", self.start, operations=[dict(kind="move", id="src", x=130, y=100)])
        before = self.file.read_bytes()
        with self.assertRaises(RevisionConflict):
            self.add_and_link(self.start, row)
        self.assertEqual(self.file.read_bytes(), before)
        self.assertEqual(self.req("load"), latest)
