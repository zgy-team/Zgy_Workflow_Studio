"""Cross-workflow reuse through the real project library; no user files or DCC needed."""
import copy
import json
import re
import threading
import urllib.error
import urllib.request
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from launch_web_studio import server_for
from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.installed import embedded_closure
from workflow_studio.catalog import digest
from workflow_studio.model import ValidationError
from workflow_studio.storage import ModuleLibrary, _module_lock


def ref_of(manifest):
    return manifest["module_id"] + "@" + manifest["version"]


class SaveEmbeddedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.drafts = self.root / "drafts"
        self.config = self.root / "project"
        self.service = GraphAuthoring(self.drafts, module_directory=self.config)
        self.workspace = "maya-fbx"

    def call(self, action, state=None, **args):
        if state is not None:
            args["revision"] = state["revision"]
        return self.service.dispatch(dict(api=1, action=action, workspace=self.workspace, **args))

    def fixture(self):
        state = self.call("load")
        state = self.call("edit", state, operations=[
            dict(kind="params", id="output", values={"directory": str(self.root / "PRIVATE_out"),
                                                      "name": "PRIVATE_shot"}),
            dict(kind="params", id="frames", values={"frames": [817, 826]})])
        state = self.call("compose", state, ids=["frames", "output"], name="Timing")
        child = state["graph"]["composites"][-1]
        node = next(n for n in state["graph"]["nodes"] if n["ref"] == ref_of(child))
        state = self.call("compose", state, ids=[node["id"]], name="Delivery")
        target = state["graph"]["composites"][-1]
        state = self.call("compose", state, ids=["source"], name="Unrelated")
        return state, child, target

    def save(self, state, manifest):
        return self.call("save-embedded", state, ref=ref_of(manifest), sha256=manifest["sha256"])

    def test_save_exact_closure_then_reuse_after_reopen_and_other_workspace(self):
        state, child, target = self.fixture()
        path = self.drafts / self.workspace / "workspace.json"
        before = path.read_bytes()
        reply = self.save(state, target)
        self.assertEqual(reply["revision"], state["revision"])
        self.assertEqual((reply["ref"], reply["sha256"], reply["status"], reply["added"]),
                         (ref_of(target), target["sha256"], "saved", 2))
        self.assertEqual(path.read_bytes(), before, "saving a module must not alter draft or undo stack")
        library = ModuleLibrary(self.config)
        self.assertEqual({ref_of(m): m for m in library.load()},
                         {ref_of(m): m for m in (child, target)}, "never copy unrelated draft modules")
        for m in (child, target):
            version_path = library.root / "maya" / m["module_id"] / m["version"] / "manifest.json"
            self.assertEqual(json.loads(version_path.read_text(encoding="utf8")), m)
            self.assertNotIn("PRIVATE_", version_path.read_text(encoding="utf8"))
        index_before = library.path.read_bytes()
        with patch("workflow_studio.storage._replace", side_effect=AssertionError("duplicate index write")):
            again = self.save(state, target)
        self.assertEqual((again["status"], again["added"]), ("already-saved", 0))
        self.assertEqual(library.path.read_bytes(), index_before)
        self.call("undo", state)
        self.assertEqual(library.path.read_bytes(), index_before)
        self.service = GraphAuthoring(self.drafts, module_directory=self.config)
        self.workspace = "maya-blank"
        blank = self.call("load")
        catalog = self.call("catalog", blank)["modules"]
        entry = next(m for m in catalog if m["ref"] == ref_of(target))
        self.assertEqual(entry["sha256"], target["sha256"])
        op = dict(kind="add-installed", id="copy", ref=entry["ref"], sha256=entry["sha256"], params={}, x=10, y=20)
        made = self.call("edit", blank, operations=[op])
        inner = self.call("inspect", made, path=["copy"])
        leaf = self.call("inspect", made, path=["copy", inner["graph"]["nodes"][0]["id"]])
        self.assertNotIn("PRIVATE_", str(leaf["graph"]))
        self.assertNotIn([817, 826], [v for n in leaf["graph"]["nodes"] for v in n["params"].values()])
        self.assertEqual({ref_of(m) for m in made["graph"]["composites"]}, {ref_of(child), ref_of(target)})
        self.assertEqual(self.call("undo", made)["graph"], blank["graph"])
        self.assertEqual(library.path.read_bytes(), index_before)
        self.workspace = "blender-blank"
        blender = self.call("load")
        self.assertNotIn(ref_of(target), {m["ref"] for m in self.call("catalog", blender)["modules"]})
        with self.assertRaises(ValidationError):
            self.call("edit", blender, operations=[op])

    def test_no_write_on_rejected_request_before_first_install(self):
        state, _, target = self.fixture()
        path = self.drafts / self.workspace / "workspace.json"
        draft = path.read_bytes()
        valid = dict(ref=ref_of(target), sha256=target["sha256"])
        for override in (dict(ref="unknown@1.0.0"), dict(sha256="0"*64), dict(ref=None),
                         dict(ref="builtin.context.output@1.0.0"), dict(manifest=target)):
            with self.subTest(fields=tuple(override)):
                with self.assertRaises(ValidationError):
                    self.call("save-embedded", state, **dict(valid, **override))
        with self.assertRaises(RevisionConflict):
            self.call("save-embedded", {"revision":"outdated"}, **valid)
        self.service = GraphAuthoring(self.drafts)
        with self.assertRaises(ValidationError):
            self.save(state, target)
        self.assertFalse(self.config.exists())
        self.assertEqual(path.read_bytes(), draft)

    def test_same_ref_different_hash_preserves_existing_library_and_draft(self):
        state, child, target = self.fixture()
        other = copy.deepcopy(target)
        other["name"] = "Already used immutable version"
        other["sha256"] = digest({k:v for k,v in other.items() if k != "sha256"})
        lib = ModuleLibrary(self.config)
        lib.load()
        lib.save([child, other])
        draft_path = self.drafts / self.workspace / "workspace.json"
        # Establish a successful control before checking the immutable-version rejection.
        self.assertEqual(self.save(state, child)["status"], "already-saved")
        before = (draft_path.read_bytes(), lib.path.read_bytes())
        with self.assertRaises(ValidationError):
            self.save(state, target)
        self.assertEqual((draft_path.read_bytes(),lib.path.read_bytes()), before)
        self.assertEqual({ref_of(m):m for m in lib.load()}, {ref_of(m):m for m in [child, other]})

    def test_failed_atomic_index_commit_can_be_retried(self):
        state, child, target = self.fixture()
        draft_path = self.drafts / self.workspace / "workspace.json"
        before = draft_path.read_bytes()
        lib = ModuleLibrary(self.config)
        with patch("workflow_studio.storage._replace", side_effect=OSError("simulated write failure")):
            with self.assertRaises((OSError, ValidationError, RuntimeError)):
                self.save(state, target)
        self.assertFalse(lib.path.exists())
        self.assertEqual(lib.load(), [])
        self.assertEqual(draft_path.read_bytes(), before)
        self.assertEqual(self.save(state, target)["status"], "saved")
        self.assertEqual({ref_of(m) for m in lib.load()}, {ref_of(child), ref_of(target)})

    def test_edit_after_revision_lookup_invalidates_save_before_library_write(self):
        state, _, target = self.fixture()
        validated, release = threading.Event(), threading.Event()
        def pause_after_validation(*args):
            closure = embedded_closure(*args)
            validated.set()
            self.assertTrue(release.wait(8), "editor failed to unblock module save")
            return closure
        results = []
        def run_save():
            try:
                results.append(self.save(state, target))
            except Exception as exc:
                results.append(exc)
        with patch("workflow_studio.authoring.service.embedded_closure", pause_after_validation):
            writer = threading.Thread(target=run_save, daemon=True)
            writer.start()
            try:
                self.assertTrue(validated.wait(8))
                other = self.call("undo", state)
            finally:
                release.set()
                writer.join(8)
        self.assertFalse(writer.is_alive())
        self.assertEqual(len(results), 1)
        self.assertIsInstance(results[0], RevisionConflict)
        self.assertFalse((self.config / "module_library" / "index.json").exists())
        self.assertEqual(self.call("load")["revision"], other["revision"])

    def test_edit_cannot_change_source_during_module_commit(self):
        state, _, target = self.fixture()
        writing, release = threading.Event(), threading.Event()
        real_save = ModuleLibrary.save
        def pause_before_commit(library, manifests):
            writing.set()
            self.assertTrue(release.wait(8), "second window did not finish edit")
            return real_save(library, manifests)
        results = []
        def run_save():
            try:
                results.append(self.save(state, target))
            except Exception as exc:
                results.append(exc)
        with patch.object(ModuleLibrary, "save", pause_before_commit):
            writer = threading.Thread(target=run_save, daemon=True)
            writer.start()
            try:
                self.assertTrue(writing.wait(8))
                with self.assertRaises(RevisionConflict):
                    self.call("undo", state)
            finally:
                release.set()
                writer.join(8)
        self.assertFalse(writer.is_alive())
        self.assertEqual(len(results), 1)
        self.assertIsInstance(results[0], dict, str(results))
        self.assertEqual(results[0]["status"], "saved")
        self.assertEqual(self.call("load")["revision"], state["revision"])
        self.assertNotEqual(self.call("undo", state)["revision"], state["revision"])
        self.assertEqual(len(ModuleLibrary(self.config).load()), 2)

    def test_busy_project_writer_rejects_save_without_partially_committing(self):
        state, child, target = self.fixture()
        lib = ModuleLibrary(self.config)
        # Seed with a known-good version, then emulate the module center updating the same project.
        self.assertEqual(self.save(state, child)["status"], "saved")
        before = lib.path.read_bytes()
        with _module_lock(self.config):
            with self.assertRaises(RuntimeError):
                self.save(state, target)
        self.assertEqual(lib.path.read_bytes(), before)
        self.assertEqual(lib.load(), [child])
        self.assertEqual(self.save(state, target)["added"], 1)

    def test_save_retains_unrelated_existing_versions(self):
        state, child, target = self.fixture()
        previous = copy.deepcopy(child)
        previous["version"] = "0.9.0"
        previous["sha256"] = digest({k:v for k,v in previous.items() if k != "sha256"})
        lib = ModuleLibrary(self.config)
        lib.load()
        lib.save([previous, child])
        previous_path = lib.root / "maya" / previous["module_id"] / previous["version"] / "manifest.json"
        previous_bytes = previous_path.read_bytes()
        reply = self.save(state, target)
        self.assertEqual(reply["added"], 1)
        self.assertEqual(previous_path.read_bytes(), previous_bytes)
        self.assertEqual({ref_of(m): m for m in lib.load()}, {ref_of(m): m for m in (previous, child, target)})


class PortableAuthoringHttpTests(unittest.TestCase):
    def test_blender_module_reopens_across_server_restart_and_skips_maya(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            drafts, project = root / "drafts", root / "config"
            def run(callback):
                with server_for(authoring_directory=drafts, module_directory=project) as server:
                    worker = threading.Thread(target=server.serve_forever, daemon=True)
                    worker.start()
                    try:
                        base = "http://127.0.0.1:" + str(server.server_port)
                        with urllib.request.urlopen(base + "/", timeout=5) as response:
                            token = re.search(rb'name="studio-session" content="([0-9a-f]{64})"',
                                              response.read()).group(1).decode()
                        def call(action, workspace, state=None, **args):
                            if state:
                                args["revision"] = state["revision"]
                            payload = dict(api=1, action=action, workspace=workspace, **args)
                            request = urllib.request.Request(base + "/api/authoring",
                                data=json.dumps(payload).encode(), headers={
                                    "Origin": base, "X-Studio-Session": token,
                                    "Content-Type": "application/json"})
                            with urllib.request.urlopen(request, timeout=5) as response:
                                return json.loads(response.read())
                        return callback(call)
                    finally:
                        server.shutdown()
                        worker.join(5)

            def save(call):
                space = "blender-fbx"
                state = call("load", space)
                # Use an actual Blender template, not a Maya graph just renamed as Blender.
                graph_ids = [n["id"] for n in state["graph"]["nodes"]]
                state = call("compose", space, state, ids=graph_ids[:1], name="Blender review")
                target = state["graph"]["composites"][-1]
                args = dict(ref=ref_of(target), sha256=target["sha256"])
                with self.assertRaises(urllib.error.HTTPError) as error:
                    call("save-embedded", space, {"revision":"old"}, **args)
                self.assertEqual(error.exception.code, 409)
                self.assertFalse((project / "module_library" / "index.json").exists())
                self.assertEqual(call("save-embedded", space, state, **args)["status"], "saved")
                return args

            args = run(save)
            def reuse(call):
                for dcc, visible in (("maya", False), ("blender", True)):
                    space = dcc + "-blank"
                    state = call("load", space)
                    modules = call("catalog", space, state)["modules"]
                    self.assertEqual(any(m["ref"] == args["ref"] for m in modules), visible)
                    if visible:
                        operations = [dict(kind="add-installed", id="restored", params={}, x=0, y=0, **args)]
                        written = call("edit", space, state, operations=operations)
                        self.assertEqual(written["graph"]["nodes"][0]["ref"], args["ref"])
                        internal = call("inspect", space, written, path=["restored"])
                        self.assertEqual(len(internal["graph"]["nodes"]), 1)
            run(reuse)


if __name__ == "__main__":
    unittest.main()
