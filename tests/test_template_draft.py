"""Internal template snapshot contract using the actual saved authoring graph."""
import copy
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workflow_studio.authoring.service import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.authoring.template_draft import (
    capture_template_draft, validate_template_draft, serialize_template_draft,
    restore_template_draft, MAX_TEMPLATE_DRAFT_BYTES,
)
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.model import Registry, ValidationError, compose, ModuleInstance
from workflow_studio.sample_composites import sample_manifests
from workflow_studio.runtime.task_profile import _bytes

OUT = "builtin.context.output@1.0.0"
SENTINEL = "PRIVATE_INSTANCE_ONLY_7c864"


def graph(nodes, manifests=(), edges=()):
    return GraphWorkflow.parse(dict(schema=2, name="Test graph", nodes=nodes,
                                    edges=list(edges), composites=list(manifests)))


def node(reg, ident, ref, params=None):
    values = reg.get(ref).defaults()
    values.update(params or {})
    return dict(id=ident, ref=ref, params=values, x=10, y=30)


def rehash(raw):
    raw["sha256"] = digest({k: v for k,v in raw.items() if k != "sha256"})
    return raw


def ref(raw):
    return raw["module_id"] + "@" + raw["version"]


def source_fixture(host):
    reg = Registry()
    source_ref = "builtin." + host + ".scene.source@1.0.0"
    selection_ref = "builtin." + host + ".context.selection@1.0.0"
    frame_ref = "builtin." + host + ".context.frames@1.0.0"
    nodes = [node(reg, "output_a", OUT), node(reg, "output_b", OUT),
             node(reg, "selection", selection_ref), node(reg, "frames", frame_ref),
             node(reg, "source", source_ref, {"source": SENTINEL})]
    edges = [dict(source="source", output="scene", target=n["id"], input="scene") for n in nodes[:-1]]
    raw, _ = compose_graph(graph(nodes, edges=edges), {n["id"] for n in nodes[:-1]},
                           "Shared inner", "local.graph.inner")
    shared = [b for b in raw["bindings"] if b["field"] == "directory"]
    assert len(shared) == 2 and len(raw["inputs"][0]["targets"]) == 4
    original = shared[1]["parameter"]
    shared[1]["parameter"] = shared[0]["parameter"]
    raw["parameters"] = [p for p in raw["parameters"] if p["key"] != original]
    rehash(raw)
    reg = Registry([raw])
    params = {p.key: SENTINEL for p in reg.get(ref(raw)).parameters if p.kind in ("directory", "string")}
    params.update({p.key:[SENTINEL] for p in reg.get(ref(raw)).parameters if p.kind == "strings"})
    params.update({p.key:[1,30] for p in reg.get(ref(raw)).parameters if p.kind == "frames"})
    inner = node(reg, "inner", ref(raw), params)
    outer, _ = compose_graph(graph([inner],[raw]), {"inner"}, "Outer", "local.graph.outer")
    other, _ = compose_graph(graph([node(Registry(),"unrelated", OUT)]), {"unrelated"},
                             "Unrelated", "local.graph.unrelated")
    reg = Registry([other, outer, raw])
    outer_params = {p.key:SENTINEL for p in reg.get(ref(outer)).parameters if p.kind in ("directory","string")}
    outer_params.update({p.key:[SENTINEL] for p in reg.get(ref(outer)).parameters if p.kind=="strings"})
    outer_params.update({p.key:[5,8] for p in reg.get(ref(outer)).parameters if p.kind=="frames"})
    root = graph([node(reg,"outer_a",ref(outer),outer_params), node(reg,"outer_b",ref(outer)),
                  inner, node(reg,"direct",source_ref,{"source":SENTINEL})], [other,outer,raw])
    return root, outer, raw, other


class TemplateDraftTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.case = 0

    def seed(self, host="maya", pending=False, graph_value=None):
        self.case += 1
        base = self.root / str(self.case)
        self.api = GraphAuthoring(base, module_directory=base/"library")
        self.workspace = host + "-blank"
        self.folder = base / self.workspace
        self.disk = self.folder / "workspace.json"
        self.graph, self.outer, self.inner, self.unrelated = source_fixture(host)
        if graph_value is not None:
            self.graph = graph_value
        self.folder.mkdir(parents=True)
        doc = dict(schema=3, graph=self.graph.document(), executables={host:SENTINEL},
                   pending={"id":self.graph.nodes[0].id,"text":SENTINEL} if pending else None,
                   generation="0"*32, undo=[], redo=[],
                   layout=dict(groups=[],notes=[dict(id="n",text=SENTINEL,x=0,y=0)]))
        # Seed exact real stored bytes without creating a .modules.lock.
        # Capture must not create it or any other path, even on success.
        self.disk.write_bytes(_bytes(doc))
        self.stored = self.disk.read_bytes()
        self.revision = "stored:"+hashlib.sha256(self.stored).hexdigest()
        self.files = sorted(str(p.relative_to(base)) for p in base.rglob("*"))
        self.base = base

    def capture(self,path,raw=None,revision=None):
        raw = raw or self.outer
        return self.api._capture_template_draft(self.workspace,revision or self.revision,path,ref(raw),raw["sha256"])

    def unchanged(self):
        self.assertEqual(self.disk.read_bytes(),self.stored)
        self.assertEqual(sorted(str(p.relative_to(self.base)) for p in self.base.rglob("*")),self.files)
        self.assertFalse((self.folder/".modules.lock").exists())

    def test_real_hosts_nested_shared_exact_no_runtime_values_or_alias(self):
        for host in ("maya","blender"):
            with self.subTest(host=host):
                self.seed(host)
                one=self.capture(["outer_a"])
                two=self.capture(["outer_b"])
                child=self.capture(["outer_a",self.outer["steps"][0]["id"]],self.inner)
                self.assertEqual(one["definition"],self.outer)
                self.assertEqual(one["dependencies"],[self.inner])
                self.assertEqual(child["definition"],self.inner)
                self.assertEqual(child["dependencies"],[])
                self.assertEqual(one["definition"],two["definition"])
                self.assertEqual(one["origin"]["path"],["outer_a"])
                self.assertNotEqual(one["origin"],two["origin"])
                self.assertNotIn(SENTINEL,str(one))
                self.assertNotIn(SENTINEL,str(child))
                self.assertNotIn(self.unrelated["sha256"],str(one))
                origin=copy.deepcopy(one["origin"])
                data=serialize_template_draft(one,origin)
                self.assertEqual(restore_template_draft(data,origin),one)
                checked=validate_template_draft(one,origin)
                checked["definition"]["name"]="changed"
                checked["dependencies"][0]["bindings"].clear()
                self.assertEqual(one["definition"],self.outer)
                self.assertEqual(one["dependencies"],[self.inner])
                one["definition"]["name"]="changed"
                self.assertEqual(self.capture(["outer_a"])["definition"],self.outer)
                self.unchanged()

    def test_actual_admission_rejects_missing_pending_stale_conflict_no_writes(self):
        blank=GraphAuthoring(self.root/"absent")
        with self.assertRaises(RevisionConflict):
            blank._capture_template_draft("maya-blank","new:"+"0"*64,["none"],"local.graph.a@1.0.0","0"*64)
        self.assertFalse((self.root/"absent").exists())
        self.seed(pending=True)
        with self.assertRaises(ValidationError):self.capture(["outer_a"])
        self.unchanged()
        self.seed()
        for revision in ("new:"+"0"*64,"stored:"+"0"*64):
            with self.assertRaises(RevisionConflict):self.capture(["outer_a"],revision=revision)
        original_load=AuthoringStore._raw
        reads=[]
        def raced(store):
            actual=original_load(store);reads.append(actual)
            return actual if len(reads)==1 else actual+b" "
        with patch.object(AuthoringStore,"_raw",raced):
            with self.assertRaises(RevisionConflict):self.capture(["outer_a"])
        self.assertEqual(len(reads),2)
        self.unchanged()
        for action in ("capture-template-draft","restore-template-draft","save-template-draft"):
            with self.assertRaises(ValidationError):self.api.dispatch(dict(api=1,action=action,workspace=self.workspace))
        self.unchanged()

    def test_scope_and_target_refusal(self):
        self.seed()
        for path, raw in [([],self.outer),(["outer_a"]*9,self.outer),(["outer_a","missing"],self.inner),
                          (["outer_a"],self.inner),(["direct"],self.inner),(["inner","extra"],self.inner)]:
            with self.subTest(path=path):
                with self.assertRaises(ValidationError):self.capture(path,raw)
        with self.assertRaises(ValidationError):
            self.api._capture_template_draft(self.workspace,self.revision,["outer_a"],ref(self.outer),"0"*64)
        self.unchanged()
        host,_,doc,loaded=self.api._load(self.workspace)
        args=dict(workspace=self.workspace,host=host,stored_revision=self.revision,expected_revision=self.revision,
                  doc=doc,graph=loaded,path=["outer_a"],ref=ref(self.outer),sha256=self.outer["sha256"])
        for update in [dict(expected_revision="stored:"+"4"*64),dict(host="blender"),dict(workspace="../x"),
                       dict(graph=graph([],[])),dict(doc=dict(doc,graph=dict(doc["graph"],name="else")))]:
            with self.assertRaises(ValidationError):capture_template_draft(**dict(args,**update))

    def test_untrusted_origin_shape_tamper_exact_dependency_and_size(self):
        self.seed()
        envelope=self.capture(["outer_a"])
        origin=copy.deepcopy(envelope["origin"])
        for field,value in [("workspace","maya-fbx"),("host","blender"),("revision","stored:"+"f"*64),
                            ("path",["outer_b"]),("ref",ref(self.inner)),("sha256","f"*64)]:
            bad=copy.deepcopy(envelope)
            bad["origin"][field]=value
            with self.assertRaises(ValidationError):validate_template_draft(bad,origin)
        for mutator in [lambda e:e.update(schema=True), lambda e:e.update(extra=True),
                        lambda e:e["definition"].update(name="tampered"),
                        lambda e:rehash(dict(e["definition"],name="new pin")),
                        lambda e:e["dependencies"].append(self.unrelated),
                        lambda e:e["dependencies"].append(self.inner),
                        lambda e:e["dependencies"].clear(),
                        lambda e:e["dependencies"][0].update(name="tampered")]:
            bad=copy.deepcopy(envelope)
            returned=mutator(bad)
            # The rehash case is deliberately a self-consistent but wrong pin.
            if isinstance(returned,dict):bad["definition"]=returned
            with self.assertRaises(ValidationError):validate_template_draft(bad,origin)
        big=copy.deepcopy(envelope);big["definition"]["name"]="x"*MAX_TEMPLATE_DRAFT_BYTES
        with self.assertRaises(ValidationError):serialize_template_draft(big,origin)
        for raw in [b"x"*(MAX_TEMPLATE_DRAFT_BYTES+1),b"",b'{"schema":1,"schema":1}',b'{"schema":NaN}']:
            with self.assertRaises(ValidationError):restore_template_draft(raw,origin)
        self.unchanged()

    def test_public_unlisted_sample_and_other_local_namespace_targets(self):
        self.seed()
        inner=copy.deepcopy(self.inner)
        for visibility,module_id in [("public","local.graph.inner"),("unlisted","local.graph.inner"),
                                     ("private","local.inner")]:
            raw=copy.deepcopy(inner);raw.update(visibility=visibility,module_id=module_id)
            if visibility=="public":raw["license"]="MIT"
            rehash(raw)
            reg=Registry([raw]);value=graph([node(reg,"target",ref(raw))],[raw])
            self.seed(graph_value=value)
            with self.assertRaises(ValidationError):self.capture(["target"],raw)
            self.unchanged()
        sample=next(m for m in sample_manifests() if m["module_id"].startswith("zgy.sample.maya."))
        reg=Registry([sample]);value=graph([node(reg,"target",ref(sample))],[sample])
        self.seed(graph_value=value)
        with self.assertRaises(ValidationError):self.capture(["target"],sample)
        self.unchanged()

    def test_depth_eight_sorted_transitive_closure_and_legacy_rejection(self):
        reg=Registry()
        value=graph([node(reg,"target",OUT)])
        definitions=[]
        # Edge order is deliberately different from lexicographic ref order.
        for i in range(8):
            raw,value=compose_graph(value,{value.nodes[0].id},"Layer %d"%i,"local.graph.layer%d"%(7-i))
            definitions.append(raw)
        self.seed(graph_value=value)
        top=definitions[-1]
        root_id=value.nodes[0].id
        snapshot=self.capture([root_id],top)
        self.assertEqual(snapshot["dependencies"],sorted(definitions[:-1],key=ref))
        path=[root_id]+[m["steps"][0]["id"] for m in reversed(definitions[1:])]
        self.assertEqual(len(path),8)
        deepest=self.capture(path,definitions[0])
        self.assertEqual(deepest["definition"],definitions[0])
        self.assertEqual(deepest["dependencies"],[])
        with self.assertRaises(ValidationError):self.capture(path+["extra"],definitions[0])
        bad=copy.deepcopy(snapshot);bad["dependencies"].reverse()
        with self.assertRaises(ValidationError):validate_template_draft(bad,snapshot["origin"])
        self.unchanged()
        old=compose([ModuleInstance("leaf",OUT,{})],Registry(),"Legacy")
        old["module_id"]="local.graph.legacy";rehash(old)
        value=graph([node(Registry([old]),"old",ref(old))],[old])
        self.seed(graph_value=value)
        with self.assertRaises(ValidationError):self.capture(["old"],old)
        self.unchanged()
