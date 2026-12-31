"""Isolated small annotated splice graph and 100-node/150-edge visual fixture."""
from pathlib import Path
import copy
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from web_insert_receipt_fixture import build
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.graph import GraphWorkflow
from workflow_studio.storage import ModuleLibrary


def seed(drafts, modules):
    api, state = build(drafts, modules)
    state = api.dispatch(dict(api=1, workspace='maya-blank', action='edit',
        revision=state['revision'], operations=[
            dict(kind='move', id='dst', x=1450, y=20),
            dict(kind='move', id='sibling', x=1450, y=660)]))
    # Existing nested pass-through pinned in a second workspace, using an
    # unrelated instance well away from the original edge/placement lane.
    manifest = next(x for x in ModuleLibrary(modules).load()
                    if x['module_id']=='zgy.test.receipt.scene-parent' and x['version']=='1.0.0')
    # Build a second synthetic workflow from the same normalized scene graph.
    embedded = copy.deepcopy(state['graph'])
    installed = api.dispatch(dict(api=1, workspace='maya-blank', action='edit',
        revision=state['revision'],operations=[dict(kind='add-installed',id='keep_embedded',
        ref=manifest['module_id']+'@'+manifest['version'],sha256=manifest['sha256'],
        params={},x=30,y=1080)]))
    # Add pin only to maya-abc, keep small graph's normal installed path distinct.
    doc = dict(schema=3, graph=installed['graph'], executables={}, pending=None,
               generation='0'*32, undo=[], redo=[], layout=installed['layout'])
    store=AuthoringStore(drafts/'maya-abc');store.load();store.save(doc)
    reverted = api.dispatch(dict(api=1,workspace='maya-blank',action='undo',revision=installed['revision']))
    assert reverted['graph']==embedded

    # Large real graph: uniquely hittable near first pair, plus two paths
    # with deliberately identical endpoint locations to exercise ambiguity.
    example=json.loads((Path(__file__).resolve().parents[1]/
        'workflow_studio/workflows/maya/maya-fbx/1.0.0/workflow.json').read_text(encoding='utf8'))
    graph=dict(schema=2,name='百节点拖线基准',nodes=[],edges=[],composites=[])
    counts=dict(source=11,output=29,frames=29,result=31)
    special={'source1':(0,0),'output1':(1450,0),'source2':(0,450),
             'output2':(1450,450),'output13':(1450,450)}
    for model in example['nodes']:
        for i in range(counts[model['id']]):
            ident=model['id']+str(i);idx=len(graph['nodes'])
            x,y=special.get(ident,(idx%10*370,1200+idx//10*260))
            graph['nodes'].append(dict(model,id=ident,x=x,y=y))
    def bind(source,output,target,input):
        graph['edges'].append(dict(source=source,output=output,target=target,input=input))
    for i in range(29):
        if i: bind('source'+str(i%11),'scene','output'+str(i),'scene')
        bind('source'+str(i%11),'scene','frames'+str(i),'scene')
    for i in range(31):
        bind('source'+str(i%11),'scene','result'+str(i),'scene')
        bind('output'+str(i%29),'destination','result'+str(i),'destination')
        bind('frames'+str(i%29),'timeline','result'+str(i),'timeline')
    assert len(graph['nodes'])==100 and len(graph['edges'])==150
    graph=GraphWorkflow.parse(graph).document()
    doc=dict(schema=3,graph=graph,executables={},pending=None,generation='0'*32,
             undo=[],redo=[],layout=dict(groups=[],notes=[]))
    store=AuthoringStore(drafts/'maya-fbx');store.load();store.save(doc)


if __name__=='__main__':
    seed(Path(sys.argv[1]), Path(sys.argv[2]))
