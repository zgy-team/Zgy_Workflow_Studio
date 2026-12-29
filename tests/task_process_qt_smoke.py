"""Real Qt controls and QProcess with isolated synthetic children."""
import json
import os
from pathlib import Path
import tempfile
import time
import sys
from unittest.mock import patch
import uuid

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from workflow_studio.runtime.task_profile import RunRequest,new_draft,read_draft
from workflow_studio.qt_task_process import TaskProcess

APP=w.QApplication.instance() or w.QApplication([])
if os.name=="nt":
    font_id=g.QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
    if font_id>=0:APP.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(font_id)[0],10))


def wait_until(predicate,seconds=12):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        APP.processEvents()
        if predicate():return True
        time.sleep(.01)
    return False


def make_request(root,mode):
    temp=tempfile.TemporaryDirectory(prefix="fake-dcc-",dir=str(root))
    directory=Path(temp.name)
    receipt=directory/"receipt.json"
    output=root/("output-"+mode+".abc")
    token=uuid.uuid4().hex
    code=r"""
import json,sys,time
from pathlib import Path
mode,receipt,output,token=sys.argv[1:]
p=Path(output)
print('child started',flush=True)
if mode in ('success','partial','cancel-after'):
    p.write_bytes(b'abc')
if mode in ('success','wrong'):
    if mode=='wrong': p.write_bytes(b'abc')
    Path(receipt).write_text(json.dumps({'schema':1,'run_id':token if mode=='success' else 'wrong','outputs':[str(p.absolute())]}),encoding='utf8')
if mode in ('cancel-before','cancel-after'):
    time.sleep(30)
if mode=='failed':sys.exit(7)
"""
    args=["-c",code,mode,str(receipt),str(output),token]
    return RunRequest(sys.executable,args,directory,{"PYTHONIOENCODING":"utf-8"},(output,),receipt,token,temp)


def main():
    with tempfile.TemporaryDirectory(prefix="zgy-task-process-") as td:
        root=Path(td)
        for mode,expected in (("success","succeeded"),("cancel-before","cancelled")):
            proc=TaskProcess();request=make_request(root,mode);proc.start(request)
            if mode=="cancel-before":
                assert wait_until(lambda:proc.state=="running");proc.cancel()
            assert wait_until(lambda:not proc.busy) and proc.state==expected
        # More transport/receipt outcomes using the actual Qt QProcess controller.
        for mode,expected in (("wrong","unknown"),("partial","unknown"),("failed","failed"),("cancel-after","unknown")):
            proc=TaskProcess()
            request=make_request(root,mode)
            proc.start(request)
            if mode=="cancel-after":
                assert wait_until(lambda:request.outputs[0].exists())
                extra=make_request(root,"unused")
                try:proc.start(extra);raise AssertionError("double start accepted")
                except RuntimeError:pass
                assert not extra.directory.exists()
                proc.cancel()
            assert wait_until(lambda:not proc.busy)
            assert proc.state==expected,(mode,proc.state)
            assert not request.directory.exists()
        proc=TaskProcess()
        bad=make_request(root,"bad-program");bad.program=str(root/"not-an-executable")
        proc.start(bad)
        assert wait_until(lambda:not proc.busy)
        assert proc.state=="failed"
        print("Real QProcess receipts, failure, cancellation and reentry passed")
if __name__=="__main__":main()
