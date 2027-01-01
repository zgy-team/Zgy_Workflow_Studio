"""Validated synthetic composite fixture. No DCC, IO permission, or execution."""
import copy
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.authoring.store import AuthoringStore

root = Path(__file__).resolve().parents[1]
raw = json.loads((root / "workflow_studio/modules/maya/zgy.sample.maya.animation-delivery/1.0.0/manifest.json").read_text(encoding="utf8"))
raw["module_id"] = "local.graph.qa-definition"
raw["name"] = "QA definition fixture"
for i in range(17):
    ident = "extra_%02d" % i
    key = ident + "_name"
    # All output nodes use the SAME formal directory and SAME scene input.
    # Distinct basenames force >16 formal rows as well as >16 bindings.
    raw["steps"].append(dict(id=ident, ref="builtin.context.output@1.0.0", params={"directory": "", "name": ""}))
    raw["parameters"].append(dict(key=key, kind="string", label="独立基名 %02d" % i, default="", description="", parameterize=True))
    raw["bindings"].extend([
        dict(parameter="directory", step_id=ident, field="directory"),
        dict(parameter=key, step_id=ident, field="name"),
    ])
    raw["inputs"][0]["targets"].append([ident, "scene"])
    raw["outputs"].append(dict(name=ident, artifact="OutputLocation", required=True, source=[ident, "destination"]))
# Python's str.strip retains FEFF, whereas JavaScript trim strips it.
# This exact manifest and instance are legal in the actual backend.
selection = json.loads((root / "workflow_studio/modules/maya/builtin.maya.context.selection/1.0.0/manifest.json").read_text(encoding="utf8"))
raw["steps"].append(dict(id="selection", ref="builtin.maya.context.selection@1.0.0", params={"targets": []}))
raw["dependencies"].append(dict(ref="builtin.maya.context.selection@1.0.0", sha256=selection["sha256"]))
raw["capabilities"] = sorted(set(raw["capabilities"]) | set(selection["spec"]["capabilities"]))
raw["parameters"].append(dict(key="targets", kind="strings", label="对象名单", default=[], description="", parameterize=True))
raw["bindings"].append(dict(parameter="targets", step_id="selection", field="targets"))
raw["inputs"][0]["targets"].append(["selection", "scene"])
raw["outputs"].append(dict(name="selection", artifact="Selection", required=True, source=["selection", "selection"]))
assert "\ufeff".strip()
raw.pop("sha256")
raw["sha256"] = digest(raw)
ref = raw["module_id"] + "@" + raw["version"]
defaults = {p["key"]: copy.deepcopy(p["default"]) for p in raw["parameters"]}
a = {**defaults, "directory": "  /汇总/镜头甲  ", "basename": "甲空格  A", "frames": [12, 27], "zip": True,
     "fbx_options": {"standin": "持久值"}, "targets": ["\ufeff", "保持 \ufeff尾"], "extra_16_name": "前缀 " + "长文本甲乙" * 63 + " 尾空格  "}
b = {**defaults, "directory": "", "basename": "乙 B", "frames": None, "zip": False, "extra_16_name": "乙尾"}
c = {**defaults, "directory": "../上级投影 路径", "frames": [22, 48], "zip": True, "targets": ["\ufeff"], "extra_16_name": "嵌套值"}
def node(ident, ref, params, x, y):
    return dict(id=ident, ref=ref, params=copy.deepcopy(params), x=x, y=y)
# Build outer with the real compose routine: nested parameters go through formal bindings.
nested = GraphWorkflow.parse(dict(schema=2, name="nested", composites=[raw],
    nodes=[node("only_inner", ref, c, 680, 30)], edges=[]))
outer, composed = compose_graph(nested, {"only_inner"}, "QA nested outer", module_id="local.graph.qa-outer")
outer_node = composed.nodes[0].document()
outer_node["id"] = "outer"
outer_node["x"], outer_node["y"] = 680, 380
rootgraph = GraphWorkflow.parse(dict(schema=2, name="Definition scope QA", composites=[raw, outer],
    nodes=[node("instance_a", ref, a, 0, 0), node("instance_b", ref, b, 340, 0), outer_node],
    edges=[])).document()
layout = dict(groups=[], notes=[dict(id="note_qa", text="保持布局", x=2500, y=800)])
history = copy.deepcopy(rootgraph)
history["name"] = "Historical graph"
doc = dict(schema=3, graph=rootgraph, executables={}, pending=None, generation="0"*32,
           undo=[dict(graph=history, layout=layout)], redo=[], layout=layout)
AuthoringStore.validate(doc)
folder = Path(sys.argv[1]) / "maya-fbx"
folder.mkdir(parents=True)
(folder/"workspace.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf8")
