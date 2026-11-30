"""四个核心工具：read / write / edit / bash。

设计要点：
- 所有文件路径强制限制在 workspace/ 沙箱内（resolve 后做前缀校验，越界即拒绝）。
- 工具返回字符串（给模型看），出错时抛出带可读信息的 ValueError，由循环捕获后回灌给模型。
- write 自动建目录 + 原子写；edit 做精确替换且要求 old 唯一。
"""

from __future__ import annotations

import base64
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from agent.paths import data_dir

WORKSPACE = data_dir() / "workspace"
WORKSPACE.mkdir(parents=True, exist_ok=True)


def _seed_workspace() -> None:
    """首次运行往沙箱放示例文件（打包版沙箱是空的，源码版已有则跳过）。"""
    if any(WORKSPACE.iterdir()):
        return
    (WORKSPACE / "README.md").write_text(
        "# workspace（沙箱目录）\n\n智能体的所有文件操作都限制在这个目录里。\n\n"
        "- `stats.py`：一个统计函数示例（含一个故意的 bug）\n"
        "- `test_stats.py`：对应的测试\n\n"
        "演示建议：让智能体「帮我跑一下测试」，或「对空列表的处理有问题，改掉」。\n",
        encoding="utf-8",
    )
    (WORKSPACE / "stats.py").write_text(
        "def mean(nums):\n"
        "    \"\"\"返回列表平均值。\"\"\"\n"
        "    if not nums:\n"
        "        return 0  # BUG：空列表应该抛 ValueError\n"
        "    return sum(nums) / len(nums)\n",
        encoding="utf-8",
    )
    (WORKSPACE / "test_stats.py").write_text(
        "import pytest\n\n"
        "from stats import mean\n\n\n"
        "def test_mean_normal():\n"
        "    assert mean([1, 2, 3, 4]) == 2.5\n\n\n"
        "def test_mean_empty():\n"
        "    with pytest.raises(ValueError):\n"
        "        mean([])\n",
        encoding="utf-8",
    )


_seed_workspace()

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
_MAX_READ_LINES = 500
_MAX_BASH_TIMEOUT = 120


def _resolve(path: str) -> Path:
    """把用户给的路径解析到沙箱内，越界直接拒绝。"""
    root = WORKSPACE.resolve()
    p = (WORKSPACE / path).resolve()
    if root != p and root not in p.parents:
        raise ValueError(f"路径越界：{path}（只能访问 workspace/ 内的文件）")
    return p


def _atomic_write(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=".tmp_")
    os.close(fd)
    tmp_path = Path(tmp)
    tmp_path.write_text(text, encoding="utf-8")
    os.replace(str(tmp_path), str(p))


def read(path: str, offset: int = 0, limit: int = 200) -> str:
    """读取文本文件（带行号、可翻页）或图片（返回 base64 多模态内容块）。"""
    p = _resolve(path)
    if not p.exists():
        raise ValueError(f"文件不存在：{path}（可用目录：workspace/）")
    if p.suffix.lower() in _IMAGE_EXTS:
        data = base64.b64encode(p.read_bytes()).decode("ascii")
        return (
            f"[图片] {p.name}（base64 多模态内容块）\n"
            f"mime=image/{p.suffix.lower().lstrip('.')}\n"
            f"data:{data}"
        )
    text = p.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    total = len(lines)
    offset = max(0, offset)
    limit = max(1, min(limit, _MAX_READ_LINES))
    chunk = lines[offset : offset + limit]
    out = "\n".join(f"{offset + i + 1:>6}\t{line}" for i, line in enumerate(chunk))
    remaining = total - (offset + len(chunk))
    if remaining > 0:
        out += f"\n…（后面还有 {remaining} 行，用 offset={offset + len(chunk)} 继续读）"
    if total == 0:
        out = "(空文件)"
    return out


def write(path: str, content: str) -> str:
    """写入文本文件；自动创建父目录，原子写；覆盖时报告行数变化。"""
    p = _resolve(path)
    existed = p.exists()
    old_lines = 0
    if existed:
        old_lines = len(p.read_text(encoding="utf-8", errors="replace").splitlines())
    _atomic_write(p, content)
    new_lines = len(content.splitlines()) if content else 0
    action = "覆盖" if existed else "新建"
    return f"已{action} {path}（{old_lines} 行 → {new_lines} 行）"


def edit(path: str, old: str, new: str) -> str:
    """精确字符串替换；old 必须唯一出现，出现 0 次或多次都报错（不允许猜）。"""
    p = _resolve(path)
    if not p.exists():
        raise ValueError(f"文件不存在：{path}")
    text = p.read_text(encoding="utf-8")
    count = text.count(old)
    if count == 0:
        raise ValueError(f"找不到要替换的内容：{old[:80]!r}")
    if count > 1:
        raise ValueError(f"要替换的内容出现了 {count} 次，不唯一，请提供更多上下文")
    _atomic_write(p, text.replace(old, new, 1))
    return f"已替换 1 处：{old[:40]!r} → {new[:40]!r}"


def bash(command: str, timeout: int = 30) -> str:
    """在沙箱内执行 shell 命令，返回 exit_code + stdout + stderr。

    把当前解释器所在目录（如 .venv\\Scripts）加进 PATH，保证子进程里 `python`
    解析到和运行智能体同一个环境（这样 `python -m pytest` 能命中 venv 里的 pytest）。
    """
    timeout = max(1, min(timeout, _MAX_BASH_TIMEOUT))
    env = os.environ.copy()
    scripts_dir = str(Path(sys.executable).parent)
    env["PATH"] = scripts_dir + os.pathsep + env.get("PATH", "")
    try:
        r = subprocess.run(
            command,
            shell=True,
            cwd=str(WORKSPACE),
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
    except subprocess.TimeoutExpired:
        raise ValueError(f"命令超时（>{timeout}s）：{command}")
    out = r.stdout or ""
    err = r.stderr or ""
    return (
        f"exit={r.returncode}\n"
        f"--- stdout ---\n{out if out else '(无输出)'}\n"
        f"--- stderr ---\n{err if err else '(无输出)'}"
    )


# ---- 工具的 JSON Schema（给模型看的"说明书"）----

_TOOL_DEFS = [
    {
        "name": "read",
        "description": "读取 workspace/ 内的文本文件（带行号、可翻页）或图片（返回 base64）。当用户要查看、读懂某个文件内容时使用。",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "相对 workspace/ 的文件路径，如 stats.py"},
                "offset": {"type": "integer", "description": "从第几行开始读（0 起）"},
                "limit": {"type": "integer", "description": "最多读多少行"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "write",
        "description": "把内容写入 workspace/ 内的文件，自动创建父目录。用于新建文件或整体覆盖某个文件。",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "相对 workspace/ 的文件路径"},
                "content": {"type": "string", "description": "要写入的完整文本内容"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "edit",
        "description": "对文件做精确字符串替换（old → new）。old 必须唯一出现，出现 0 次或多次都会报错。用于小范围修改，不要整文件重写。",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "相对 workspace/ 的文件路径"},
                "old": {"type": "string", "description": "要替换的原文本（必须唯一出现）"},
                "new": {"type": "string", "description": "替换后的文本"},
            },
            "required": ["path", "old", "new"],
        },
    },
    {
        "name": "bash",
        "description": "在 workspace/ 内执行 shell 命令（搜索、git、装依赖、跑测试等）。返回 exit_code + stdout + stderr。",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "要执行的命令"},
                "timeout": {"type": "integer", "description": "超时秒数，默认 30"},
            },
            "required": ["command"],
        },
    },
]

TOOLS = {
    "read": {"fn": read, "schema": _TOOL_DEFS[0]},
    "write": {"fn": write, "schema": _TOOL_DEFS[1]},
    "edit": {"fn": edit, "schema": _TOOL_DEFS[2]},
    "bash": {"fn": bash, "schema": _TOOL_DEFS[3]},
}
