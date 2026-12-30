"""Insert onto a real wire: typed discovery, pins and one atomic draft revision."""
import copy
from pathlib import Path
import tempfile
import unittest

from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.model import ValidationError
from workflow_studio.storage import ModuleLibrary


SOURCE = 'builtin.maya.scene.source@1.0.0'
OUTPUT = 'builtin.context.output@1.0.0'
SWAP = 'builtin.maya.scene.reference-swap@1.1.0'
LOCAL = 'zgy.test.maya.scene-pass'
EDGE = dict(source='src', output='scene', target='dst', input='scene')


def add(ident, ref, x=0, y=0):
    return dict(kind='add', id=ident, ref=ref, params={}, x=x, y=y)


def seed_graph(api, workspace='maya-blank'):
    def call(action, **fields):
        return api.dispatch(dict(api=1, workspace=workspace, action=action, **fields))
    ops = [add('src', SOURCE, 30, 20), add('dst', OUTPUT, 620, 20),
           add('sibling', OUTPUT, 620, 290), dict(EDGE, kind='connect', replace=False),
           dict(EDGE, kind='connect', replace=False, target='sibling')]
    return call('edit', revision=call('load')['revision'], operations=ops)


class WireInsertTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.directory = root/'modules'
        self.file = root/'drafts'/'maya-blank'/'workspace.json'
        self.api = GraphAuthoring(root/'drafts', module_directory=self.directory)
        self.start = seed_graph(self.api)
        self.library = ModuleLibrary(self.directory)
        child = dict(id='a', ref=SWAP, params={}, x=0, y=0)
        g = GraphWorkflow.parse(dict(schema=2, name='scene', nodes=[child], edges=[], composites=[]))
        old, _ = compose_graph(g, {'a'}, '场景处理', module_id=LOCAL)
        new = copy.deepcopy(old)
        new['version'] = '1.1.0'
        new['sha256'] = digest({k:v for k,v in new.items() if k != 'sha256'})
        self.old, self.new = old, new
        self.library.load()
        self.library.save([old, new])

    def call(self, action, state, **fields):
        return self.api.dispatch(dict(api=1, action=action, workspace='maya-blank',
                                      revision=state['revision'], **fields))

    def choices(self, state, edge=EDGE):
        return self.call('insert-choices', state, edge=edge)['choices']

    def transaction(self, row):
        op = add('middle', row['ref'], 310, 20)
        if row['source'] == 'installed':
            op.update(kind='add-installed', sha256=row['sha256'])
        return [dict(EDGE, kind='disconnect'), op,
                dict(EDGE, kind='connect', replace=False, target='middle', input=row['input']),
                dict(EDGE, kind='connect', replace=False, source='middle', output=row['output'])]

    def test_dual_port_host_pin_and_read_only_discovery(self):
        before = self.file.read_bytes()
        choices = self.choices(self.start)
        keys = [(r['ref'], r['input'], r['output']) for r in choices]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn((SWAP, 'scene', 'scene'), keys)
        self.assertFalse(any('.blender.' in r['ref'] or r['ref'] in (SOURCE, OUTPUT) for r in choices))
        pins = {(r['ref'], r['input'], r['output'], r['sha256'])
                for r in choices if r['source'] == 'installed'}
        self.assertEqual(pins, {(LOCAL+'@'+m['version'], 'in_1','out_1', m['sha256'])
                                for m in (self.old,self.new)})
        self.assertEqual(self.file.read_bytes(), before)

    def test_valid_wire_with_no_pass_through_gives_empty_candidates_without_writing(self):
        location_edge = dict(source='dst', output='destination', target='deliver', input='destination')
        state = self.call('edit', self.start, operations=[
            add('deliver','builtin.maya.export.fbx@1.0.0',850,20),
            dict(location_edge,kind='connect',replace=False)])
        before = self.file.read_bytes()
        self.assertEqual(self.choices(state, location_edge), [])
        self.assertEqual(self.file.read_bytes(),before)

    def test_exact_wire_required_not_just_two_matching_ports(self):
        before = self.file.read_bytes()
        for edge in (dict(EDGE, target='missing'), dict(EDGE, output='other'),
                     dict(EDGE, source='sibling')):
            with self.subTest(edge=edge), self.assertRaises(ValidationError):
                self.choices(self.start, edge)
        self.assertEqual(self.file.read_bytes(), before)

    def test_one_revision_fanout_pin_and_undo_redo(self):
        row = next(r for r in self.choices(self.start) if r['ref']==LOCAL+'@1.0.0')
        saved = self.call('edit', self.start, operations=self.transaction(row))
        graph = saved['graph']
        GraphWorkflow.parse(graph)
        self.assertCountEqual(graph['edges'], [dict(EDGE,target='sibling'),
            dict(EDGE,target='middle',input=row['input']),dict(EDGE,source='middle',output=row['output'])])
        self.assertEqual(next(n['ref'] for n in graph['nodes'] if n['id']=='middle'), row['ref'])
        self.assertEqual({m['sha256'] for m in graph['composites']}, {self.old['sha256']})
        undone = self.call('undo', saved)
        self.assertEqual(undone['graph'], self.start['graph'])
        self.assertEqual(self.call('redo', undone)['graph'], graph)

    def test_second_client_wins_and_stale_chooser_cannot_change_either_edge(self):
        ops = self.transaction(next(r for r in self.choices(self.start) if r['ref']==SWAP))
        self.call('edit',self.start,operations=[dict(kind='move',id='src',x=11,y=22)])
        before = self.file.read_bytes()
        for action,fields in [('edit',dict(operations=ops)),('insert-choices',dict(edge=EDGE))]:
            with self.subTest(action=action), self.assertRaises(RevisionConflict):
                self.call(action,self.start,**fields)
        self.assertEqual(self.file.read_bytes(),before)

    def test_late_port_error_does_not_remove_wire_or_append_node(self):
        ops = self.transaction(next(r for r in self.choices(self.start) if r['ref']==SWAP))
        # Valid disconnect + add + first connect; only the last operation is invalid.
        ops[-1]['output'] = 'timeline'
        before = self.file.read_bytes()
        with self.assertRaises(ValidationError):
            self.call('edit',self.start,operations=ops)
        self.assertEqual(self.file.read_bytes(),before)

    def test_unavailable_pinned_version_has_no_fallback(self):
        row = next(r for r in self.choices(self.start) if r['ref']==LOCAL+'@1.1.0')
        before = self.file.read_bytes()
        self.directory.rename(self.directory.with_name('detached'))
        library = ModuleLibrary(self.directory)
        library.load()
        library.save([self.old])
        with self.assertRaises(ValidationError):
            self.call('edit',self.start,operations=self.transaction(row))
        self.assertEqual(self.file.read_bytes(),before)
