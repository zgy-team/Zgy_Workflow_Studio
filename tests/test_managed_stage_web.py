"""True authenticated Web direct/queue using real managed CLI child lifecycle."""
import hashlib
from pathlib import Path
import time
import unittest

import test_run_authoring as run_fixtures
import test_queue_authoring as queue_fixtures
from test_managed_stage_native import real_child, PAYLOAD


class ManagedStageWebTests(unittest.TestCase):
    def setUp(self):
        self.w=run_fixtures.WebRunContract('runTest');self.w.setUp();self.addCleanup(self.w.doCleanups)
        self.ready=self.w.programs/'stage-ready'

    def wait_ready(self,requests):
        until=time.monotonic()+12
        while (not self.ready.is_file() or not self.ready.stat().st_size) and time.monotonic()<until:time.sleep(.02)
        self.assertTrue(self.ready.is_file(),'actual child did not write staged fixture')
        self.assertEqual(len(requests),1)
        req=requests[0];stage=Path(self.ready.read_text(encoding='utf8'))
        self.assertIsNotNone(req.managed_stage)
        self.assertEqual(stage,req.managed_stage.path)
        return req,stage

    def test_direct_success_receipt_and_existing_artifact_witness(self):
        w=self.w
        with real_child('success',self.ready) as requests,w.serving():
            run=w.expect_ok(w.prepared_start())['runId']
            state=w.terminal_state(run);self.assertEqual(state['status'],'succeeded',state)
            req,stage=self.wait_ready(requests)
            self.assertFalse(stage.exists());self.assertEqual(req.outputs[0].read_bytes(),PAYLOAD)
            index=next(i for i,n in enumerate(state['receipt']['nodes']) if n['path']==['result'])
            proof=w.expect_ok(dict(action='artifactVerify',runId=run,nodeIndex=index))
            self.assertTrue(proof['verified']);self.assertEqual(proof['sha256'],hashlib.sha256(PAYLOAD).hexdigest())
            self.assertEqual(req.outputs[0].stat().st_nlink,1)

    def test_queue_cancel_cleans_only_active_stage_and_stops_sibling(self):
        # Reuse existing real authenticated queue fixtures rather than mock a
        # favorable execution outcome. The actual parent cancels our child.
        q=queue_fixtures.QueueAuthoringTests('runTest');q.setUp();self.addCleanup(q.doCleanups);w=q.web
        ready=w.programs/'stage-ready'
        with real_child('kill',ready) as requests,w.serving():
            first=q.add('First');both=q.add('Second')
            q.start(both)
            until=time.monotonic()+12
            while (not ready.is_file() or not ready.stat().st_size) and time.monotonic()<until:time.sleep(.02)
            self.assertTrue(ready.is_file());self.assertEqual(len(requests),1)
            req=requests[0];stage=Path(ready.read_text(encoding='utf8'))
            self.assertEqual(stage,req.managed_stage.path);self.assertTrue(stage.is_dir())
            other=stage.parent/'.zgy-export-legacy-private';other.mkdir();(other/'legacy').write_bytes(b'legacy retention')
            live=q.wait(lambda v:v['active'] and v['items'][0]['status']=='running')
            # Use queue pause/cancel exact batch id contract (current running
            # child id is available on the actual queue item).
            state=w.expect_ok(dict(action='status',runId=live['items'][0]['runId']))
            self.assertEqual(state['status'],'running')
            w.expect_ok(dict(action='cancel',runId=live['items'][0]['runId']))
            final=q.wait(lambda v:not v['active'])
            self.assertEqual([row['status'] for row in final['items']],['cancelled','pending'])
            self.assertFalse(stage.exists());self.assertFalse(req.outputs[0].exists())
            self.assertEqual((other/'legacy').read_bytes(),b'legacy retention')
            self.assertEqual(len(requests),1,'unapproved later queue task launched')

    def test_unknown_queue_retains_stage_and_does_not_replay(self):
        q=queue_fixtures.QueueAuthoringTests('runTest');q.setUp();self.addCleanup(q.doCleanups);w=q.web
        ready=w.programs/'stage-ready'
        with real_child('partial-publish',ready) as requests,w.serving():
            q.add('First');q.start(q.add('Second'))
            until=time.monotonic()+12
            while (not ready.is_file() or not ready.stat().st_size) and time.monotonic()<until:time.sleep(.02)
            self.assertTrue(ready.is_file());self.assertEqual(len(requests),1)
            req=requests[0];stage=Path(ready.read_text(encoding='utf8'))
            self.assertTrue(req.outputs[0].samefile(stage/req.outputs[0].name))
            live=q.wait(lambda v:v['active'] and v['items'][0]['status']=='running')
            w.expect_ok(dict(action='cancel',runId=live['items'][0]['runId']))
            final=q.wait(lambda v:not v['active'])
            self.assertEqual([row['status'] for row in final['items']],['unknown','pending'])
            self.assertTrue(req.outputs[0].samefile(stage/req.outputs[0].name))
            self.assertEqual(req.outputs[0].read_bytes(),PAYLOAD)
            # The existing queue contract permits a new explicit start of
            # unrelated pending items, not a replay of this unknown item.
            rejected=final['items'][0]
            for action in ('queueReprepare','queueRemove'):
                code,result=w.post(dict(action=action,id=rejected['id'],queueRevision=final['queueRevision']))
                self.assertEqual(code,409,result)
            self.assertEqual(q.call('queue')['items'],final['items'])
            self.assertEqual(len(requests),1)
        # Restart retains evidence, does not sweep the stage or launch the
        # unknown prior task. No live child or production output is involved.
        with w.serving():
            restored=q.call('queue')
            self.assertEqual([row['status'] for row in restored['items']],['unknown','pending'])
            self.assertEqual(restored['items'],final['items'])
            self.assertTrue(stage.is_dir());self.assertTrue(req.outputs[0].samefile(stage/req.outputs[0].name))
            for action in ('queueReprepare','queueRemove'):
                code,result=w.post(dict(action=action,id=restored['items'][0]['id'],queueRevision=restored['queueRevision']))
                self.assertEqual(code,409,result)
            self.assertEqual(len(requests),1)


if __name__=='__main__':unittest.main()
