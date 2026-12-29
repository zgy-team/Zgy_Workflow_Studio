"""Real Qt controls and QProcess with isolated synthetic children."""
import json
import os
from pathlib import Path
import tempfile
import time
import sys
from unittest.mock import patch
import uuid

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtCore as c,QtGui as g
from export_workbench.editor import EditorWindow
from export_workbench.editor_model import RunRequest,new_draft,read_draft
from export_workbench.process import TaskProcess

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
    with tempfile.TemporaryDirectory(prefix="zgy-editor-qt-") as td:
        root=Path(td)
        source_maya=root/"one.ma";source_maya.write_bytes(b"synthetic plan only")
        source_blender=root/"two.blend";source_blender.write_bytes(b"synthetic plan only")
        output=root/"outputs";output.mkdir()
        config=root/"config";config.mkdir()
        sentinel=config/"abc_hair_exporter_preferences.json";sentinel.write_bytes(b"do-not-touch")
        store=config/"workbench_editor"
        win=EditorWindow(store)
        win.show();APP.processEvents()
        maya=dict(new_draft("maya"),source=str(source_maya),output_dir=str(output),name="maya_shot",
                  formats=["abc","csv"],targets=["|asset|Body"],frames=[1001,1003],options={"csv_node":"AttributeFixture"})
        win._set_draft(maya)
        assert win.collect()==maya,win.collect()
        assert win.option_panel.isExpanded()
        assert win.preview() is not None
        assert win.run_button.isEnabled()
        assert not win.copy_button.isEnabled()
        saved=root/"maya.json";win.save_to(saved)
        assert read_draft(saved)==maya
        # Explicit plan regenerates safe display command, no process started.
        win.preview();assert win.copy_button.isEnabled()
        assert "mayapy" in win.command.toPlainText() and not win.process.busy
        win.host_box.setCurrentIndex(win.host_box.findData("blender"));APP.processEvents()
        assert set(win._format_checks)=={"abc","fbx","zip"}
        assert set(win._option_fields)=={"global_scale","export_hair","export_particles"}
        blender=dict(new_draft("blender"),source=str(source_blender),output_dir=str(output),name="blender_shot",
                     formats=["abc","fbx","zip"],targets=["RequiredBody"],frames=[101,103],options={"global_scale":0.25})
        win._set_draft(blender)
        assert win.collect()==blender
        assert win.preview() is not None
        conflict=output/"blender_shot.fbx";conflict.write_bytes(b"existing")
        assert win.preview().conflicts==(conflict,)
        assert not win.run_button.isEnabled()
        conflict.unlink()
        win.host_box.setCurrentIndex(win.host_box.findData("maya"));APP.processEvents()
        assert win.collect()==maya
        win.host_box.setCurrentIndex(win.host_box.findData("blender"));APP.processEvents()
        assert win.collect()==blender
        win.theme_box.setCurrentIndex(win.theme_box.findData("liquid-light"))
        win.executable.setText("C:/host/blender.exe")
        win.close();APP.processEvents()
        restored=EditorWindow(store);restored.show();APP.processEvents()
        assert restored.collect()==blender and restored.executable.text()=="C:/host/blender.exe"
        assert restored.theme_box.currentData()=="liquid-light"
        restored.host_box.setCurrentIndex(restored.host_box.findData("maya"));APP.processEvents()
        assert restored.collect()==maya
        for width,height in ((390,610),(560,720),(820,760),(1010,720)):
            restored.resize(width,height);APP.processEvents()
            assert restored.width()==width,(width,restored.width())
            assert wait_until(lambda:restored.scroll.horizontalScrollBar().maximum()==0,1.0),(width,restored.scroll.horizontalScrollBar().maximum(),restored.scroll.widget().width(),restored.scroll.viewport().width())
            assert restored.scroll.widget().width()<=restored.scroll.viewport().width()+1,(width,restored.scroll.widget().width(),restored.scroll.viewport().width())
        # Click real UI run and cancel entry points with an isolated fake runtime.
        restored._set_draft(blender);restored.preview()
        request=make_request(root,"success")
        with patch("export_workbench.editor.prepare_run",return_value=request):
            restored.run_button.click()
            assert restored.process.busy and not restored.load_button.isEnabled() and not restored.run_button.isEnabled()
            assert wait_until(lambda:not restored.process.busy)
        assert restored.process.state=="succeeded" and request.outputs[0].is_file()
        assert "child started" in restored.log.toPlainText()
        restored.preview()
        request=make_request(root,"cancel-before")
        with patch("export_workbench.editor.prepare_run",return_value=request):
            restored.run_button.click()
            assert wait_until(lambda:restored.process.state=="running")
            assert not restored.close(),"active process must prevent close"
            restored.cancel_button.click()
            assert wait_until(lambda:not restored.process.busy)
        assert restored.process.state=="cancelled"
        restored.close();APP.processEvents()
        assert sentinel.read_bytes()==b"do-not-touch"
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
        print("[OK] Editor host/format options, JSON roundtrip, profile persistence, 4 responsive widths, no original config writes, real QProcess states and cancellation")

if __name__=="__main__":main()
