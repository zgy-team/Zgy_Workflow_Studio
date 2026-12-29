# -*- coding: utf-8 -*-
"""真实 Maya 几何验收；仅独立 mayapy 运行，不打开生产场景。"""
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    if not Path(sys.executable).stem.lower().startswith("mayapy"):
        raise RuntimeError("必须在独立 mayapy 中运行。")
    import maya.standalone
    maya.standalone.initialize(name="python")
    try:
        import maya.cmds as cmds
        from workflow_studio.runtime.adapters.maya.engine import core, abc_selection
        for plugin in ("AbcExport", "AbcImport"):
            cmds.loadPlugin(plugin, quiet=True)
        with tempfile.TemporaryDirectory(prefix="abcExactSmoke_") as temp:
            folder = Path(temp)
            cmds.file(new=True, force=True)
            cmds.namespace(add="Rig")
            group = cmds.group(empty=True, name="Rig:asset")
            body = cmds.parent(cmds.polyCube(name="Rig:body")[0], group)[0]
            cmds.parent(cmds.polySphere(name="Rig:unused")[0], group)
            cmds.parent(cmds.polySphere(name="Rig:nested")[0], body)
            cmds.polyCube(name="head")
            cmds.select("|Rig:asset|Rig:unused", replace=True)
            original = cmds.ls(selection=True, long=True)
            nodes = ["|Rig:asset|Rig:body", "|head"]
            plan = abc_selection.resolve(cmds, nodes)
            assert len(plan["shapes"]) == 2, plan
            path = str(folder / "exact.abc")
            # Same isolated batch refresh allowance as the background worker.
            core._SOURCE_SCENE_NAME = str(folder / "fixture.ma")
            try:
                core._export_alembic("", 1, 2, path, selection_plan=plan)
            finally:
                core._SOURCE_SCENE_NAME = None
            assert cmds.ls(selection=True, long=True) == original
            assert Path(path).stat().st_size > 0
            cmds.file(new=True, force=True)
            cmds.namespace(add="Rig")
            cmds.AbcImport(path, mode="import")
            meshes = {p.rsplit("|", 1)[0].rsplit("|", 1)[-1].rsplit(":", 1)[-1]
                      for p in (cmds.ls(type="mesh", long=True) or [])
                      if not cmds.getAttr(p + ".intermediateObject")}
            assert meshes == {"body", "head"}, meshes
            cmds.file(new=True, force=True)
        print("[OK] 真 Maya Alembic 重导入：只含 body/head；排除 unused/nested；原选择恢复。")
    finally:
        maya.standalone.uninitialize()


if __name__ == "__main__":
    main()
