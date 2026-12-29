"""Actual GUI -> QProcess -> DCC CLI -> exact receipt and output proof.

Run with mayapy (no standalone init in Qt owner) and --blender <exe>.
Only generated scene fixtures and temporary configuration directories.
"""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from zgy_ui.qt import QtWidgets as w,QtGui as g
from export_workbench.editor import EditorWindow
from export_workbench.editor_model import new_draft
APP=w.QApplication.instance() or w.QApplication([])
if os.name=="nt":
    font_id=g.QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
    if font_id>=0:APP.setFont(g.QFont(g.QFontDatabase.applicationFontFamilies(font_id)[0],10))

MAYA_FIXTURE=r"""
import maya.standalone
import sys
maya.standalone.initialize(name='python')
try:
 import maya.cmds as cmds
 cmds.file(new=True,force=True)
 cmds.polyCube(name='RequiredBody')
 cmds.polyCube(name='ExcludedMesh')
 control=cmds.createNode('transform',name='AttributeFixture')
 cmds.addAttr(control,longName='value',attributeType='double',keyable=True)
 cmds.setKeyframe(control,attribute='value',time=1001,value=1,inTangentType='linear',outTangentType='linear')
 cmds.setKeyframe(control,attribute='value',time=1003,value=5,inTangentType='linear',outTangentType='linear')
 head=cmds.createNode('transform',name='HairHeadFixture')
 cmds.createNode('transform',name='HairPoseFixture')
 cmds.setKeyframe(head,attribute='translateX',time=1000,value=0)
 cmds.setKeyframe(head,attribute='translateX',time=1003,value=3)
 cmds.playbackOptions(minTime=1001,maxTime=1003)
 cmds.file(rename=sys.argv[1]);cmds.file(save=True,type='mayaAscii')
finally:
 maya.standalone.uninitialize()
"""

BLENDER_FIXTURE=r"""
import bpy,sys
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.object.empty_add();parent=bpy.context.object;parent.name='HierarchyParent';parent.location.x=10.
bpy.ops.mesh.primitive_cube_add();body=bpy.context.object;body.name='RequiredBody';body.parent=parent
body.location.x=1.;body.keyframe_insert(data_path='location',frame=101)
body.location.x=4.;body.keyframe_insert(data_path='location',frame=103)
bpy.ops.mesh.primitive_cube_add();body2=bpy.context.object;body2.name='ExcludedMesh';body2.parent=parent
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index('--')+1])
"""

def wait(win,seconds=180):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        APP.processEvents()
        if not win.process.busy:return True
        time.sleep(.02)
    return False

def run_window(win,draft,exe,expected):
    win._set_draft(draft);win.executable.setText(str(exe))
    preview=win.preview()
    assert preview and not preview.conflicts
    assert win.run_button.isEnabled()
    assert not win.process.busy
    win.run_button.click()
    assert win.process.busy and not win.run_button.isEnabled()
    temp=win.process.request.directory
    assert wait(win),win.log.toPlainText()
    assert win.process.state=="succeeded",win.status.text()+"\n"+win.log.toPlainText()
    assert not temp.exists()
    assert {p.name for p in preview.outputs}==set(expected)
    assert all(p.is_file() and p.stat().st_size>0 for p in preview.outputs)
    assert win.preview().conflicts and not win.run_button.isEnabled()
    print("[OK] GUI "+draft["host"]+" QProcess + CLI + receipt: "+", ".join(expected),flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--blender",required=True)
    args=parser.parse_args()
    assert Path(sys.executable).stem.lower().startswith("mayapy")
    with tempfile.TemporaryDirectory(prefix="zgy_editor_hosts_") as td:
        temp=Path(td)
        maya_scene=temp/"sample.ma";blender_scene=temp/"sample.blend"
        maya_script=temp/"make_maya.py";maya_script.write_text(MAYA_FIXTURE,encoding="utf8")
        blender_script=temp/"make_blender.py";blender_script.write_text(BLENDER_FIXTURE,encoding="utf8")
        env=os.environ.copy();env["MAYA_APP_DIR"]=str(temp/"maya_fixture_app");env["BLENDER_USER_CONFIG"]=str(temp/"blender_fixture_app")
        subprocess.run([sys.executable,str(maya_script),str(maya_scene)],cwd=str(temp),env=env,timeout=150,check=True)
        subprocess.run([args.blender,"--background","--factory-startup","--disable-autoexec","--python-exit-code","17",
                        "--python",str(blender_script),"--",str(blender_scene)],cwd=str(temp),env=env,timeout=120,check=True)
        before={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in (maya_scene,blender_scene)}
        output=temp/"output";output.mkdir()
        win=EditorWindow(temp/"editor_config");win.show();APP.processEvents()
        maya=dict(new_draft("maya"),source=str(maya_scene),output_dir=str(output),name="maya",
                  formats=["abc","hair-fbx","csv","zip"],targets=["|RequiredBody"],frames=[1001,1003],
                  options={"csv_node":"AttributeFixture","csv_step":1,"hair_target":"HairHeadFixture","hair_ctrl_name":"HairBakeFixture","controllers":["HairPoseFixture"]})
        run_window(win,maya,sys.executable,["maya.abc","maya_hair_contrl.fbx","maya.csv","maya_info.txt","maya.zip"])
        with open(output/"maya.csv",encoding="utf-8-sig",newline="") as f:
            assert list(csv.reader(f))==[["frame","value"],["1001","1.0"],["1002","3.0"],["1003","5.0"]]
        with zipfile.ZipFile(output/"maya.zip") as z:
            assert set(z.namelist())=={"maya.abc","maya_hair_contrl.fbx","maya.csv","maya_info.txt"} and z.testzip() is None
        blender=dict(new_draft("blender"),source=str(blender_scene),output_dir=str(output),name="blender",
                     formats=["abc","fbx","zip"],targets=["RequiredBody"],frames=[101,103],options={})
        run_window(win,blender,args.blender,["blender.abc","blender.fbx","blender.zip"])
        with zipfile.ZipFile(output/"blender.zip") as z:
            assert set(z.namelist())=={"blender.abc","blender.fbx"} and z.testzip() is None
        assert before=={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in before}
        win.close();APP.processEvents()
        print("[OK] Combined graphical route completed; both original scene hashes unchanged",flush=True)

if __name__=="__main__":main()
