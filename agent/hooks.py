"""Hooks：在工具调用前后执行的硬约束代码（不是提示词里的建议）。

- PreToolUse：拦密钥入库、拦危险命令（拒绝必须给替代方案）。
- PostToolUse：write/edit 之后自动跑测试，只回注失败摘要。
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from agent.paths import data_dir

WORKSPACE = data_dir() / "workspace"


class HookStats:
    """记录 hook 运行指标，供 inspect 命令生成报告。"""

    def __init__(self):
        self.runs = 0
        self.red = 0
        self.green = 0
        self.red_to_green = 0
        self.injected_lines = 0
        self.denied: list = []
        self._last_red = False

    def record_test(self, ok: bool, injected: int) -> None:
        self.runs += 1
        if ok:
            self.green += 1
            if self._last_red:
                self.red_to_green += 1
            self._last_red = False
        else:
            self.red += 1
            self._last_red = True
        self.injected_lines += injected

    def record_denied(self, tool: str, reason: str, **kwargs) -> None:
        entry = {"tool": tool, "reason": reason}
        entry.update(kwargs)
        self.denied.append(entry)

    def denied_report(self) -> list:
        return [
            {"tool": e["tool"], "path": e.get("path"), "command": e.get("command"), "reason": e["reason"]}
            for e in self.denied
        ]


def pre_tool_hook(name: str, arguments: dict) -> tuple[bool, str | None]:
    """工具调用前检查，返回 (是否放行, 拒绝原因)。"""
    if name in ("write", "edit"):
        path = str(arguments.get("path", ""))
        if path.endswith((".env", ".pem", ".key")):
            return False, "密钥不入库，用环境变量"
    if name == "bash":
        cmd = str(arguments.get("command", ""))
        if "rm -rf" in cmd:
            return False, "用 git clean -nd 先看会删什么，不要直接 rm -rf"
        if "git push --force" in cmd or "git push -f" in cmd:
            return False, "不要强推，用 git revert 回退后再正常 push"
        if "git reset --hard" in cmd:
            return False, "不要硬重置，用 git revert 或 git restore 回退"
    return True, None


def _run_pytest(scope: str | None = None) -> tuple[int, str]:
    """在 workspace 跑一次测试，返回 (exit_code, 输出)。"""
    cmd = "python -m pytest -q" + (f" {scope}" if scope else "")
    env = os.environ.copy()
    env["PATH"] = str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", "")
    try:
        r = subprocess.run(
            cmd, shell=True, cwd=str(WORKSPACE), capture_output=True, text=True, timeout=60, env=env
        )
        return r.returncode, (r.stdout or "") + "\n" + (r.stderr or "")
    except Exception as e:
        return 1, f"测试运行出错：{e}"


def _summarize_failure(out: str) -> str:
    """从 pytest 输出提取失败摘要（哪个用例/期望/实际，最多 3 行）。"""
    lines = []
    for line in out.splitlines():
        s = line.strip()
        if s and any(k in s for k in ("FAILED", "AssertionError", "Failed:", "DID NOT RAISE", "assert")):
            lines.append(s)
    if not lines:
        for line in out.splitlines():
            if "failed" in line.lower() or "passed" in line.lower():
                lines.append(line.strip())
    return "\n".join(lines[:3]) if lines else "(有失败，未解析到摘要)"


def post_tool_hook(name: str, stats: HookStats, scope: str | None = None) -> str | None:
    """write/edit 之后自动跑测试，返回失败摘要（回注上下文），全绿返回 None。"""
    if name not in ("write", "edit"):
        return None
    code, out = _run_pytest(scope)
    ok = code == 0
    if ok:
        stats.record_test(True, 0)
        return None
    summary = _summarize_failure(out)
    injected = len(summary.splitlines())
    stats.record_test(False, injected)
    return "⚠ 自动测试失败摘要：\n" + summary
