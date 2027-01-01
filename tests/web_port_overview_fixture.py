"""Real validated authoring fixture: custom same-name input/output and builtins.

The product catalog intentionally does not accept invented artifact types;
unknown metadata is exercised in the pure JS contract, not spoofed here.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.storage import ModuleLibrary

def seed(drafts, modules):
    ref = 'builtin.maya.scene.reference-swap@1.1.0'
    graph = GraphWorkflow.parse(dict(schema=2, name='端口信息',
        nodes=[dict(id='child', ref=ref, params={}, x=0, y=0)], edges=[], composites=[]))
    manifest, _ = compose_graph(graph, {'child'}, '自定义端口夹具', module_id='zgy.test.port-identity')
    assert len(manifest['inputs']) == len(manifest['outputs']) == 1
    for direction in ('inputs', 'outputs'):
        assert manifest[direction][0]['artifact'] == 'Scene'
        manifest[direction][0]['name'] = 'custom_lane_exact'
    manifest['sha256'] = digest({k:v for k,v in manifest.items() if k != 'sha256'})
    many_graph = GraphWorkflow.parse(dict(schema=2, name='分页端口',
        nodes=[dict(id='child_%d'%i,ref=ref,params={},x=i*300,y=0) for i in range(18)],edges=[],composites=[]))
    many, _ = compose_graph(many_graph, {n.instance.id for n in many_graph.nodes}, '多端口夹具', module_id='zgy.test.port-pagination')
    assert len(many['inputs']) == len(many['outputs']) == 18
    library = ModuleLibrary(modules)
    prior = library.load()
    library.save(prior + [manifest,many])
    api = GraphAuthoring(drafts, module_directory=modules)
    state = api.dispatch(dict(api=1, action='load', workspace='maya-blank'))
    def add(ident, ref, x, y):
        return dict(kind='add', id=ident, ref=ref, params={}, x=x, y=y)
    def connect(source, output, target, input):
        return dict(kind='connect', source=source, output=output, target=target, input=input, replace=False)
    ops = [
        add('src','builtin.maya.scene.source@1.0.0',-600,-160),
        dict(kind='add-installed',id='custom',ref=manifest['module_id']+'@'+manifest['version'],sha256=manifest['sha256'],params={},x=-130,y=-160),
        add('frames','builtin.maya.context.frames@1.0.0',420,-160),
        add('output','builtin.context.output@1.0.0',420,160),
        add('hair','builtin.maya.export.hair-fbx@1.0.0',970,160),
        add('unrelated','builtin.maya.scene.source@1.0.0',-600,260),
        dict(kind='add-installed',id='many',ref=many['module_id']+'@'+many['version'],sha256=many['sha256'],params={},x=1660,y=-220),
        connect('src','scene','custom','custom_lane_exact'),
        connect('custom','custom_lane_exact','frames','scene'),
        connect('custom','custom_lane_exact','output','scene'),
        connect('unrelated','scene','hair','scene'),
    ]
    state = api.dispatch(dict(api=1,action='edit',workspace='maya-blank',revision=state['revision'],operations=ops))
    doc = dict(schema=3,graph=state['graph'],executables={},pending=None,generation='0'*32,undo=[],redo=[],layout=state['layout'])
    store = AuthoringStore(drafts/'maya-blank'); store.load(); store.save(doc)

if __name__ == '__main__':
    seed(Path(sys.argv[1]), Path(sys.argv[2]))
