"""Session clipboard snapshots; graph writes remain ordinary atomic CAS."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from workflow_studio.authoring import GraphAuthoring, RevisionConflict
from workflow_studio.authoring.store import AuthoringStore
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.model import ValidationError


class ClipboardTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'drafts'
        self.api=GraphAuthoring(self.root,module_directory=self.root.parent/'library')

    def call(self,action,ws='maya-fbx',state=None,**extra):
        if state is not None: extra['revision']=state['revision']
        return self.api.dispatch(dict(api=1,action=action,workspace=ws,**extra))

    def capture(self,state,ids,ws='maya-fbx'):
        result=self.call('clipboard-copy',ws,state,ids=ids)
        self.assertEqual(set(result),{'api','workspace','revision','host','clipboardToken','count'})
        self.assertEqual((result['api'],result['workspace'],result['revision'],result['count']),(1,ws,state['revision'],len(ids)))
        self.assertRegex(result['clipboardToken'],r'^[a-f0-9]{64}$')
        return result['clipboardToken']

    def paste(self,state,token,ids,ws='maya-blank',x=200,y=300):
        return self.call('clipboard-paste',ws,state,clipboardToken=token,newIds=ids,x=x,y=y)

    def bytes(self,ws): return (self.root/ws/'workspace.json').read_bytes()

    def test_readonly_copy_snapshot_source_changes_target_history_and_repeat(self):
        initial=self.call('load'); ids=['result','source','frames']
        initial_token=self.capture(initial,ids)
        self.assertFalse(self.root.exists())
        source=self.call('edit',state=initial,operations=[dict(kind='move',id='source',x=-200,y=-50),dict(kind='params',id='frames',values={'frames':[11,37]})])
        source=self.call('layout',state=source,operation=dict(kind='add-note',id='src_note',text='source only',x=0,y=0))
        before=self.bytes('maya-fbx');token=self.capture(source,ids)
        self.assertEqual(before,self.bytes('maya-fbx'))
        self.assertNotEqual(initial_token,token)
        self.call('edit',state=source,operations=[dict(kind='remove-many',ids=ids)])
        source_after=self.bytes('maya-fbx')
        target=self.call('load','maya-blank')
        target=self.call('layout','maya-blank',target,operation=dict(kind='add-note',id='target_note',text='keep',x=0,y=0))
        target_before=json.loads(self.bytes('maya-blank'))
        new=['n_result','n_source','n_frames'];mapped=dict(zip(ids,new))
        pasted=self.paste(target,token,new)
        original={n['id']:n for n in source['graph']['nodes']};selected=[original[i] for i in ids]
        ox=min(n['x'] for n in selected);oy=min(n['y'] for n in selected)
        self.assertEqual(pasted['pastedIds'],new)
        self.assertEqual((pasted['workspace'],pasted['clipboardToken']),('maya-blank',token))
        self.assertEqual(pasted['graph']['nodes'],[dict(n,id=mapped[n['id']],x=n['x']-ox+200,y=n['y']-oy+300) for n in selected])
        internal=[dict(e,source=mapped[e['source']],target=mapped[e['target']]) for e in source['graph']['edges'] if e['source'] in mapped and e['target'] in mapped]
        self.assertTrue(internal)
        self.assertEqual(pasted['graph']['edges'],internal)
        self.assertEqual(pasted['layout'],target['layout'])
        self.assertEqual(self.bytes('maya-fbx'),source_after)
        self.assertFalse((self.root.parent/'library').exists())
        written=json.loads(self.bytes('maya-blank'))
        self.assertEqual(len(written['undo']),len(target_before['undo'])+1)
        undone=self.call('undo','maya-blank',pasted)
        self.assertEqual((undone['graph'],undone['layout']),(target['graph'],target['layout']))
        redone=self.call('redo','maya-blank',undone)
        self.assertEqual(redone['graph'],pasted['graph'])
        repeated=self.paste(redone,token,['again_result','again_source','again_frames'],x=400,y=500)
        self.assertEqual(len(repeated['graph']['nodes']),6)
        self.assertEqual(len(repeated['graph']['edges']),2*len(internal))

    def test_nested_closure_merge_and_conflicting_pin(self):
        s=self.call('load')
        s=self.call('compose',state=s,ids=['frames','output'],name='inner')
        ref=s['embedded'][0]['ref'];node=next(n for n in s['graph']['nodes'] if n['ref']==ref)
        s=self.call('compose',state=s,ids=[node['id']],name='outer')
        outer=next(n for n in s['graph']['nodes'] if n['ref'].startswith('local.graph.'))
        s=self.call('compose',state=s,ids=['source'],name='unrelated')
        self.assertEqual(len(s['graph']['composites']),3)
        token=self.capture(s,[outer['id']]);t=self.call('load','maya-blank')
        p=self.paste(t,token,['copy1'])
        self.assertEqual(len(p['graph']['composites']),2)
        self.assertEqual(p['graph']['nodes'][0]['ref'],outer['ref'])
        again=self.paste(p,token,['copy2'])
        self.assertEqual(again['graph']['composites'],p['graph']['composites'])
        self.assertFalse((self.root.parent/'library').exists())
        store=AuthoringStore(self.root/'maya-blank');doc=store.load();raw=doc['graph']
        m=next(m for m in raw['composites'] if m['module_id']+'@'+m['version']==outer['ref'])
        m['name']='conflicting valid name';m['sha256']=digest({k:v for k,v in m.items() if k!='sha256'})
        GraphWorkflow.parse(raw);store.save(doc)
        fresh=self.call('load','maya-blank');before=self.bytes('maya-blank')
        with self.assertRaises(ValidationError): self.paste(fresh,token,['copy3'])
        self.assertEqual(self.bytes('maya-blank'),before)

    def test_bounds_expiry_session_and_invalid_requests_never_write(self):
        s=self.call('load');t=self.call('load','maya-blank')
        for ids in ([],['source','source'],['missing'],['invalid/id'],[True],'source',['source']*129):
            with self.assertRaises(ValidationError): self.call('clipboard-copy',state=s,ids=ids)
        with patch('workflow_studio.authoring.clipboard.time.monotonic',return_value=100):
            token=self.capture(s,['source','frames'])
        with patch('workflow_studio.authoring.clipboard.time.monotonic',return_value=101):
            for bad,ids,x,y in [('0'*64,['a','b'],0,0),(token,['a'],0,0),(token,['a','a'],0,0),(token,['a','b'],True,0),(token,['a','b'],100001,0),(token,['a/x','b'],0,0),(token,['a','b'],100000,100000)]:
                with self.assertRaises(ValidationError): self.paste(t,bad,ids,x=x,y=y)
            with self.assertRaises(ValidationError): self.paste(self.call('load','blender-blank'),token,['a','b'],ws='blender-blank')
            with self.assertRaises(ValidationError): GraphAuthoring(self.root).dispatch(dict(api=1,action='clipboard-paste',workspace='maya-blank',revision=t['revision'],clipboardToken=token,newIds=['a','b'],x=0,y=0))
        with patch('workflow_studio.authoring.clipboard.time.monotonic',return_value=1900):
            with self.assertRaises(ValidationError): self.paste(t,token,['a','b'])
        self.assertFalse(self.root.exists())
        token=self.capture(s,['source'])
        saved=self.paste(t,token,['new'])
        before=self.bytes('maya-blank')
        with self.assertRaises(RevisionConflict): self.paste(t,token,['stale'])
        with self.assertRaises(ValidationError): self.paste(saved,token,['new'])
        with patch.object(AuthoringStore,'transition',return_value=dict(undo=[])):
            with self.assertRaises(ValidationError): self.paste(saved,token,['no_history'])
        self.assertEqual(self.bytes('maya-blank'),before)

    def test_bounded_lru(self):
        s=self.call('load')
        with patch('workflow_studio.authoring.clipboard.MAX_ENTRIES',2):
            a,b=self.capture(s,['source']),self.capture(s,['frames'])
            self.api.clipboard._snapshot(a)
            c=self.capture(s,['result'])
            with self.assertRaises(ValidationError): self.api.clipboard._snapshot(b)
            self.api.clipboard._snapshot(a);self.api.clipboard._snapshot(c)
            self.assertEqual(len(self.api.clipboard._entries),2)
            self.assertEqual(self.api.clipboard._size,sum(len(data) for _,data in self.api.clipboard._entries.values()))
            self.assertLessEqual(self.api.clipboard._size,4*1024*1024)

    def test_installed_pin_survives_corrupt_library_and_pending_target(self):
        from test_installed_authoring import install_fixture
        from workflow_studio.storage import ModuleLibrary
        from workflow_studio.model import Registry
        library=self.root.parent/'library'
        install_fixture(library)
        source=self.call('load')
        pinned=self.call('catalog',state=source)['modules'][0]
        source=self.call('edit',state=source,operations=[dict(kind='add-installed',id='installed_node',ref=pinned['ref'],sha256=pinned['sha256'],params={},x=15,y=25)])
        token=self.capture(source,['installed_node'])
        ModuleLibrary(library).path.write_text('{}',encoding='utf8')
        target=self.call('load','maya-blank')
        pasted=self.paste(target,token,['new_installed'])
        self.assertEqual(pasted['graph']['nodes'][0]['ref'],pinned['ref'])
        self.assertEqual(Registry(pasted['graph']['composites']).get(pinned['ref']).sha256,pinned['sha256'])
        store=AuthoringStore(self.root/'maya-blank')
        doc=store.load();doc['pending']={'id':'new_installed','text':'{'};store.save(doc)
        before=self.bytes('maya-blank')
        with self.assertRaises(ValidationError):
            self.paste(self.call('load','maya-blank'),token,['another_installed'])
        self.assertEqual(self.bytes('maya-blank'),before)

    def test_requested_paste_does_not_overwrite_parallel_target_edit(self):
        source=self.call('load')
        token=self.capture(source,['source'])
        target=self.call('load','maya-blank')
        parallel=GraphAuthoring(self.root)
        original=AuthoringStore.save
        fired=[]
        def competing(store,doc):
            if not fired:
                fired.append(True)
                parallel.dispatch(dict(api=1,action='edit',workspace='maya-blank',revision=target['revision'],operations=[dict(kind='add',id='parallel_source',ref='builtin.maya.scene.source@1.0.0',params={},x=3,y=4)]))
            return original(store,doc)
        with patch.object(AuthoringStore,'save',competing):
            with self.assertRaises(RevisionConflict):
                self.paste(target,token,['losing_paste'])
        self.assertEqual([n['id'] for n in self.call('load','maya-blank')['graph']['nodes']],['parallel_source'])

    def test_byte_budget_evicts_without_overwriting_existing_token_on_reject(self):
        s=self.call('load')
        a=self.capture(s,['source'])
        one=self.api.clipboard._size
        with patch('workflow_studio.authoring.clipboard.MAX_TOTAL_BYTES',one):
            with self.assertRaises(ValidationError):
                self.capture(s,['source','frames','result'])
            self.api.clipboard._snapshot(a)
            b=self.capture(s,['source'])
            with self.assertRaises(ValidationError): self.api.clipboard._snapshot(a)
            self.api.clipboard._snapshot(b)
            self.assertLessEqual(self.api.clipboard._size,one)

    def test_planned_module_cannot_be_newly_pasted(self):
        initial=self.call('load')
        graph=initial['graph']
        graph['nodes']=[dict(id='planned',ref='builtin.maya.inspect.scene@1.0.0',params={},x=0,y=0)]
        graph['edges']=[];graph['composites']=[]
        graph=GraphWorkflow.parse(graph).document()
        store=AuthoringStore(self.root/'maya-fbx');store.load();store.save(dict(schema=1,graph=graph,executables={},pending=None))
        token=self.capture(self.call('load'),['planned'])
        t=self.call('load','maya-blank')
        with self.assertRaises(ValidationError): self.paste(t,token,['cloned_planned'])
        self.assertFalse((self.root/'maya-blank'/'workspace.json').exists())
