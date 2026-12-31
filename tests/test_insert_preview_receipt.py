"""Real backend insert-preview/commit: normalized graph and pinned metadata."""
import copy
from pathlib import Path
import tempfile
import unittest

from test_insert_authoring import EDGE, SWAP, add
from web_insert_receipt_fixture import build
from workflow_studio.authoring import RevisionConflict
from workflow_studio.model import ValidationError


class InsertPreviewReceiptTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.api, self.start = build(self.root/'drafts', self.root/'modules')
        self.file = self.root/'drafts'/'maya-blank'/'workspace.json'

    def dispatch(self, action, state, **extra):
        return self.api.dispatch(dict(api=1, workspace='maya-blank',
                                     action=action, revision=state['revision'], **extra))

    def splice(self, state, ref):
        row = next(c for c in self.dispatch('insert-choices',state,edge=EDGE)['choices'] if c['ref']==ref)
        op = add('middle',row['ref'],310,20)
        if row['source']=='installed':
            op.update(kind='add-installed',sha256=row['sha256'])
        ops = [dict(EDGE,kind='disconnect'),op,
               dict(EDGE,kind='connect',replace=False,target='middle',input=row['input']),
               dict(EDGE,kind='connect',replace=False,source='middle',output=row['output'])]
        return dict(operations=ops,choice={k:row[k] for k in ('source','ref','sha256')})

    def test_normalized_preview_identical_to_atomic_builtin_and_nested_commit(self):
        state=self.start
        for ref in (SWAP,'zgy.test.receipt.scene-parent@1.0.0'):
            with self.subTest(ref=ref):
                req=self.splice(state,ref)
                prior=self.file.read_bytes()
                preview=self.dispatch('insert-preview',state,**req)
                self.assertEqual(prior,self.file.read_bytes())
                self.assertEqual(preview['baseRevision'], state['revision'])
                self.assertEqual(preview['revision'], state['revision'])
                self.assertEqual(preview['choice'],req['choice'])
                saved=self.dispatch('edit',state,operations=req['operations'])
                self.assertNotEqual(saved['revision'], state['revision'])
                for key in ('graph','layout','modules','embedded','moduleLibraryConfigured','host',
                            'canUndo','canRedo','workspace','baseRevision','operations'):
                    self.assertEqual(saved[key],preview[key],key)
                self.assertEqual(saved['layout'],state['layout'])
                self.assertTrue(saved['canUndo'])
                self.assertFalse(saved['canRedo'])
                if ref!='builtin.maya.scene.reference-swap@1.1.0':
                    self.assertEqual({m['module_id']+'@'+m['version'] for m in saved['graph']['composites']},
                        {ref,'zgy.test.receipt.scene-child@1.0.0'})
                    self.assertTrue(saved['graph']['nodes'][-1]['params'])
                undone=self.dispatch('undo',saved)
                self.assertEqual(undone['graph'],state['graph'])
                self.assertEqual(undone['layout'],state['layout'])
                redone=self.dispatch('redo',undone)
                self.assertEqual(redone['graph'],saved['graph'])
                self.assertEqual(redone['layout'],saved['layout'])
                state=self.dispatch('undo',redone)

    def test_preview_rejects_nonsplice_pin_scope_and_coordinates_without_any_write(self):
        ref='zgy.test.receipt.scene-parent@1.0.0'
        request=self.splice(self.start,ref)
        before=self.file.read_bytes()
        def changed(path,value):
            result=copy.deepcopy(request)
            obj=result
            for k in path[:-1]: obj=obj[k]
            obj[path[-1]]=value
            return result
        invalid=[
            changed(('choice','source'),'builtin'),
            changed(('choice','sha256'),'0'*64),
            changed(('choice','ref'),'zgy.test.receipt.scene-parent@1.1.0'),
            changed(('operations',1,'sha256'),'0'*64),
            changed(('operations',1,'x'),100001),
            changed(('operations',2,'replace'),True),
            changed(('operations',3,'target'),'sibling'),
            changed(('operations',3,'output'),'wrong'),
            dict(request,operations=request['operations'][:3]),
            dict(request,operations=[dict(kind='move',id='src',x=10,y=20)]),
        ]
        for n,req in enumerate(invalid):
            with self.subTest(case=n),self.assertRaises(ValidationError):
                self.dispatch('insert-preview',self.start,**req)
            self.assertEqual(self.file.read_bytes(),before)
        self.dispatch('edit',self.start,operations=[dict(kind='move',id='src',x=10,y=20)])
        external=self.file.read_bytes()
        with self.assertRaises(RevisionConflict):
            self.dispatch('insert-preview',self.start,**request)
        self.assertEqual(external,self.file.read_bytes())

    def test_legacy_qt_parameter_draft_kept_when_splice_attempted(self):
        from workflow_studio.authoring.store import AuthoringStore
        store=AuthoringStore(self.root/'drafts'/'maya-blank')
        previous=store.load()
        store.save(dict(previous,pending=dict(id='dst',text='[invalid-json')))
        state=self.api.dispatch(dict(api=1,action='load',workspace='maya-blank'))
        req=self.splice(state,SWAP)
        before=self.file.read_bytes()
        with self.assertRaises(ValidationError):
            self.dispatch('insert-preview',state,**req)
        with self.assertRaises(ValidationError):
            self.dispatch('edit',state,operations=req['operations'])
        self.assertEqual(before,self.file.read_bytes())
        for ops in ([dict(EDGE,kind='disconnect')], [dict(EDGE,kind='connect',replace=True)]):
            with self.assertRaises(ValidationError):
                self.dispatch('edit',state,operations=ops)
            self.assertEqual(before,self.file.read_bytes())

    def test_after_preview_competing_mutation_cannot_be_rebased_or_overwritten(self):
        req=self.splice(self.start,SWAP)
        before=self.file.read_bytes()
        self.dispatch('insert-preview',self.start,**req)
        self.assertEqual(before,self.file.read_bytes())
        competitor=self.dispatch('edit',self.start,operations=[dict(kind='move',id='sibling',x=800,y=200)])
        external=self.file.read_bytes()
        with self.assertRaises(RevisionConflict):
            self.dispatch('edit',self.start,operations=req['operations'])
        self.assertEqual(external,self.file.read_bytes())
        self.assertEqual(competitor['graph']['edges'],self.start['graph']['edges'])


if __name__=='__main__':
    unittest.main()
