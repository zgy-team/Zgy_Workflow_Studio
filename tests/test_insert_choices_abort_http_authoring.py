"""Real HTTP cancellation cannot retire Python calculation or native admission."""
import json
from pathlib import Path
import re
import socket
import struct
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from launch_web_studio import server_for
from workflow_studio.authoring.native_close import NativeCloseGate, CloseGateConflict
from workflow_studio.authoring import service as authoring


class InsertChoicesAbortHTTPTests(unittest.TestCase):
    def test_cancelled_peer_slots_and_native_gate_are_independent(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'index.html').write_text('<html><head></head></html>')
            with server_for(root, root / 'drafts', native_project=True,
                            native_close_gate=NativeCloseGate) as server:
                thread = threading.Thread(target=server.serve_forever, args=(.025,), daemon=True)
                thread.start()
                origin = 'http://127.0.0.1:%d' % server.server_port
                with urlopen(origin + '/', timeout=5) as response:
                    token = re.search(rb'name="studio-session" content="([0-9a-f]{64})"', response.read())[1].decode()
                headers = {'Origin': origin, 'X-Studio-Session': token, 'Content-Type': 'application/json'}
                workspace = 'maya-blank'
                edge = dict(source='src', output='scene', target='dst', input='scene')

                def wire(action, **fields):
                    chosen = fields.pop('workspace', workspace)
                    if chosen is not None:
                        fields['workspace'] = chosen
                    return json.dumps(dict(api=1, action=action, **fields)).encode()

                def call(action, **fields):
                    request = Request(origin + '/api/authoring', data=wire(action, **fields), headers=headers)
                    try:
                        with urlopen(request, timeout=5) as response:
                            return response.status, json.load(response)
                    except HTTPError as exc:
                        with exc:
                            return exc.code, (json.load(exc) if exc.headers.get_content_type() == 'application/json' else None)

                def send_then_cancel():
                    peer = socket.create_connection(('127.0.0.1', server.server_port), timeout=5)
                    data = wire('insert-choices', revision=revision, edge=edge)
                    request = ('POST /api/authoring HTTP/1.0\r\nHost: 127.0.0.1:%d\r\n' % server.server_port)
                    request += ''.join('%s: %s\r\n' % h for h in headers.items())
                    request += 'Content-Length: %d\r\n\r\n' % len(data)
                    peer.sendall(request.encode() + data)
                    return peer

                def reset(peer):
                    # Explicit TCP reset makes a write to the abandoned real
                    # client fail on both Windows and POSIX, not merely delay.
                    peer.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER,
                                    struct.pack('HH' if sys.platform == 'win32' else 'ii', 1, 0))
                    peer.close()

                entered = [threading.Event(), threading.Event()]
                release = [threading.Event(), threading.Event()]
                response_entered, response_release = threading.Event(), threading.Event()
                second_handler_finished = threading.Event()
                replies, failed_sends, errors, invocations = [], [], [], []
                peer_ports = []
                lock = threading.Lock()
                first_peers = []
                original_compute, original_reply = authoring.node_choices, server.RequestHandlerClass.json_reply
                original_finish = server.RequestHandlerClass.finish

                def compute(*args, **kwargs):
                    with lock:
                        index = len(invocations)
                        invocations.append(index)
                    if index < 2:
                        entered[index].set()
                        if not release[index].wait(8):
                            raise RuntimeError('fixture computation timeout')
                    return original_compute(*args, **kwargs)

                def reply(handler, status, value):
                    port = handler.client_address[1]
                    with lock:
                        replies.append((port, status))
                    if peer_ports and port == peer_ports[0]:
                        response_entered.set()
                        if not response_release.wait(8):
                            raise RuntimeError('fixture response timeout')
                    try:
                        return original_reply(handler, status, value)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        with lock:
                            failed_sends.append(port)
                        raise

                def finish(handler):
                    try:
                        return original_finish(handler)
                    finally:
                        if len(peer_ports) == 2 and handler.client_address[1] == peer_ports[1]:
                            second_handler_finished.set()

                gate = server.native_close_gate
                try:
                    status, initial = call('load')
                    self.assertEqual(status, 200)
                    ops = [dict(kind='add', id='src', ref='builtin.maya.scene.source@1.0.0', params={}, x=0,y=0),
                           dict(kind='add', id='dst', ref='builtin.context.output@1.0.0', params={}, x=500,y=0),
                           dict(edge, kind='connect', replace=False)]
                    status, saved = call('edit', revision=initial['revision'], operations=ops)
                    self.assertEqual(status, 200)
                    revision = saved['revision']
                    identity = ('a' * 32, workspace, revision)
                    persisted = root / 'drafts' / workspace / 'workspace.json'
                    baseline = persisted.read_bytes()
                    with patch.object(authoring, 'node_choices', compute), \
                         patch.object(server.RequestHandlerClass, 'json_reply', reply), \
                         patch.object(server.RequestHandlerClass, 'finish', finish), \
                         patch.object(server, 'handle_error', lambda *_: errors.append(sys.exc_info()[0])):
                        try:
                            for index in range(2):
                                peer = send_then_cancel()
                                first_peers.append(peer)
                                peer_ports.append(peer.getsockname()[1])
                                self.assertTrue(entered[index].wait(5), 'old request entered real computation')
                                reset(peer)
                            # Browser cancellation has not retired either
                            # calculation. Third receives explicit HTTP busy.
                            self.assertEqual(call('insert-choices', revision=revision, edge=edge)[0], 429)
                            status, busy = call('insert-choices', revision=revision, edge=edge)
                            self.assertEqual(status, 429)
                            self.assertEqual(busy['error'], 'insert_choices_busy')
                            self.assertNotIn('choices', busy)
                            self.assertEqual(len(invocations), 2)
                            self.assertEqual(call('insert-choices', revision=revision)[0], 400)
                            self.assertEqual(call('load'), (200, saved))
                            self.assertEqual(call('appearance-set', workspace=None, theme='heritage')[0], 200,
                                             'unrelated write does not wait on compatibility slots')
                            self.assertEqual(call('appearance-get', workspace=None)[1]['appearance']['theme'], 'heritage')
                            self.assertEqual(persisted.read_bytes(), baseline)
                            with self.assertRaises(CloseGateConflict):
                                gate.prepare(*identity)
                            # When the first calculation actually finishes, a
                            # new request may use its slot. Its response send
                            # is still held inside the native activity gate.
                            release[0].set()
                            self.assertTrue(response_entered.wait(5))
                            status, value = call('insert-choices', revision=revision, edge=edge)
                            self.assertEqual(status, 200)
                            self.assertTrue(value['choices'])
                            self.assertEqual(value['message'], '')
                            self.assertEqual(len(invocations), 3)
                            with self.assertRaises(CloseGateConflict):
                                gate.prepare(*identity)
                            release[1].set()
                            self.assertTrue(second_handler_finished.wait(5))
                            # The first response is still deliberately held:
                            # the native gate must not equate computation slot
                            # release with completion of the HTTP activity.
                            with self.assertRaises(CloseGateConflict):
                                gate.prepare(*identity)
                        finally:
                            for event in release:
                                event.set()
                            response_release.set()
                            for peer in first_peers:
                                peer.close()
                        deadline = time.monotonic() + 5
                        while True:
                            try:
                                self.assertEqual(gate.prepare(*identity)['status'], 'sealed')
                                break
                            except CloseGateConflict:
                                if time.monotonic() >= deadline:
                                    raise
                                time.sleep(.01)
                        self.assertEqual(call('load')[0], 409)
                        gate.cancel(*identity)
                        self.assertEqual(call('load'), (200, saved))
                        self.assertEqual(call('insert-choices', revision=revision, edge=dict(edge, target='missing'))[0], 400)
                        self.assertEqual(call('insert-choices', revision='stored:' + '0'*64, edge=edge)[0], 409)
                        for port in peer_ports:
                            self.assertEqual([status for p,status in replies if p == port], [200],
                                             'one response attempt for a cancelled read, never a second 503')
                        self.assertCountEqual(failed_sends, peer_ports, 'real TCP cancellation failed each send')
                        self.assertEqual(errors, [], 'no uncaught peer disconnect')
                        # A computation failure also frees its slot; neither
                        # read error nor disconnect modifies the draft.
                        with patch.object(authoring, 'node_choices', side_effect=RuntimeError('fixture failure')):
                            self.assertEqual(call('insert-choices', revision=revision, edge=edge)[0], 503)
                        self.assertEqual(call('insert-choices', revision=revision, edge=edge)[0], 200)
                        self.assertEqual(persisted.read_bytes(), baseline)
                finally:
                    for event in release:
                        event.set()
                    response_release.set()
                    server.shutdown()
                    thread.join(5)

if __name__ == '__main__':
    unittest.main()
