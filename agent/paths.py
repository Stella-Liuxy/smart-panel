"""路径处理：区分源码运行与打包（frozen）运行。

源码运行：资源都在项目根目录。
打包运行：只读资源（ui/skills/AGENTS.md/mcp_server.py/routines.yaml）在 sys._MEIPASS，
          可写数据（workspace/.env/.checkpoints/日志）在 exe 同级目录。
"""

from __future__ import annotations

import sys
from pathlib import Path


def is_frozen() -> bool:
    return getattr(sys, "frozen", False)


def resource_dir() -> Path:
    """只读资源目录。"""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    """可写数据目录。"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
