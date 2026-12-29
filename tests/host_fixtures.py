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
from workflow_studio.runtime.task_profile import new_draft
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
