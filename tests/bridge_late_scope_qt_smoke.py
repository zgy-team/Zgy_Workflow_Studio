"""Real Qt selection → authenticated TCP → native-owner pump → QThread callback.

Synthetic query-only Blender and Maya snapshots; no DCC SDK or exporter.
Actual native Blender target/report smokes stay independent. No fake receipts.
"""
import copy
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from zgy_ui.qt import QtWidgets as w, QtCore as c
from workflow_studio.editor import StudioWindow
from workflow_studio.bridge_ui import BridgeMonitor
from workflow_studio.bridge_target_preview import target_requests
from workflow_studio.templates import build
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.runtime.bridge.protocol import make_snapshot, new_id, report_binding
from workflow_studio.runtime.bridge.service import BridgeServer

class QueryHost:
    def __init__(self, name, host='blender', capability=True):
        self.name=name
        self.host=host
        self.scene=new_id()
        self.owner=threading.get_ident()
        self.reads=0
        self.reports=0
        self.targets=0
        self.visible=True
        self.meshes=7
        self.selected=['Body'] if host=='blender' else ['|Body']
        kwargs=dict(inspector=self.inspect,target_checker=self.check) if capability and host=='blender' else {}
        self.server=BridgeServer(host,'Synthetic-read-only',self.snapshot,**kwargs).start()
    def snapshot(self):
        assert threading.get_ident()==self.owner,'host snapshot off native owner'
        self.reads+=1
        return make_snapshot(self.scene,self.name,'',True,'OBJECT' if self.host=='blender' else 'maya',
                             3,[1,10],30,self.selected)
    def inspect(self):
        assert threading.get_ident()==self.owner
        self.reports+=1
        return dict(meshes=self.meshes,cameras=0,armatures=1,libraries=0,fps=30.0,playback=[1.0,10.0])
    def check(self,checks):
        assert threading.get_ident()==self.owner
        self.targets+=1
        return [dict(row,status=('eligible' if self.visible else 'hidden') if row['name']=='Body' else 'missing') for row in checks]

def main():
    app=w.QApplication.instance() or w.QApplication([])
    a=QueryHost('Blender A')
    b=QueryHost('Maya B','maya',False)
    legacy=QueryHost('Blender legacy','blender',False)
    services=[a.server,b.server,legacy.server]
    errors=[];caught=[]
    old_hook=sys.excepthook
    def hook(kind,value,tb):
        errors.append(str(value));old_hook(kind,value,tb)
    sys.excepthook=hook
    try:
        with tempfile.TemporaryDirectory(prefix='studio_late_bridge_scope_') as td:
            win=StudioWindow(td);win.show();win.open_graph()
            graph=win._graph_window
            def set_graph(value):graph.load_value(GraphWorkflow.parse(value) if isinstance(value,dict) else value)
            def base(**params):return build('blender-fbx',dict(targets=['Body'],**params))
            set_graph(base())
            def callback():
                dialog=app.activeModalWidget()
                try:
                    assert isinstance(dialog,BridgeMonitor)
                    hub=dialog.hub
                    def settle():
                        deadline=time.monotonic()+15
                        while dialog.worker is not None and time.monotonic()<deadline:
                            for service in services:
                                if service.running:service.pump()
                            app.processEvents();time.sleep(.005)
                        app.processEvents()
                        assert dialog.worker is None,dialog.status.toolTip()
                    def pending(service):
                        deadline=time.monotonic()+3
                        while time.monotonic()<deadline:
                            with service._lock:
                                if service._pending is not None:return
                            time.sleep(.005)
                        raise AssertionError('authentic request never reached owner queue')
                    def completed_before_ui(service):
                        pending(service)
                        worker=dialog.worker
                        deadline=time.monotonic()+6
                        while not worker.isFinished() and time.monotonic()<deadline:
                            service.pump();time.sleep(.005)
                        assert worker.isFinished() and dialog.worker is worker,'expected queued Qt callback'
                    def attach(service):
                        dialog.code.setText(service.pairing.code())
                        dialog.attach_button.click();settle()
                        assert dialog.code.text()==''
                        return dialog._current()
                    def select(ident):
                        rows=[i for i in range(dialog.hosts.count()) if dialog.hosts.item(i).data(c.Qt.UserRole)==ident]
                        assert len(rows)==1,('no unique selected row',ident,hub.list_connections())
                        # Genuine list selection signal. Programmatic selection simulates
                        # application/external transition while user controls are disabled.
                        dialog.hosts.setCurrentRow(rows[0])
                        assert dialog._current()==ident
                    def text():return dialog.snapshot.toPlainText()
                    def bind(ident):
                        select(ident);dialog.refresh_button.click();settle()
                        assert dialog._current()==ident and dialog._snapshot_binding is not None,(dialog.status.toolTip(),text())
                    def expect_empty(ident):
                        assert dialog._current()==ident,'late worker reselected a retired host'
                        assert text()=='','late private result leaked into newer selection: '+text()
                        assert dialog._snapshot_binding is None
                        assert not dialog.target_preview_button.isEnabled() and not dialog.inspect_button.isEnabled()
                    def start(action):
                        control=getattr(dialog,action+'_button')
                        assert control.isEnabled(),(action,dialog.status.toolTip())
                        control.click()
                        assert dialog.worker is not None
                        pending(a.server)
                    def normal_targets():
                        reads=a.targets;start('target_preview');settle()
                        assert a.targets==reads+1 and 'Body：通过' in text(),text()
                    def normal_inspect():
                        calls=a.reports;start('inspect');settle()
                        assert a.reports==calls+1 and '网格对象：7' in text(),text()

                    aid=attach(a.server)
                    bid=attach(b.server)
                    bind(aid);normal_targets();normal_inspect()
                    # Same authenticated selected ID and snapshot, graph semantic
                    # changes preserving target requests must discard late output.
                    initial=base(directory='Z:/original-private-output',frames=[1,5])
                    set_graph(initial)
                    stale_variants=[
                        base(directory='Z:/changed-private-output',frames=[1,5]),
                        base(directory='Z:/original-private-output',frames=[2,7]),
                        base(directory='Z:/original-private-output',frames=[1,5],source='Z:/changed-private-scene.blend')
                    ]
                    cut=initial.document();cut['edges']=[e for e in cut['edges'] if e['input']!='timeline'];stale_variants.append(GraphWorkflow.parse(cut))
                    for changed in stale_variants:
                        set_graph(initial);snap=dialog._snapshot_binding[1]
                        assert target_requests(initial,snap)==target_requests(changed,snap),'invalid same-requests fixture'
                        old=a.targets;start('target_preview');set_graph(changed);settle()
                        assert a.targets==old+1
                        assert dialog._current()==aid and dialog._snapshot_binding==(aid,snap)
                        assert 'Body：通过' not in text() and '画布' in dialog.status.toolTip(),(dialog.status.toolTip(),text())
                        normal_targets()
                    # Composite semantics separately: same flattened exported
                    # node paths and object checks, newly validated manifest digest.
                    _,wrapped=compose_graph(initial,{'result'},'Target wrapper',module_id='zgy.test.late.target')
                    altered=copy.deepcopy(wrapped.document());manifest=altered['composites'][0]
                    manifest['description']='Changed validated composite metadata'
                    manifest['sha256']=digest({k:v for k,v in manifest.items() if k!='sha256'})
                    changed=GraphWorkflow.parse(altered)
                    set_graph(wrapped);assert target_requests(wrapped,dialog._snapshot_binding[1])==target_requests(changed,dialog._snapshot_binding[1])
                    assert wrapped.composites[0]['sha256']!=changed.composites[0]['sha256'],'fixture must use distinct immutable manifests'
                    start('target_preview');set_graph(changed);settle();assert 'Body：通过' not in text()
                    normal_targets()
                    # A coordinate-only edit does not invalidate a valid query.
                    set_graph(initial);visual=initial.document();visual['name']='Only visual layout'
                    for row in visual['nodes']:row['x']+=30;row['y']-=17
                    start('target_preview');set_graph(visual);settle();assert 'Body：通过' in text(),text()
                    # Foreign DCC leaf (no new context source) must reject before
                    # any actual authenticated target request; no mixed host claim.
                    foreign=initial.document()
                    foreign['nodes'].append(dict(id='foreign',ref='builtin.maya.context.frames@1.0.0',params={'frames':None},x=0,y=0))
                    set_graph(foreign);calls=a.targets;dialog.target_preview_button.click();settle()
                    assert a.targets==calls and 'Body：通过' not in text()
                    set_graph(initial)
                    # Real selected-object check, report and refresh all reject
                    # a selection switch while native read is actually pending.
                    for read in ('target_preview','inspect','refresh'):
                        bind(aid);start(read);select(bid);settle();expect_empty(bid)
                        bind(bid);assert 'Maya B' in text() and '|Body' in text()
                    # A -> B -> A still retires the prior observation, especially
                    # refresh which has no old snapshot binding after dispatch.
                    for read in ('target_preview','inspect','refresh'):
                        bind(aid);start(read);select(bid);select(aid);settle();expect_empty(aid)
                        bind(aid);assert 'Blender A' in text()
                    # True scene-change rejection from old connection arrives
                    # after a newer selection. It cannot reselect old host.
                    bind(aid);start('inspect');a.scene=new_id();select(bid);settle();expect_empty(bid)
                    bind(aid)
                    # Consume valid host result, deliberately hold delivery of
                    # Qt signal. A real new authenticated session replaces the
                    # same endpoint ID before old GUI callback may present it.
                    for read in ('target_preview','inspect','refresh'):
                        bind(aid);start(read);completed_before_ui(a.server)
                        old=aid;aid=hub.attach(a.server.pairing.code())
                        assert aid!=old and old not in {row['id'] for row in hub.list_connections()}
                        settle()
                        assert 'Body：通过' not in text() and '网格对象：7' not in text()
                        assert dialog._snapshot_binding is None,('retired receipt applied',read,text())
                        # Re-list actual new record; explicit fresh read recovers.
                        dialog._list();bind(aid)
                    # Different endpoint/capability: legacy Blender cannot
                    # inherit full host target/report eligibility from old A.
                    bind(aid);start('target_preview');completed_before_ui(a.server)
                    legacy_id=hub.attach(legacy.server.pairing.code())
                    assert legacy_id!=aid
                    dialog._list(legacy_id);settle();expect_empty(legacy_id)
                    bind(legacy_id);assert 'Blender legacy' in text()
                    assert not dialog.inspect_button.isEnabled() and not dialog.target_preview_button.isEnabled()
                    # Attach success also has a delayed native snapshot result.
                    # Existing newer selection remains authoritative.
                    bind(bid)
                    dialog.code.setText(a.server.pairing.code());dialog.attach_button.click()
                    completed_before_ui(a.server)
                    select(legacy_id);settle();expect_empty(legacy_id)
                    bind(legacy_id);assert 'Blender legacy' in text()
                    # Same metadata does not imply equal mesh content/visibility.
                    # Real reads must continue returning changed eligibility.
                    full=[r for r in hub.list_connections() if r['host']=='blender' and 'scene.target-check' in r['capabilities']]
                    assert len(full)==1;aid=full[0]['id'];bind(aid)
                    binding=dialog._snapshot_binding
                    a.visible=False;start('target_preview');settle()
                    assert dialog._snapshot_binding==binding and 'Body：不可见' in text()
                    a.visible=True;normal_targets()
                    assert report_binding(binding[1],'blender',a.server.endpoint_id)==report_binding(dialog._snapshot_binding[1],'blender',a.server.endpoint_id)
                    normal_inspect()
                    assert not errors,errors
                except BaseException as exc:
                    caught.append(exc)
                finally:
                    if dialog and dialog.worker is not None:
                        deadline=time.monotonic()+8
                        while dialog.worker is not None and time.monotonic()<deadline:
                            for service in services:
                                if service.running:service.pump()
                            app.processEvents();time.sleep(.005)
                    if dialog:dialog.close()
            c.QTimer.singleShot(30,callback)
            win.open_host_connections()
            if caught:raise caught[0]
            win.close();app.processEvents()
    finally:
        for service in services:
            if service.running:service.stop()
        sys.excepthook=old_hook
    assert not errors,errors
    print('PASS real Qt authenticated stale target, scene report, refresh, attach callbacks, exact scope and same-target graph drift; synthetic read-only hosts',w.__name__)

if __name__=='__main__':main()
