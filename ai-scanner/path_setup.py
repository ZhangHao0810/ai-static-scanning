"""
将 submodule 包加入 sys.path，实现免安装导入。
必须在其他模块导入 submodule 之前调用 setup()。
"""
import os
import sys

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_SUBMODULE_PATHS = [
    os.path.join(_BASE_DIR, "llm-guard"),        # import llm_guard
    os.path.join(_BASE_DIR, "skill-scanner"),     # import skill_scanner
    os.path.join(_BASE_DIR, "mcp-scanner"),       # import mcpscanner
    os.path.join(_BASE_DIR, "nova-proximity"),    # import lib.*
]


def setup():
    """将所有 submodule 路径注入 sys.path（幂等）。"""
    for p in _SUBMODULE_PATHS:
        if os.path.isdir(p) and p not in sys.path:
            sys.path.insert(0, p)
