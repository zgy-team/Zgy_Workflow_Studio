"""Saved Maya nested and Blender multi-origin fixture for actual browser QA."""
import copy
import json
from pathlib import Path
import runpy
import sys

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.graph import GraphWorkflow

# Reuse the actual .115 validated shared-binding/long formal source. It
# includes two different instance values and a nested local graph definition.
runpy.run_path(str(root/"tests/web_composite_definition_fixture.py"),run_name="__main__")

drafts=Path(sys.argv[1])
api=GraphAuthoring(drafts)
workspace="blender-fbx"
state=api.dispatch(dict(api=1,action="load",workspace=workspace))
state=api.dispatch(dict(api=1,action="edit",workspace=workspace,revision=state["revision"],
    operations=[dict(kind="params",id="output",values={"directory":"PRIVATE_BLENDER_DIRECTORY","name":"PRIVATE_BLENDER_BASENAME"})]))
state=api.dispatch(dict(api=1,action="compose",workspace=workspace,revision=state["revision"],ids=["output"],name="Blender reusable"))
manifest=state["graph"]["composites"][-1]
ref=manifest["module_id"]+"@"+manifest["version"]
owner=next(n for n in state["graph"]["nodes"] if n["ref"]==ref)
raw=copy.deepcopy(state["graph"])
raw["edges"]=[]
raw["nodes"]=[dict(copy.deepcopy(owner),id="bl_%02d"%i,x=320*(i%5),y=180*(i//5)) for i in range(23)]
graph=GraphWorkflow.parse(raw).document()
store=AuthoringStore(drafts/workspace)
doc=store.load()
updated=store.transition(doc,"blender",edited=graph)
store.save(updated)
state=api.dispatch(dict(api=1,action="load",workspace=workspace))
index="new"
# Actual private internal store operations seed 17 valid immutable entries,
# forcing a second UI list page. Six additional actual instance origins remain uncreated.
for i in range(17):
    value=api._create_template_draft(workspace,state["revision"],["bl_%02d"%i],ref,manifest["sha256"],index)
    index=value["revision"]
assert len(api._list_template_drafts()["entries"])==17
