# -*- coding: utf-8 -*-
"""真实 Maya 验收入口：mayapy tests/maya_csv_smoke.py，仅操作新建临时场景。"""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    # 仅可在独立 mayapy 中运行，不要在 Maya Script Editor 中运行。
    if not Path(sys.executable).stem.lower().startswith("mayapy"):
        raise RuntimeError("请使用独立 mayapy，避免覆盖当前 Maya 场景。")
    import maya.standalone
    maya.standalone.initialize(name="python")
    try:
        import maya.cmds as cmds
        from workflow_studio.runtime.adapters.maya.engine import core
        import subprocess
        with tempfile.TemporaryDirectory(prefix="abcExtraCsvSmoke_") as temp:
            folder = Path(temp)
            cmds.file(new=True, force=True)
            cmds.workspace(str(folder), newWorkspace=True)
            cmds.workspace(saveWorkspace=True)
            cmds.namespace(add="Rig")
            node = cmds.createNode("transform", name="Rig:FRM_WMmultipliers")
            cmds.addAttr(node, longName="strength", attributeType="double", keyable=True)
            cmds.addAttr(node, longName="testSwitch", attributeType="bool", defaultValue=True)
            cmds.addAttr(node, longName="skipMessage", attributeType="message")
            cmds.setKeyframe(node, attribute="strength", time=1001, value=1,
                            inTangentType="linear", outTangentType="linear")
            cmds.setKeyframe(node, attribute="strength", time=1003, value=5,
                            inTangentType="linear", outTangentType="linear")
            cmds.playbackOptions(minTime=1001, maxTime=1003)
            cmds.currentTime(1002)
            cmds.file(rename=str(folder / "demo.ma"))
            cmds.file(save=True, type="mayaAscii")
            config = dict(group_name="", use_auto_timeline=True, manual_start=None,
                          manual_end=None, output_dir=str(folder), add_timestamp=False,
                          enable_abc=False, enable_hair_ctrl=False, enable_pre_roll=False,
                          enable_csv=True, csv_step=1, enable_zip=False)
            result = core.export_group_to_abc(**config)
            assert result and result[4] and cmds.currentTime(query=True) == 1002
            expected = [["frame", "strength", "testSwitch"],
                        ["1001", "1.0", "1"], ["1002", "3.0", "1"], ["1003", "5.0", "1"]]
            with open(result[4], newline="", encoding="utf-8-sig") as file:
                assert list(csv.reader(file)) == expected
            front = Path(result[4]).read_bytes()
            Path(result[4]).unlink()
            if result[2]:Path(result[2]).unlink()
            work = folder / "job"
            work.mkdir()
            from workflow_studio.runtime.task_profile import new_draft, write_draft
            draft=dict(new_draft("maya"),source=str(folder/"demo.ma"),output_dir=str(folder),name="demo",formats=["csv"],targets=[],frames=[1001,1003],options={"csv_node":"Rig:FRM_WMmultipliers","csv_step":1})
            request=work/"job.json";write_draft(request,draft)
            completed=subprocess.run([sys.executable,str(ROOT/"run_workflow_task.py"),"run",str(request)],cwd=str(work),timeout=180)
            assert completed.returncode==0
            assert (folder/"demo.csv").read_bytes()==front
            cmds.file(new=True, force=True)
        print("[OK] Maya CSV 前台/独立进程输出一致，1001–1003 共三帧。")
    finally:
        maya.standalone.uninitialize()


if __name__ == "__main__":
    main()
