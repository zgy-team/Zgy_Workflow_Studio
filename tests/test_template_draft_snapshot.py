"""Independent domain-level QA: real stored graphs and exact definition-only drafts.

This test never exposes a transport endpoint or installs, upgrades, or executes
a module. The source fixture itself is created through real authoring and
validated GraphWorkflow/Registry composition.
"""
import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.authoring import template_draft as domain
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.model import Registry, ValidationError


def identity(raw):
    return raw["module_id"] + "@" + raw["version"]


def rehash(raw):
    raw["sha256"] = digest({k: v for k, v in raw.items() if k != "sha256"})
    return raw


def recursive_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from recursive_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from recursive_keys(child)


class TemplateDraftSnapshotQA(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.drafts = self.root / "drafts"
        self.library = self.root / "project"
        self.library.mkdir()
        # A malformed, unrelated installed catalog must not be consulted,
        # replaced, installed from, or repaired by this pure domain operation.
        self.library_index = self.library / "module_library" / "index.json"
        self.library_index.parent.mkdir()
        self.library_index.write_bytes(b"not an installed catalog")
        self.service = GraphAuthoring(self.drafts, module_directory=self.library)
        self.workspace = "maya-fbx"
        self.file = self.drafts / self.workspace / "workspace.json"

    def call(self, action, state=None, **args):
        if state is not None:
            args["revision"] = state["revision"]
        return self.service.dispatch(dict(api=1, action=action, workspace=self.workspace, **args))

    def persist(self, graph, *, pending=None):
        store = AuthoringStore(self.file.parent)
        store.load()
        checked = GraphWorkflow.parse(graph).document()
        layout = dict(groups=[], notes=[dict(id="note_private", text="PRIVATE_LAYOUT", x=21, y=42)])
        historical = copy.deepcopy(checked)
        historical["name"] = "PRIVATE_HISTORY"
        document = dict(schema=3, graph=checked, executables={"maya": "PRIVATE_EXECUTABLE"},
                        pending=pending, generation="0" * 32,
                        undo=[dict(graph=historical, layout=layout)], redo=[], layout=layout)
        store.save(document)
        return self.call("load")

    def fixture(self, host="maya"):
        self.workspace = host + "-fbx"
        self.file = self.drafts / self.workspace / "workspace.json"
        initial = self.call("load")
        directory = "  PRIVATE_目录/does-not-exist  "
        state = self.call("edit", initial, operations=[
            dict(kind="rename", name="PRIVATE_WORKFLOW"),
            dict(kind="params", id="source", values={"source": "PRIVATE_SCENE.ma"}),
            dict(kind="params", id="output", values={"directory": directory, "name": "PRIVATE_SHOT_A"}),
            dict(kind="params", id="frames", values={"frames": [841, 963]}),
            dict(kind="add", id="second", ref="builtin.context.output@1.0.0",
                 params={"directory": directory, "name": "PRIVATE_SHOT_B"}, x=500, y=400),
            dict(kind="add", id="auxiliary", ref="builtin.context.output@1.0.0",
                 params={"directory": "PRIVATE_AUX", "name": "PRIVATE_AUX_NAME"}, x=550, y=700),
            dict(kind="connect", source="source", output="scene", target="second", input="scene", replace=False),
            dict(kind="connect", source="source", output="scene", target="auxiliary", input="scene", replace=False),
        ])
        inner, after = compose_graph(GraphWorkflow.parse(state["graph"]), {"frames", "output", "second"},
                                     "Inner reusable", module_id="local.graph.qa-inner")
        # Actual compose neutralizes instance data. Unify the two directory
        # bindings to create one formal with many targets, a legal graph manifest.
        raw = after.document()
        manifest = raw["composites"][-1]
        keys = [p["key"] for p in manifest["parameters"] if p["kind"] == "directory"]
        self.assertEqual(len(keys), 2)
        for row in manifest["bindings"]:
            if row["parameter"] == keys[1]:
                row["parameter"] = keys[0]
        manifest["parameters"] = [p for p in manifest["parameters"] if p["key"] != keys[1]]
        rehash(manifest)
        inner = copy.deepcopy(manifest)
        source_instance = next(n for n in raw["nodes"] if n["ref"] == identity(inner))
        self.assertEqual(source_instance["params"].pop(keys[1]), directory)
        self.assertEqual(source_instance["params"][keys[0]], directory)
        self.assertEqual(len([b for b in inner["bindings"] if b["parameter"] == keys[0]]), 2)
        self.assertGreaterEqual(max(len(p["targets"]) for p in inner["inputs"]), 3)
        aux, after_aux = compose_graph(GraphWorkflow.parse(raw), {"auxiliary"}, "Aux reusable", module_id="local.graph.qa-aux")
        aux_id = next(n.id for n in after_aux.nodes if n.instance.ref == identity(aux))
        outer, outer_graph = compose_graph(after_aux, {source_instance["id"], aux_id}, "Outer reusable", module_id="local.graph.qa-outer")
        unrelated, last = compose_graph(outer_graph, {"source"}, "Unrelated definition", module_id="local.graph.qa-unrelated")
        final = last.document()
        owner = next(n for n in final["nodes"] if n["ref"] == identity(outer))
        peer = copy.deepcopy(owner)
        peer.update(id="qa_other_instance", x=850, y=520)
        for p in outer["parameters"]:
            if p["kind"] == "directory":
                peer["params"][p["key"]] = "PRIVATE_OTHER"
        final["nodes"].append(peer)
        state = self.persist(final)
        outer_path = [owner["id"]]
        inspected = self.call("inspect", state, path=outer_path)
        nested_id = next(n["id"] for n in inspected["graph"]["nodes"] if n["ref"] == identity(inner))
        inner_path = outer_path + [nested_id]
        nested = self.call("inspect", state, path=inner_path)
        self.assertEqual(nested["sha256"], inner["sha256"])
        self.assertIn(directory, [v for n in nested["graph"]["nodes"] for v in n["params"].values()])
        return state, inner, aux, outer, unrelated, outer_path, inner_path

    def tree(self):
        # Every file, including the pre-existing library, is byte-exact.
        return {str(p.relative_to(self.root)): p.read_bytes() if p.is_file() else None for p in self.root.rglob("*")}

    def capture(self, state, manifest, path):
        return self.service._capture_template_draft(self.workspace, state["revision"], path,
                                                   identity(manifest), manifest["sha256"])

    def scope(self, state, manifest, path):
        host, store, doc, graph = self.service._load(self.workspace)
        self.assertEqual(state["revision"], "stored:" + store.signature.hex())
        self.assertEqual(state["revision"], "stored:" + hashlib.sha256(self.file.read_bytes()).hexdigest())
        return dict(workspace=self.workspace, host=host, stored_revision=state["revision"],
                    expected_revision=state["revision"], doc=doc, graph=graph, path=list(path),
                    ref=identity(manifest), sha256=manifest["sha256"])

    def test_exact_nested_capture_no_private_source_or_alias_no_io(self):
        for host in ("maya", "blender"):
            with self.subTest(host=host):
                state, inner, aux, outer, unrelated, path, nested_path = self.fixture(host)
                before = self.tree()
                for selected, expected_path, expected_deps in (
                        (outer, path, sorted([inner, aux], key=identity)),
                        (inner, nested_path, [])):
                    result = self.capture(state, selected, expected_path)
                    expected_origin = dict(workspace=self.workspace, host=host, revision=state["revision"],
                                           path=expected_path, ref=identity(selected), sha256=selected["sha256"])
                    expected = dict(schema=1, origin=expected_origin, definition=selected, dependencies=expected_deps)
                    self.assertEqual(result, expected)
                    guarded_origin = copy.deepcopy(result["origin"])
                    payload = domain.serialize_template_draft(result, guarded_origin)
                    self.assertEqual(domain.restore_template_draft(payload, guarded_origin), expected)
                    self.assertEqual(domain.validate_template_draft(result, guarded_origin), expected)
                    self.assertEqual(json.loads(payload), expected)
                    self.assertEqual(domain.serialize_template_draft(result, guarded_origin), payload)
                    self.assertNotIn("PRIVATE_", payload.decode())
                    self.assertFalse(set(recursive_keys(result)) & {"layout", "undo", "redo", "executables", "pending", "generation", "receipts"})
                    self.assertNotIn(identity(unrelated), [identity(v) for v in result["dependencies"]])
                    # Aliasing either origin or any raw manifest would silently
                    # mutate a trusted snapshot or source identity.
                    scope = self.scope(state, selected, expected_path)
                    original = copy.deepcopy(scope["doc"])
                    direct = domain.capture_template_draft(**scope)
                    direct["origin"]["path"].append("extra")
                    direct["definition"]["steps"][0]["params"]["qa_bad"] = True
                    if direct["dependencies"]:
                        direct["dependencies"][0]["parameters"][0]["label"] = "altered"
                    self.assertEqual(scope["doc"], original)
                    self.assertEqual(scope["path"], expected_path)
                    self.assertEqual(scope["graph"].document(), state["graph"])
                    self.assertEqual(self.capture(state, selected, expected_path), expected)
                    validated = domain.validate_template_draft(result, guarded_origin)
                    validated["definition"]["name"] = "changed after validation"
                    validated["origin"]["path"].append("other")
                    self.assertEqual(result, expected)
                    restored = domain.restore_template_draft(payload, guarded_origin)
                    restored["definition"]["name"] = "changed after restore"
                    self.assertEqual(domain.restore_template_draft(payload, guarded_origin), expected)
                self.assertEqual(self.tree(), before)
                self.assertFalse((self.root / "PRIVATE_目录").exists())
                self.assertEqual(self.call("load"), state)

    def test_capture_scope_rejects_stale_revision_pending_foreign_host_or_path(self):
        state, inner, aux, outer, unrelated, path, nested_path = self.fixture()
        before = self.tree()
        scope = self.scope(state, outer, path)
        different_graph = copy.deepcopy(state["graph"])
        different_graph["name"] = "changed graph"
        invalids = [
            dict(workspace="blender-fbx"), dict(workspace="../escape"), dict(host="blender"),
            dict(stored_revision="new:" + "0"*64), dict(expected_revision="stored:" + "0"*64),
            dict(ref=identity(inner)), dict(sha256="0"*64), dict(path=[]), dict(path=[None]),
            dict(path=[*path, "nope"]), dict(path=["missing"]), dict(path=["bad/path"]),
            dict(graph=GraphWorkflow.parse(different_graph)),
        ]
        for changes in invalids:
            with self.subTest(changes=tuple(changes)):
                with self.assertRaises((ValidationError, RevisionConflict)):
                    domain.capture_template_draft(**dict(scope, **changes))
        self.assertEqual(self.tree(), before)
        with self.assertRaises((ValidationError, RevisionConflict)):
            self.service._capture_template_draft(self.workspace, "stored:" + "0"*64, path, identity(outer), outer["sha256"])
        self.assertEqual(self.tree(), before)
        # Actual loaded revision changes between _load and final capture check.
        real_load = self.service._load
        rival = GraphAuthoring(self.drafts, module_directory=self.library)
        def race(workspace):
            pinned = real_load(workspace)
            rival.dispatch(dict(api=1, action="edit", workspace=workspace, revision=state["revision"],
                                operations=[dict(kind="rename", name="PRIVATE_RACE_WINNER")]))
            return pinned
        with patch.object(self.service, "_load", side_effect=race):
            with self.assertRaises((ValidationError, RevisionConflict)):
                self.capture(state, outer, path)
        fresh = self.call("load")
        self.assertEqual(fresh["graph"]["name"], "PRIVATE_RACE_WINNER")
        winner = self.tree()
        with self.assertRaises((ValidationError, RevisionConflict)):
            self.capture(state, outer, path)
        self.assertEqual(self.tree(), winner)
        # Real stored pending draft with a current revision is forbidden.
        pending = self.persist(fresh["graph"], pending={"id": path[0], "text": "PRIVATE_PENDING"})
        saved = self.tree()
        with self.assertRaises((ValidationError, RevisionConflict)):
            self.capture(pending, outer, path)
        self.assertEqual(self.tree(), saved)

    def test_restore_requires_independent_origin_exact_hash_and_closure(self):
        state, inner, aux, outer, unrelated, path, nested_path = self.fixture()
        captured = self.capture(state, outer, path)
        trusted = copy.deepcopy(captured["origin"])
        before = self.tree()
        cases = []
        def altered(label, mutate):
            value = copy.deepcopy(captured)
            mutate(value)
            cases.append((label, value))
        altered("extra envelope", lambda d: d.update(instanceParams={"directory": "PRIVATE_LEAK"}))
        altered("bool schema", lambda d: d.update(schema=True))
        for field, bad in (("workspace", "blender-fbx"), ("host", "blender"), ("revision", "stored:"+"0"*64),
                           ("path", ["qa_other_instance"]), ("ref", identity(inner)), ("sha256", "0"*64)):
            altered("origin " + field, lambda d, f=field, b=bad: d["origin"].update({f:b}))
        altered("missing dep", lambda d: d["dependencies"].pop())
        altered("duplicate dep", lambda d: d["dependencies"].append(copy.deepcopy(d["dependencies"][0])))
        altered("extra unrelated dep", lambda d: d["dependencies"].append(copy.deepcopy(unrelated)))
        altered("dependency order", lambda d: d["dependencies"].reverse())
        altered("dep hash", lambda d: d["dependencies"][0].update(sha256="0"*64))
        altered("root hash", lambda d: d["definition"].update(sha256="0"*64))
        altered("root content retaining hash", lambda d: d["definition"].update(name="forged"))
        altered("root content rehashed", lambda d: rehash(dict_in_place(d["definition"], name="forged")))
        altered("root dependency pin", lambda d: d["definition"]["dependencies"][0].update(sha256="0"*64))
        altered("root binding target", lambda d: d["definition"]["bindings"][0].update(field="bad"))
        altered("root binding coverage", lambda d: d["definition"]["bindings"].pop())
        altered("root input target", lambda d: d["definition"]["inputs"][0]["targets"].pop())
        for label, value in cases:
            with self.subTest(label=label):
                self.assertNotEqual(json.dumps(value), json.dumps(captured))
                with self.assertRaises(ValidationError):
                    domain.validate_template_draft(value, trusted)
                with self.assertRaises(ValidationError):
                    domain.serialize_template_draft(value, trusted)
                wire = json.dumps(value, ensure_ascii=False).encode()
                with self.assertRaises(ValidationError):
                    domain.restore_template_draft(wire, trusted)
        self.assertEqual(domain.restore_template_draft(domain.serialize_template_draft(captured, trusted), trusted), captured)
        self.assertEqual(self.tree(), before)

    def test_intrinsic_manifest_validation_even_with_matching_new_pin(self):
        state, inner, aux, outer, unrelated, path, nested_path = self.fixture()
        captured = self.capture(state, outer, path)
        before = self.tree()
        def wrong_type(d):
            # A legal field name, existing target, but incompatible frames/directory.
            frames = next(b for b in d["bindings"] if b["field"].endswith("_frames"))
            directory = next(b for b in d["bindings"] if b["field"].endswith("_directory"))
            frames["parameter"] = directory["parameter"]
        cases = [
            ("binding type", wrong_type),
            ("binding coverage", lambda d: d["bindings"].pop()),
            ("duplicate target", lambda d: d["bindings"].append(copy.deepcopy(d["bindings"][0]))),
            ("wrong child pin", lambda d: d["dependencies"][0].update(sha256="0"*64)),
            ("missing shared input", lambda d: d["inputs"][0]["targets"].pop()),
            ("wrong output artifact", lambda d: d["outputs"][0].update(artifact="Scene")),
            ("private default", lambda d: next(p for p in d["parameters"] if p["kind"] == "directory").update(default="PRIVATE_LEAK")),
        ]
        for label, mutate in cases:
            with self.subTest(label=label):
                value = copy.deepcopy(captured)
                mutate(value["definition"])
                rehash(value["definition"])
                value["origin"]["sha256"] = value["definition"]["sha256"]
                expected = copy.deepcopy(value["origin"])
                # This synthetic authority pin deliberately matches the invalid
                # manifest. Registry, not just the outer digest, must reject it.
                with self.assertRaises(ValidationError):
                    domain.restore_template_draft(json.dumps(value).encode(), expected)
        self.assertEqual(self.tree(), before)

    def test_bounded_wire_and_duplicate_json_fields(self):
        state, inner, aux, outer, unrelated, path, nested_path = self.fixture()
        captured = self.capture(state, outer, path)
        origin = copy.deepcopy(captured["origin"])
        before = self.tree()
        encoded = domain.serialize_template_draft(captured, origin)
        limit = domain.MAX_TEMPLATE_DRAFT_BYTES
        self.assertEqual(limit, 1024*1024)
        at_limit = encoded + b" " * (limit-len(encoded))
        self.assertEqual(domain.restore_template_draft(at_limit, origin), captured)
        for invalid in (at_limit+b" ", b"", "not bytes", bytearray(encoded), b"invalid json",
                        b'{"schema":1,'+encoded.lstrip()[1:]):
            with self.subTest(kind=type(invalid).__name__, size=len(invalid)):
                with self.assertRaises(ValidationError):
                    domain.restore_template_draft(invalid, origin)
        oversized = copy.deepcopy(captured)
        oversized["definition"]["description"] = "x" * limit
        with self.assertRaises(ValidationError):
            domain.serialize_template_draft(oversized, origin)
        self.assertEqual(self.tree(), before)

    def test_identity_and_manifest_policy_rejections_with_valid_source(self):
        state, inner, aux, outer, unrelated, path, nested_path = self.fixture()
        # Same definition ref but another real root instance is a distinct origin.
        genuine = self.capture(state, outer, path)
        peer_path = ["qa_other_instance"]
        peer = self.capture(state, outer, peer_path)
        self.assertEqual(peer["definition"], genuine["definition"])
        self.assertNotEqual(peer["origin"], genuine["origin"])
        with self.assertRaises(ValidationError):
            domain.validate_template_draft(peer, genuine["origin"])
        # Structurally valid public/unlisted/nonlocal manifest: rehash and
        # update all exact instance refs. Rejection is policy, not bad JSON.
        for visibility, module_id in (("public", "local.graph.qa-public"), ("unlisted", "local.graph.qa-link"),
                                      ("private", "third.party.module")):
            graph = copy.deepcopy(state["graph"])
            selected = next(m for m in graph["composites"] if identity(m) == identity(outer))
            selected.update(visibility=visibility, module_id=module_id, license="AGPL-3.0-only")
            rehash(selected)
            for node in graph["nodes"]:
                if node["ref"] == identity(outer):
                    node["ref"] = identity(selected)
            Registry(graph["composites"])
            current = self.persist(graph)
            snapshot = self.tree()
            with self.assertRaises((ValidationError, RevisionConflict)):
                self.capture(current, selected, path)
            self.assertEqual(self.tree(), snapshot)
        # Official sample is a real registered private schema-2, not local.graph.
        current = self.persist(state["graph"])
        current = self.call("edit", current, operations=[dict(kind="add", id="official", ref="zgy.sample.maya.animation-delivery@1.0.0", params={}, x=720, y=650)])
        sample = next(m for m in current["graph"]["composites"] if m["module_id"] == "zgy.sample.maya.animation-delivery")
        snapshot = self.tree()
        with self.assertRaises((ValidationError, RevisionConflict)):
            self.capture(current, sample, ["official"])
        self.assertEqual(self.tree(), snapshot)
        # A valid schema-1 linear module built from the actual leaf context
        # can be present in a saved graph, but is not a graph-definition draft.
        legacy = copy.deepcopy(aux)
        legacy["schema"] = 1
        legacy["module_id"] = "local.graph.qa-legacy"
        for key in ("license", "edges", "inputs", "outputs"):
            legacy.pop(key)
        rehash(legacy)
        graph = copy.deepcopy(state["graph"])
        graph["composites"].append(legacy)
        graph["nodes"].append(dict(id="legacy", ref=identity(legacy), params={}, x=801, y=810))
        Registry(graph["composites"])
        legacy_state = self.persist(graph)
        snapshot = self.tree()
        with self.assertRaises((ValidationError, RevisionConflict)):
            self.capture(legacy_state, legacy, ["legacy"])
        self.assertEqual(self.tree(), snapshot)

    def test_legitimate_official_dependency_is_preserved_not_a_draft_root(self):
        state, inner, aux, outer, unrelated, path, nested_path = self.fixture()
        state = self.call("edit", state, operations=[dict(kind="add", id="official_child",
            ref="zgy.sample.maya.animation-delivery@1.0.0", params={"directory":"PRIVATE_SAMPLE_OUTPUT"}, x=720, y=650)])
        sample = next(m for m in state["graph"]["composites"] if m["module_id"] == "zgy.sample.maya.animation-delivery")
        composed, graph = compose_graph(GraphWorkflow.parse(state["graph"]), {"official_child"}, "Local wrapper", module_id="local.graph.qa-with-sample")
        current = self.persist(graph.document())
        owner = next(n for n in current["graph"]["nodes"] if n["ref"]==identity(composed))
        before = self.tree()
        value = self.capture(current, composed, [owner["id"]])
        self.assertEqual(value["definition"], composed)
        self.assertEqual(value["dependencies"], [sample])
        self.assertNotIn("PRIVATE_SAMPLE_OUTPUT", domain.serialize_template_draft(value, value["origin"]).decode())
        leaf = self.call("inspect", current, path=[owner["id"]])["graph"]["nodes"][0]
        with self.assertRaises((ValidationError, RevisionConflict)):
            self.capture(current, sample, [owner["id"],leaf["id"]])
        self.assertEqual(self.tree(), before)

    def test_transport_not_added_and_no_source_if_never_saved(self):
        never = self.call("load")
        before = self.tree()
        with self.assertRaises((ValidationError, RevisionConflict)):
            self.service._capture_template_draft(self.workspace, never["revision"], ["source"], "builtin.maya.scene.source@1.0.0", "0"*64)
        for op in ("capture-template-draft", "template-draft", "restore-template-draft", "save-template-draft"):
            with self.assertRaises(ValidationError):
                self.call(op, never, path=["source"], ref="builtin.maya.scene.source@1.0.0", sha256="0"*64)
        self.assertEqual(self.tree(), before)


def dict_in_place(mapping, **changes):
    mapping.update(changes)
    return mapping
