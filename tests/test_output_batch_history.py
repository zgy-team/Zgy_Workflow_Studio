"""Draft-only output directories: history/legacy pending survive rejected edits."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.service import _fixed_parameter_batch
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import ValidationError


class OutputBatchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.case = Path(tmp.name), 0

    def call(self, action, state=None, **extra):
        if state is not None:
            extra['revision'] = state['revision']
        return self.api.dispatch(dict(api=1, action=action, workspace=self.workspace, **extra))

    def seed(self, host='maya', count=2, schema=3, large=False, pending=None):
        self.case += 1
        self.api = GraphAuthoring(self.root / str(self.case))
        self.workspace = host + '-fbx'
        self.disk = self.root / str(self.case) / self.workspace / 'workspace.json'
        graph = copy.deepcopy(self.call('load')['graph'])
        output = next(n for n in graph['nodes'] if n['ref'] == 'builtin.context.output@1.0.0')
        output['params'].update(directory='old', name='保留首个')
        ids = [output['id']]
        for i in range(1, count):
            n = dict(copy.deepcopy(output), id='out_'+str(i), x=i*20)
            n['params'].update(directory='  旧目录 ', name='保留'+str(i))
            graph['nodes'].append(n)
            ids.append(n['id'])
        if large:
            next(n for n in graph['nodes'] if n['id']=='source')['params']['source'] = 's'*550000
        doc = dict(schema=schema, graph=graph, executables={}, pending=pending, generation='0'*32, undo=[], redo=[])
        if schema==3:
            doc['layout'] = dict(groups=[dict(id='g', title='原有组', nodeIds=ids[:2])], notes=[dict(id='n', text='保留注释', x=1, y=2)])
        store=AuthoringStore(self.disk.parent)
        store.load()
        store.save(doc)
        return self.call('load'), ids

    @staticmethod
    def ops(ids, v):
        return [dict(kind='params', id=i, values={'directory':v}) for i in ids]

    def test_both_hosts_one_undo_and_literal_values(self):
        for host, count in [('maya',2),('blender',64)]:
            state,ids=self.seed(host,count)
            for value in ['', '   ', r'\\server\中文 目录\z', '  相对/目录  ']:
                with self.subTest(host=host,value=value):
                    prior=copy.deepcopy(state)
                    expected=copy.deepcopy(state['graph'])
                    for n in expected['nodes']:
                        if n['id'] in ids:
                            n['params']['directory']=value
                    operations=self.ops(ids,value)
                    self.assertEqual(_fixed_parameter_batch(GraphWorkflow.parse(state['graph']),operations,host),'directory')
                    state=self.call('edit',state,operations=operations)
                    self.assertEqual((state['graph'],state['layout']), (expected,prior['layout']))
                    disk=self.disk.read_bytes()
                    self.assertEqual(self.call('edit',state,operations=operations),state)
                    with self.assertRaises(RevisionConflict):
                        self.call('edit',prior,operations=operations)
                    self.assertEqual(self.disk.read_bytes(),disk)
                    restored=self.call('undo',state)
                    self.assertEqual(restored['graph'],prior['graph'])
                    self.assertEqual(self.call('redo',restored)['graph'],expected)
                    state=self.call('load')

    def test_no_history_or_legacy_pending_zero_writes(self):
        for schema in (2,3):
            for large,pending,message in [(True,None,'可撤销的批量输出目录'),(False,{'id':'output','text':'{'},'未应用')]:
                with self.subTest(schema=schema,large=large):
                    state,ids=self.seed(schema=schema,large=large,pending=pending)
                    disk=self.disk.read_bytes()
                    with self.assertRaisesRegex(ValidationError,message):
                        self.call('edit',state,operations=self.ops(ids,'new/relative'))
                    self.assertEqual(self.disk.read_bytes(),disk)

    def test_near_misses_remain_ordinary_or_invalid(self):
        state,ids=self.seed()
        g=GraphWorkflow.parse(state['graph'])
        classify=lambda ops:_fixed_parameter_batch(g,ops,'maya')
        for v in [None,3,'bad\x00','bad\n','bad\r']:
            self.assertIsNone(classify(self.ops(ids,v)))
            prior=self.disk.read_bytes()
            with self.assertRaises(ValidationError):
                self.call('edit',state,operations=self.ops(ids,v))
            self.assertEqual(self.disk.read_bytes(),prior)
        for ops in [self.ops(ids[:1],'x'),self.ops(ids[:1]*2,'x'),self.ops(['source',ids[0]],'x'),self.ops(ids[:1],'x')+self.ops(ids[1:],'y')]:
            self.assertIsNone(classify(ops))
        extra=self.ops(ids,'x');extra[0]['values']['name']='ordinary';self.assertIsNone(classify(extra))
