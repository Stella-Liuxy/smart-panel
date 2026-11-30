"""Reviewer 子 agent：只读工具 + 固定检查清单，只回最后一条消息。

主 agent 派它去审代码，它在一个隔离的上下文里跑，只把结论带回主上下文。
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from agent.paths import data_dir
from agent.skills import estimate_tokens

CHECKLIST = [
    "改到不该改的文件",
    "新增依赖",
    "except: pass",
    "测试没覆盖新分支",
    "调试残留（print/TODO）",
]


def review_diff(diff_text: str) -> tuple[list[str], str]:
    """对 diff 做确定性启发式检查，返回 (issues, summary)。"""
    issues = []
    if re.search(r"except[^:]*:\s*pass", diff_text):
        issues.append("发现 except: pass，吞掉了异常")
    if re.search(r"print\s*\(", diff_text):
        issues.append("发现调试残留 print(")
    if re.search(r"TODO|FIXME", diff_text):
        issues.append("发现 TODO/FIXME 残留")
    if re.search(r"^\+.*(import|from)\s+\w+", diff_text, re.MULTILINE):
        issues.append("可能有新增依赖，需确认")
    if re.search(r"^\+\s*def\s+", diff_text, re.MULTILINE) and not re.search(r"test", diff_text, re.IGNORECASE):
        issues.append("改了函数但没看到对应测试")
    summary = "\n".join(f"- {i}" for i in issues) if issues else "没发现明显问题"
    return issues, summary


def run_reviewer(diff_text: str) -> dict:
    """模拟一个隔离上下文的子 agent 评审，只回传最终结论。

    返回 {issues_found, main_context_delta, subagent_tokens, summary}。
    """
    # 子 agent 内部上下文：diff + 检查清单 + 中间扫描过程
    subagent_ctx = diff_text + "\n\n检查清单：\n" + "\n".join(CHECKLIST)
    subagent_tokens = estimate_tokens(subagent_ctx)
    issues, summary = review_diff(diff_text)
    main_delta = estimate_tokens(summary)
    return {
        "issues_found": len(issues),
        "main_context_delta": main_delta,
        "subagent_tokens": subagent_tokens,
        "summary": summary,
    }


REVIEW_SCHEMA = {
    "name": "review",
    "description": "调用 reviewer 子 agent 审一遍 workspace 的代码，只返回审查结论。改完代码后用它自检。",
    "parameters": {"type": "object", "properties": {}},
}


def review_workspace() -> str:
    """扫描 workspace 的代码（优先 git diff），返回审查结论。供主 agent 的 review 工具调用。"""
    ws = data_dir() / "workspace"
    diff = ""
    try:
        r = subprocess.run("git diff", shell=True, cwd=str(ws), capture_output=True, text=True, timeout=10)
        diff = r.stdout or ""
    except Exception:
        pass
    if not diff:
        parts = []
        for f in sorted(ws.glob("*.py")):
            parts.append(f"diff --git a/{f.name} b/{f.name}\n" + f.read_text(encoding="utf-8"))
        diff = "\n".join(parts)
    _, summary = review_diff(diff)
    return summary
