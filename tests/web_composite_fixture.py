"""Generate a temporary nested Web-authoring graph for the browser test."""
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph

directory = Path(sys.argv[1])
if len(sys.argv)>2:
    from test_installed_authoring import install_fixture
    install_fixture(Path(sys.argv[2]))
service = GraphAuthoring(directory)
workspace = "maya-abc"
initial = service.dispatch(dict(api=1, action="load", workspace=workspace))
# Start with an actual sample manifest from the validated authoring registry.
state = service.dispatch(dict(api=1,action="edit",workspace=workspace,revision=initial["revision"],
    operations=[dict(kind="add",id="nested_source",ref="zgy.sample.maya.animation-delivery@1.0.0",
                     params={"basename":"nested_delivery","frames":[12,27]},x=10,y=30)]))
graph = GraphWorkflow.parse(state["graph"])
_, nested = compose_graph(graph,{"nested_source"},"Nested delivery")
store = AuthoringStore(directory/workspace)
doc = store.load()
store.save(store.transition(doc,"maya",edited=nested.document()))
