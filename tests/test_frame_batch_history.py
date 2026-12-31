"""Bounded fixed builtin frame batch keeps one reversible CAS; legacy pending is retained."""
import copy,json,tempfile,unittest
from pathlib import Path
from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.service import _fixed_frame_batch,edit_graph
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import ValidationError

class FrameBatchHistoryTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.workspace='maya-fbx';self.case=0
    def call(self,action,state=None,**kw):
        if state is not None:kw['revision']=state['revision']
        return self.api.dispatch(dict(api=1,action=action,workspace=self.workspace,**kw))
    def seed(self,schema=3,count=2,large=False,pending=None):
        self.case+=1;case=self.root/str(self.case);self.api=GraphAuthoring(case);self.disk=case/self.workspace/'workspace.json'
        g=copy.deepcopy(self.call('load')['graph']);source=next(n for n in g['nodes'] if n['id']=='source');source['params']['source']='s'*550000 if large else 'example.ma'
        original=next(n for n in g['nodes'] if n['id']=='frames');original['params']['frames']=[-4,0]
        for i in range(1,count):g['nodes'].append(dict(copy.deepcopy(original),id='extra'+str(i),x=i*12))
        g['nodes'][-1]['params']['frames']=None
        doc=dict(schema=schema,graph=g,executables={},pending=pending,generation='0'*32,undo=[],redo=[])
        if schema==3:doc['layout']=dict(groups=[dict(id='g_a',title='保留',nodeIds=['frames','extra1'])],notes=[dict(id='note_a',text='固定注释',x=12,y=12)])
        store=AuthoringStore(self.disk.parent);store.load();store.save(doc)
        return self.call('load'),doc
    def ops(self,count=2,value=None):return [dict(kind='params',id='frames' if i==0 else 'extra'+str(i),values=dict(frames=value)) for i in range(count)]
    def test_one_batch_noop_undo_and_stale_revision(self):
        for count in (2,64):
            with self.subTest(count=count):
                state,doc=self.seed(count=count);ops=self.ops(count);self.assertTrue(_fixed_frame_batch(GraphWorkflow.parse(doc['graph']),ops,'maya'))
                result=self.call('edit',state,operations=ops)
                self.assertTrue(result['canUndo']);self.assertFalse(result['canRedo']);self.assertEqual(result['layout'],state['layout']);self.assertEqual(len(json.loads(self.disk.read_bytes())['undo']),1)
                after=self.disk.read_bytes();self.assertEqual(self.call('edit',result,operations=ops),result);self.assertEqual(self.disk.read_bytes(),after)
                with self.assertRaises(RevisionConflict):self.call('edit',state,operations=ops)
                self.assertEqual(self.disk.read_bytes(),after);restored=self.call('undo',result);self.assertEqual(restored['graph'],state['graph']);self.assertEqual(restored['layout'],state['layout']);self.assertEqual(self.call('redo',restored)['graph'],result['graph'])
    def test_legacy_capacity_and_pending_are_atomic(self):
        for schema in (2,3):
            with self.subTest(schema=schema):
                state,doc=self.seed(schema=schema,large=True);ops=self.ops();before=self.disk.read_bytes()
                candidate=AuthoringStore.transition(doc,'maya',edited=edit_graph(doc['graph'],ops,'maya').document());self.assertFalse(candidate['undo'])
                with self.assertRaisesRegex(ValidationError,'可撤销的批量时间范围'):self.call('edit',state,operations=ops)
                self.assertEqual(self.disk.read_bytes(),before)
                state,doc=self.seed(schema=schema,pending={'id':'frames','text':'{' });before=self.disk.read_bytes()
                with self.assertRaisesRegex(ValidationError,'未应用'):self.call('edit',state,operations=ops)
                self.assertEqual(self.disk.read_bytes(),before)
    def test_near_capacity_noop_and_ordinary_pending_semantics(self):
        for schema in (2,3):
            with self.subTest(schema=schema):
                state,doc=self.seed(schema=schema,large=True)
                for n in doc['graph']['nodes']:
                    if n['id'] in ('frames','extra1'):n['params']['frames']=None
                store=AuthoringStore(self.disk.parent);store.load();store.save(doc)
                state=self.call('load');prior=self.disk.read_bytes()
                self.assertEqual(self.call('edit',state,operations=self.ops()),state)
                self.assertEqual(self.disk.read_bytes(),prior)
                # Existing ordinary single parameter behavior is intentionally not
                # reinterpreted by the new strict builtin multi-frame detector.
                state,doc=self.seed(schema=schema,pending={'id':'frames','text':'{'})
                result=self.call('edit',state,operations=self.ops(value=[7,8])[:1])
                expected=copy.deepcopy(state['graph']);next(n for n in expected['nodes'] if n['id']=='frames')['params']['frames']=[7,8]
                self.assertEqual(result['graph'],expected)
                self.assertEqual(result['layout'],state['layout'])
                self.assertIsNone(json.loads(self.disk.read_bytes())['pending'])

    def test_detector_does_not_broaden_old_edits(self):
        _,doc=self.seed();g=GraphWorkflow.parse(doc['graph']);ops=self.ops()
        for invalid in (ops[:1],ops+[ops[0]],self.ops(value=[2,1]),self.ops(value=[True,1]),[ops[0],dict(ops[1],id='source')],[ops[0],dict(ops[1],values={'frames':[0,2]})]):self.assertFalse(_fixed_frame_batch(g,invalid,'maya'))
        self.assertFalse(_fixed_frame_batch(g,ops,'blender'))
        # The prior single params path remains supported with a legacy reversed range.
        state=self.call('load');result=self.call('edit',state,operations=self.ops(value=[2,1])[:1]);self.assertEqual(next(n['params']['frames'] for n in result['graph']['nodes'] if n['id']=='frames'),[2,1])
