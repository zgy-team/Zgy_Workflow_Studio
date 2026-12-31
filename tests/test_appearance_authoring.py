"""Appearance is isolated local state, including actual loopback requests."""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor

from launch_web_studio import server_for
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.native_close import NativeCloseGate, CloseGateConflict
from workflow_studio.model import ValidationError
from workflow_studio.storage import _module_lock


def expected(theme='liquid-dark', quality='full'):
    return dict(api=1, appearance=dict(theme=theme, quality=quality))


class AppearanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'drafts'
        self.path = self.root / 'preferences' / 'appearance.json'
        self.service = GraphAuthoring(self.root)

    def call(self, action='appearance-get', **extra):
        return self.service.dispatch(dict(api=1, action=action, **extra))

    def set(self, **extra):
        return self.call('appearance-set', **extra)

    def test_default_exact_merge_and_reopen(self):
        self.assertEqual(self.call(), expected())
        self.assertFalse(self.root.exists())
        self.assertEqual(self.set(quality='full'), expected())
        self.assertFalse(self.path.exists())
        self.assertEqual(self.set(theme='heritage'), expected('heritage'))
        self.assertEqual(self.set(quality='minimal'), expected('heritage', 'minimal'))
        self.assertEqual(json.loads(self.path.read_bytes()), dict(schema=1, theme='heritage', quality='minimal'))
        original = self.path.read_bytes()
        with patch('workflow_studio.authoring.appearance._replace', side_effect=AssertionError('unexpected write')):
            self.assertEqual(self.set(quality='minimal'), expected('heritage', 'minimal'))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(GraphAuthoring(self.root).dispatch(dict(api=1, action='appearance-get')), expected('heritage', 'minimal'))
        self.assertEqual([p.name for p in self.root.iterdir()], ['preferences'])

    def test_strict_shape_and_corrupt_data(self):
        self.set(theme='heritage')
        original = self.path.read_bytes()
        for request in ({'theme': None}, {'quality': True}, {'quality': []}, {'quality': 'reduced'},
                        {'theme': '../file'}, {'theme': 'heritage', 'quality': 'minimal'}, {},
                        {'theme': 'heritage', 'workspace': 'maya-blank'}, {'path': 'elsewhere'},
                        {'theme': {'name': 'heritage'}}, {'theme': 'daiqing-dark', 'revision': 'unused'}):
            with self.subTest(request=request), self.assertRaises(ValidationError):
                self.set(**request)
            self.assertEqual(self.path.read_bytes(), original)
        with self.assertRaises(ValidationError):
            self.call(workspace='maya-blank')
        for data in (b'{', b'{"schema":true,"theme":"heritage","quality":"full"}',
                     b'{"schema":1,"theme":"heritage","quality":"full","theme":"liquid-dark"}',
                     b'{"schema":1,"theme":"heritage","quality":"future"}', b'{"schema":1,"theme":"heritage"}',
                     b'{"schema":1,"theme":"heritage","quality":"full","x":0}', b' '*1025, b'\xff'):
            self.path.write_bytes(data)
            with self.subTest(data=data[:80]):
                with self.assertRaises(ValidationError):
                    self.call()
                with self.assertRaises(ValidationError):
                    self.set(quality='minimal')
                self.assertEqual(self.path.read_bytes(), data)

    def test_failed_replace_and_readback(self):
        self.set(theme='heritage')
        original = self.path.read_bytes()
        for action in (patch('workflow_studio.authoring.appearance._replace', side_effect=OSError('I/O')),
                       patch('workflow_studio.authoring.appearance._replace', return_value=None)):
            with action, self.assertRaises(ValidationError):
                self.set(quality='minimal')
            self.assertEqual(self.path.read_bytes(), original)
            self.assertEqual(self.call(), expected('heritage'))

    def test_cross_process_lock_and_merge(self):
        self.set(theme='heritage')
        original = self.path.read_bytes()
        script = ('import json,sys; from workflow_studio.authoring import GraphAuthoring; '
                  'from workflow_studio.model import ValidationError\n'
                  'try: print(json.dumps(GraphAuthoring(sys.argv[1]).dispatch(dict(api=1,action="appearance-set",quality="minimal"))))\n'
                  'except ValidationError: sys.exit(3)')
        def child():
            env = dict(os.environ)
            env['PYTHONPATH'] = str(Path(__file__).resolve().parents[1])+os.pathsep+env.get('PYTHONPATH','')
            return subprocess.run([sys.executable, '-c', script, str(self.root)], env=env,
                                  timeout=20, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with _module_lock(self.path.parent):
            proc = child()
            self.assertEqual(proc.returncode, 3, proc.stderr)
            self.assertEqual(self.path.read_bytes(), original)
        proc = child()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), expected('heritage', 'minimal'))
        self.assertEqual(self.set(theme='daiqing-dark'), expected('daiqing-dark', 'minimal'))

    def test_symlink_or_nonregular_rejected(self):
        self.path.parent.mkdir(parents=True)
        outside = self.root.parent/'sentinel'
        outside.write_bytes(b'outside')
        try:
            self.path.symlink_to(outside)
        except (NotImplementedError, OSError):
            self.skipTest('symlink unsupported')
        with self.assertRaises(ValidationError):
            self.call()
        with self.assertRaises(ValidationError):
            self.set(quality='minimal')
        self.assertEqual(outside.read_bytes(), b'outside')
        self.path.unlink()
        self.path.mkdir()
        with self.assertRaises(ValidationError):
            self.set(quality='minimal')

    def start(self, **options):
        folder = self.root.parent/'static'
        folder.mkdir(exist_ok=True)
        (folder/'index.html').write_text('<html><head></head><body>fixture</body></html>', encoding='utf-8')
        server = server_for(folder, self.root, **options)
        worker = threading.Thread(target=server.serve_forever, args=(.025,), daemon=True)
        worker.start()
        def close():
            server.shutdown()
            worker.join(5)
            server.server_close()
        self.addCleanup(close)
        base = 'http://127.0.0.1:%d'%server.server_port
        with urlopen(base+'/', timeout=5) as response:
            token = re.search(rb'name="studio-session" content="([0-9a-f]{64})"', response.read())[1].decode()
        def post(action, headers=None, **extra):
            h = {'Origin': base, 'X-Studio-Session': token, 'Content-Type': 'application/json'}
            h.update(headers or {})
            req = Request(base+'/api/authoring', data=json.dumps(dict(api=1, action=action, **extra)).encode(), headers=h)
            try:
                with urlopen(req, timeout=5) as response:
                    return response.status, json.load(response)
            except HTTPError as exc:
                try:
                    return exc.code, None
                finally:
                    exc.close()
        return server, post

    def test_actual_cross_port_auth_close_and_graph_unchanged(self):
        a, post = self.start(native_project=True, native_close_gate=NativeCloseGate)
        b, other = self.start()
        self.assertNotEqual(a.server_port, b.server_port)
        self.assertEqual(post('appearance-get'), (200, expected()))
        self.assertFalse(self.root.exists())
        status, graph = post('load', workspace='maya-fbx')
        self.assertEqual(status, 200)
        status, saved = post('edit', workspace='maya-fbx', revision=graph['revision'], operations=[dict(kind='move', id='source', x=123, y=456)])
        self.assertEqual(status, 200)
        before = {p: p.read_bytes() for p in self.root.rglob('*.json')}
        for headers in ({'Origin': 'https://elsewhere.invalid'}, {'X-Studio-Session': 'wrong'}, {'Host': 'elsewhere.invalid'}):
            self.assertEqual(post('appearance-set', headers, quality='minimal')[0], 403)
            self.assertFalse(self.path.exists())
        self.assertEqual(post('appearance-set', theme='heritage'), (200, expected('heritage')))
        self.assertEqual(other('appearance-set', quality='minimal'), (200, expected('heritage','minimal')))
        self.assertEqual(post('appearance-get'), (200, expected('heritage','minimal')))
        self.assertEqual(other('appearance-get'), (200, expected('heritage','minimal')))
        self.assertEqual(post('appearance-set', quality='reduced')[0], 400)
        self.assertEqual(post('load', workspace='maya-fbx'), (200, saved))
        self.assertEqual({p:p.read_bytes() for p in self.root.rglob('*.json') if p != self.path}, before)
        identity = ('a'*32, 'maya-fbx', saved['revision'])
        # The real HTTP gate stays active after the preference write until its
        # exact result returns; a seal cannot overtake the admitted request.
        entered, release = threading.Event(), threading.Event()
        original = GraphAuthoring.dispatch
        def held(service, request):
            result = original(service, request)
            if request.get('action') == 'appearance-set':
                entered.set()
                if not release.wait(5):
                    raise TimeoutError('fixture gate')
            return result
        with patch.object(GraphAuthoring, 'dispatch', held), ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(post, 'appearance-set', theme='daiqing-dark')
            try:
                self.assertTrue(entered.wait(3))
                with self.assertRaises(CloseGateConflict):
                    a.native_close_gate.prepare(*identity)
            finally:
                release.set()
            self.assertEqual(future.result(timeout=5),(200,expected('daiqing-dark','minimal')))
        self.assertEqual(a.native_close_gate.prepare(*identity)['status'], 'sealed')
        raw = self.path.read_bytes()
        self.assertEqual(post('appearance-set', quality='full')[0], 409)
        self.assertEqual(post('appearance-get')[0], 409)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual(a.native_close_gate.cancel(*identity)['status'], 'released')
        self.assertEqual(post('appearance-get'), (200, expected('daiqing-dark','minimal')))
        self.assertEqual({p:p.read_bytes() for p in self.root.rglob('*.json') if p != self.path}, before)
