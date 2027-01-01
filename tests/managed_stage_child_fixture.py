"""Tiny real process exercising canonical CLI, runner, and receipt publication.

Only the DCC adapter is synthetic; no executable path/argv comes from Web.
Supports actual abnormal exit between stage write, exclusive publication and
receipt, including POSIX forced-kill fallback. Test files are few KiB.
"""
import argparse
import os
from pathlib import Path
import signal
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from workflow_studio.runtime import cli, runner
from workflow_studio.runtime.adapters.blender import BlenderAdapter
from workflow_studio.runtime.adapters import blender
from workflow_studio.runtime import geometry_snapshot

parser=argparse.ArgumentParser()
parser.add_argument('--mode',required=True)
parser.add_argument('--ready',required=True)
before=sys.argv[1:sys.argv.index('--')]
tail=sys.argv[sys.argv.index('--')+1:]
args=parser.parse_args(before)
ready=Path(args.ready)
real=BlenderAdapter()

def notify(stage):
    # Externally observable only after actual stage creation and file write.
    temporary=ready.with_suffix('.tmp')
    temporary.write_text(str(stage),encoding='utf8');os.replace(temporary,ready)

def hold():
    while True:time.sleep(.05)

class SyntheticAdapter(runner.Adapter):
    capabilities=real.capabilities
    def validate(self, job):
        assert job.host=='blender' and job.formats in (('fbx',),('obj-snapshot',))
    def files(self,job):
        return [job.name+('.fbx' if job.formats==('fbx',) else '.obj')]
    def export(self,job,stage):
        artifact=stage/self.files(job)[0]
        artifact.write_bytes(b'Synthetic trusted child fixture\n'+b'x'*2048)
        if args.mode=='kill':
            if os.name!='nt':signal.signal(signal.SIGTERM,signal.SIG_IGN)
            notify(stage);hold()
        elif args.mode=='nonzero':
            notify(stage);os._exit(7)
        elif args.mode=='zero-no-receipt':
            notify(stage);os._exit(0)
        elif args.mode=='success':
            notify(stage)
        elif args.mode=='partial-publish':
            if os.name!='nt':signal.signal(signal.SIGTERM,signal.SIG_IGN)
            original_link=runner.os.link
            def actual_link(src,dst,*a,**kw):
                # Do not fabricate success: invoke the real exclusive link
                # and block before returning to runner's publication loop.
                original_link(src,dst,*a,**kw)
                notify(stage);hold()
            runner.os.link=actual_link
        else:raise AssertionError('unknown fixture mode')

# Retain real plan/runner/CLI/receipt. Replace only SDK adapter selection.
runner.registry=lambda:{'blender':SyntheticAdapter()}
geometry_snapshot.GeometrySnapshotAdapter=lambda *_:SyntheticAdapter()
cli.main(tail)
