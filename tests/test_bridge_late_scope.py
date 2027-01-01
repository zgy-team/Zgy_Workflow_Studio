"""Structural target-read checkpoint: exact semantics, no DCC or path I/O."""
import copy
from pathlib import Path
import unittest
from unittest.mock import patch

from workflow_studio.bridge_preview_scope import connection_identity
from workflow_studio.bridge_target_preview import target_requests, target_preview_plan
from workflow_studio.catalog import digest
from workflow_studio.graph import GraphWorkflow
from workflow_studio.graph_composite import compose_graph
from workflow_studio.runtime.bridge.protocol import make_snapshot, new_id, report_binding
from workflow_studio.templates import build


def snapshot():
    return make_snapshot(new_id(), 'Fixture', '', True, 'OBJECT', 2, [1, 10], 30, ['Body'])


class ExactTargetScopeTests(unittest.TestCase):
    def test_same_targets_are_not_same_graph_semantics(self):
        s = snapshot()
        original = build('blender-fbx', {'targets':['Body'], 'directory':'Z:/private-original-output', 'frames':[1, 5]})
        requests, checks, basis = target_preview_plan(original, s)
        self.assertEqual((requests, checks), target_requests(original, s))
        raw = original.document()
        variants = [
            build('blender-fbx', {'targets':['Body'], 'directory':'Z:/private-changed-output', 'frames':[1, 5]}).document(),
            build('blender-fbx', {'targets':['Body'], 'directory':'Z:/private-original-output', 'frames':[2, 9]}).document(),
            build('blender-fbx', {'targets':['Body'], 'directory':'Z:/private-original-output', 'frames':[1, 5], 'source':'Z:/private-source.blend'}).document(),
        ]
        changed_wire = copy.deepcopy(raw)
        changed_wire['edges'] = [row for row in changed_wire['edges'] if row['input'] != 'timeline']
        variants.append(changed_wire)
        original_doc = original.document()
        original_exists = Path.exists
        def exists(path):
            if 'private-' in str(path):
                raise AssertionError('read-only object projection inspected a path')
            return original_exists(path)
        with patch.object(Path,'exists',exists), patch('workflow_studio.live.run_live',side_effect=AssertionError('unexpected execution')):
            for variant in variants:
                with self.subTest(variant=variant):
                    next_rows,next_checks,next_basis = target_preview_plan(variant,s)
                    self.assertEqual((next_rows,next_checks),(requests,checks))
                    self.assertNotEqual(next_basis,basis)
            positions_only = copy.deepcopy(raw)
            positions_only['name']='Display renamed'
            positions_only['nodes'].reverse()
            positions_only['edges'].reverse()
            for row in positions_only['nodes']:
                row['x'] -= 70
                row['y'] += 20
            same_req,same_checks,same_basis = target_preview_plan(positions_only,s)
            self.assertEqual(same_basis,basis)
            self.assertEqual((same_req,same_checks),(requests,checks))
        self.assertEqual(original.document(),original_doc)

    def test_composite_manifest_change_with_same_targets_retires_checkpoint(self):
        s=snapshot()
        _, wrapped=compose_graph(build('blender-fbx',{'targets':['Body']}),{'result'},'Target wrapper',module_id='zgy.test.target-wrapper')
        before=wrapped.document()
        rows,checks,basis=target_preview_plan(wrapped,s)
        after=copy.deepcopy(before)
        manifest=after['composites'][0]
        manifest['description']='Changed validated composite definition'
        manifest['sha256']=digest({k:v for k,v in manifest.items() if k!='sha256'})
        altered=GraphWorkflow.parse(after)
        next_rows,next_checks,next_basis=target_preview_plan(altered,s)
        self.assertEqual((next_rows,next_checks),(rows,checks))
        self.assertNotEqual(next_basis,basis)
        self.assertEqual(wrapped.document(),before)

    def test_foreign_leaf_is_not_silently_ignored(self):
        raw=build('blender-fbx',{'targets':['Body']}).document()
        raw['nodes'].append(dict(id='foreign',ref='builtin.maya.context.frames@1.0.0',params={'frames':None},x=30,y=40))
        with self.assertRaises(ValueError):
            target_preview_plan(GraphWorkflow.parse(raw),snapshot())
        with self.assertRaises(ValueError):
            target_requests(GraphWorkflow.parse(raw),snapshot())

    def test_connection_identity_changes_without_reusing_endpoint_as_session(self):
        record=dict(id=new_id(),host='blender',dcc_version='4.3.2',endpoint_id=new_id(),capabilities=['scene.snapshot','scene.report','scene.target-check'],state='paired')
        scope=connection_identity(record)
        self.assertIsNotNone(scope)
        self.assertEqual(connection_identity(dict(record,state='busy')),scope,'read identity is distinct from transient connection state')
        for changed in (dict(record,id=new_id()),dict(record,endpoint_id=new_id()),
                        dict(record,dcc_version='4.4'),dict(record,capabilities=['scene.snapshot']),
                        dict(record,host='maya',capabilities=['scene.snapshot'])):
            self.assertNotEqual(connection_identity(changed),scope)
        self.assertIsNone(connection_identity(dict(record,capabilities=[])))
        self.assertIsNone(connection_identity(dict(record,endpoint_id='')))

    def test_snapshot_digest_is_not_scene_content_revision(self):
        s=snapshot();endpoint=new_id()
        # Object visibility or mesh data may change while snapshot metadata
        # stays identical. Never substitute prior eligibility for a new read.
        self.assertEqual(report_binding(s,'blender',endpoint),report_binding(s,'blender',endpoint))
        self.assertNotEqual(report_binding(s,'blender',endpoint),report_binding(s,'blender',new_id()))


if __name__=='__main__':unittest.main()
