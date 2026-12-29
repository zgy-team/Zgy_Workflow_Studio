# -*- coding: utf-8 -*-
"""独立 mayapy 入口：不加载 UI，直接调用共享核心。"""
import os
import sys
import traceback


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("Usage: mayapy worker.py job.json", file=sys.stderr)
        return 2
    # 绝对路径启动时，确保导入本安装目录下的包而非其他版本。
    package_parent = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, package_parent)
    import maya.standalone as standalone
    initialized = False
    try:
        standalone.initialize(name="python")
        initialized = True
        from abc_hair_exporter import core
        return core._background_worker(os.path.abspath(argv[0]))
    except Exception:
        traceback.print_exc()
        return 1
    finally:
        if initialized:
            try:
                standalone.uninitialize()
            except Exception:
                traceback.print_exc()


if __name__ == "__main__":
    sys.exit(main())
