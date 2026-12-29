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
        from abc_hair_exporter import core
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
            work = folder / "job"
            work.mkdir()
            job = core._prepare_background_job(config, str(work))
            request = work / "job.json"
            core._write_job_json(str(request), job)
            completed = subprocess.run([sys.executable, str(ROOT / "abc_hair_exporter" / "worker.py"),
                                        str(request)], cwd=str(folder), timeout=180)
            assert completed.returncode == 0, completed.returncode
            remote = core._read_job_json(str(work / "result.json"))["result"]
            assert Path(remote[4]).name == "demo.csv"
            assert Path(remote[4]).read_bytes() == front
            cmds.file(new=True, force=True)
        print("[OK] Maya CSV 前台/独立进程输出一致，1001–1003 共三帧。")
    finally:
        maya.standalone.uninitialize()


if __name__ == "__main__":
    main()
