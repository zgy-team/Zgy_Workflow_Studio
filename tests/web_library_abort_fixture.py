"""Loopback-only browser cancellation fixture; real GraphAuthoring/HTTP/gate.

Commands on private subprocess stdin, never exposed to the HTTP client.
A hold leaves the actual native admission activity occupied until the real
handler's response path exits. No actual workspace or real DCC access.
"""
import json
import os
from pathlib import Path
import sys
from threading import Event, Lock, Thread, local

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from web_library_wire_fixture import seed
from launch_web_studio import server_for
from workflow_studio.authoring import GraphAuthoring
from workflow_studio.authoring.native_close import NativeCloseGate, CloseGateConflict

dist, drafts, modules = map(Path, sys.argv[1:4])
seed(drafts, modules)
server = server_for(dist, drafts, module_directory=modules, native_project=True,
                    native_close_gate=NativeCloseGate)
lock, log_lock = Lock(), Lock()
records, gates, active, reply_attempts = [], {}, set(), {}
state = local()
original_dispatch = GraphAuthoring.dispatch
handler = server.RequestHandlerClass
original_handler = handler.dispatch_post
original_reply = handler.json_reply
target = os.path.abspath(drafts / 'maya-blank' / 'workspace.json')
writes = []


def emit(**data):
    with log_lock:
        print(json.dumps(data, ensure_ascii=False), flush=True)


def audit(event, args):
    if event == 'os.rename' and isinstance(args[1], (str, bytes)) and os.path.abspath(os.fsdecode(args[1])) == target:
        writes.append(1)


def dispatch(self, request):
    action = request.get('action')
    with lock:
        serial = len(records) + 1
        record = dict(serial=serial, action=action, workspace=request.get('workspace'), edge=request.get('edge'))
        records.append(record)
        # Hold choice, preview and write separately until the test decides.
        event = gates[serial] = Event() if action in ('insert-choices', 'insert-preview', 'edit') else None
        if event is not None:
            active.add(serial)
            state.serial = serial
    if event is not None:
        emit(event='entered', **record)
        if not event.wait(25):
            emit(event='fixture-timeout', serial=serial)
            raise RuntimeError('test hold timed out')
    result = original_dispatch(self, request)
    if event is not None:
        emit(event='dispatched', serial=serial, revision=result.get('revision'), choices=len(result.get('choices', [])))
    return result


def dispatch_handler(self, *args):
    state.serial = None
    try:
        return original_handler(self, *args)
    finally:
        serial = state.serial
        if serial is not None:
            with lock:
                active.discard(serial)
            emit(event='handler-exited', serial=serial)


def json_reply(self, status, value):
    serial = getattr(state, 'serial', None)
    if serial is not None:
        with lock:
            reply_attempts.setdefault(serial, []).append(status)
    return original_reply(self, status, value)


GraphAuthoring.dispatch = dispatch
handler.dispatch_post = dispatch_handler
handler.json_reply = json_reply
sys.addaudithook(audit)


def command_loop():
    for line in sys.stdin:
        request = json.loads(line)
        ident, command = request['id'], request['cmd']
        try:
            if command == 'release':
                with lock:
                    gates[request['serial']].set()
                result = True
            elif command == 'snapshot':
                with lock:
                    result = dict(records=list(records), active=sorted(active),
                                  replies={str(k): list(v) for k, v in reply_attempts.items()},
                                  writes=len(writes))
            elif command == 'prepare':
                try:
                    result = server.native_close_gate.prepare(request['closeId'], request['workspace'], request['revision'])
                except CloseGateConflict:
                    result = {'status': 'busy'}
            elif command == 'cancel':
                result = server.native_close_gate.cancel(request['closeId'], request['workspace'], request['revision'])
            else:
                raise ValueError('unknown fixture command')
            emit(event='reply', id=ident, result=result)
        except Exception as exc:
            emit(event='reply', id=ident, error=repr(exc))


Thread(target=command_loop, daemon=True).start()
emit(event='ready', url='http://127.0.0.1:%d/' % server.server_port)
server.serve_forever()
