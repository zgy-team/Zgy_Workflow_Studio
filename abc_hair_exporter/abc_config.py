# -*- coding: utf-8 -*-
"""固定生产 ABC 导出配置；前台和后台共用。"""

# Verbose 属于 AbcExport 外层命令参数，不是 jobArg。
ABC_VERBOSE = True

# 仅启用截图选中的 job 参数；其他布尔选项保持未指定。
ABC_JOB_FLAGS = (
    "-uvWrite",
    "-writeColorSets",
    "-writeFaceSets",
    "-worldSpace",
    "-writeUVSets",
)
