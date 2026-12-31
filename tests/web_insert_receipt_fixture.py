"""Isolated installed nested pass-through module and annotated fanout draft."""
import copy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_insert_authoring import SWAP, SOURCE, OUTPUT, EDGE, add
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.storage import ModuleLibrary


def compose(ref, manifests, module_id):
    graph = GraphWorkflow.parse(dict(schema=2, name='receipt fixture',
        nodes=[dict(id='child', ref=ref, params={}, x=0, y=0)], edges=[], composites=manifests))
    manifest, _ = compose_graph(graph, {'child'}, module_id, module_id=module_id)
    return manifest


def build(drafts, modules):
    child = compose(SWAP, [], 'zgy.test.receipt.scene-child')
    parent = compose(child['module_id'] + '@' + child['version'], [child], 'zgy.test.receipt.scene-parent')
    newer = copy.deepcopy(parent)
    newer['version'] = '1.1.0'
    newer['sha256'] = digest({k:v for k,v in newer.items() if k != 'sha256'})
    library = ModuleLibrary(modules)
    library.load()
    library.save([child,parent,newer])

    api = GraphAuthoring(drafts,module_directory=modules)
    state = api.dispatch(dict(api=1, action='load', workspace='maya-blank'))
    # Frames input supplies a genuine JSON field. Invalid draft text can be
    # entered on the already-selected destination without a node switch.
    state = api.dispatch(dict(api=1, action='edit', workspace='maya-blank', revision=state['revision'],
        operations=[add('src', SOURCE, 30, 20), add('dst', 'builtin.maya.context.frames@1.0.0', 620, 20),
                    add('sibling', OUTPUT, 620, 290), dict(EDGE, kind='connect', replace=False),
                    dict(EDGE, kind='connect', replace=False, target='sibling')]))
    for op in (dict(kind='add-group', id='keep_group', title='保留分组', nodeIds=['dst','sibling']),
               dict(kind='add-note', id='keep_note', text='保留注释', x=30, y=560)):
        state = api.dispatch(dict(api=1, action='layout', workspace='maya-blank',
            revision=state['revision'], operation=op))
    return api, state


if __name__ == '__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]))
