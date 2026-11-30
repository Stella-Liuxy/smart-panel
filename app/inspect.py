"""验收命令：
  python -m app.inspect skills  --out skill_report.json
  python -m app.inspect custom --out custom_report.json

所有数字由程序打印，手写不算分。
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from agent.skills import (
    catalog_text,
    estimate_tokens,
    load_catalog,
    load_skill_body,
    match_skill,
)

# 触发试验：查询 -> 期望命中的技能（None 表示不该触发）
TRIALS = [
    ("帮我跑一下测试", "run-tests"),
    ("测一下看看", "run-tests"),
    ("为什么挂了", "run-tests"),
    ("把这段 diff 审一遍", "review-diff"),
    ("帮我 review 一下这个改动", "review-diff"),
    ("抓一下这个 issue", "fetch-issue"),
    ("今天天气怎么样", None),
    ("帮我写一首诗", None),
]

# 用于 reviewer 演示的一份带问题的 diff
SAMPLE_DIFF = """diff --git a/stats.py b/stats.py
--- a/stats.py
+++ b/stats.py
@@
+import os
+
 def mean(nums):
     if not nums:
         return 0
+    print("debug mean")
+    # TODO: 处理浮点精度
+    try:
+        return sum(nums) / len(nums)
+    except Exception:
+        pass
"""


def build_skills_report() -> dict:
    catalog = load_catalog()
    skills = [
        {"name": s["name"], "has_scripts": s["has_scripts"], "uses_mcp": s["uses_mcp"]}
        for s in catalog
    ]

    cat_text = catalog_text(catalog)
    catalog_tokens = estimate_tokens(cat_text)
    full_tokens = sum(estimate_tokens(load_skill_body(s["name"])) for s in catalog)
    disclosure_ratio = round(full_tokens / catalog_tokens, 1) if catalog_tokens else 0.0

    trials = []
    false_positive = 0
    for query, expected in TRIALS:
        hit = match_skill(query, catalog)
        trials.append({"query": query, "expected": expected, "hit": hit, "ok": hit == expected})
        if expected is None and hit is not None:
            false_positive += 1

    return {
        "skills": skills,
        "catalog_tokens": catalog_tokens,
        "full_tokens": full_tokens,
        "disclosure_ratio": disclosure_ratio,
        "trials": trials,
        "false_positive": false_positive,
    }


def _autotest_demo() -> dict:
    """脚本化演示：写错→红→改对→绿，反复两次，收集红转绿指标。"""
    import shutil

    from agent.hooks import WORKSPACE, HookStats, post_tool_hook

    stats = HookStats()
    demo_py = WORKSPACE / "_hook_demo.py"
    demo_test = WORKSPACE / "_hook_demo_test.py"
    demo_test.write_text("from _hook_demo import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n", encoding="utf-8")

    def step(code: str, tool: str) -> None:
        # 清掉 __pycache__，避免 Windows 上 .pyc 按 mtime+size 命中旧版本
        shutil.rmtree(WORKSPACE / "__pycache__", ignore_errors=True)
        demo_py.write_text(code, encoding="utf-8")
        post_tool_hook(tool, stats, scope="_hook_demo_test.py")

    try:
        step("def add(a, b):\n    return 0\n", "write")           # 红
        step("def add(a, b):\n    return a + b\n", "edit")         # 绿（红转绿）
        step("def add(a, b):\n    return a - b - 100\n", "write")  # 红
        step("def add(a, b):\n    return a + b\n", "edit")         # 绿（红转绿）
    finally:
        demo_py.unlink(missing_ok=True)
        demo_test.unlink(missing_ok=True)
        shutil.rmtree(WORKSPACE / "__pycache__", ignore_errors=True)

    return {
        "runs": stats.runs,
        "red": stats.red,
        "green": stats.green,
        "red_to_green": stats.red_to_green,
        "injected_lines": stats.injected_lines,
    }


def build_custom_report() -> dict:
    from agent.agents_md import load_agents_md
    from agent.hooks import pre_tool_hook
    from agent.reviewer import run_reviewer

    # 1. AGENTS.md
    a = load_agents_md()
    agents_md = {"found": a["found"], "bytes": a["bytes"], "layers": a["layers"]}

    # 2. 拒绝拦截（PreToolUse）
    denied = []
    for tool, args in [
        ("write", {"path": ".env", "content": "SECRET=xxx"}),
        ("bash", {"command": "rm -rf build/"}),
        ("bash", {"command": "git push --force origin main"}),
    ]:
        allowed, reason = pre_tool_hook(tool, args)
        if not allowed:
            entry = {"tool": tool, "reason": reason}
            if "path" in args:
                entry["path"] = args["path"]
            if "command" in args:
                entry["command"] = args["command"]
            denied.append(entry)

    # 3. 自动测试（PostToolUse）
    autotest = _autotest_demo()

    # 4. reviewer 子 agent
    r1 = run_reviewer(SAMPLE_DIFF)
    r2 = run_reviewer("diff --git a/README.md b/README.md\n+补充使用说明\n")
    reviewer = {
        "runs": 2,
        "issues_found": r1["issues_found"] + r2["issues_found"],
        "main_context_delta": r1["main_context_delta"],
        "subagent_tokens": r1["subagent_tokens"] + r2["subagent_tokens"],
    }

    return {
        "agents_md": agents_md,
        "denied": denied,
        "autotest": autotest,
        "reviewer": reviewer,
    }


def _resume_demo() -> tuple[int, bool]:
    """演示崩溃续跑：跑 3 步后"崩溃"，resume 从第 4 步继续，且不重复前 3 步。"""
    import threading

    from agent.daemon import clear_checkpoint, load_checkpoint
    from agent.loop import Agent
    from agent.tools import TOOLS

    class SeqMock:
        def reply(self, messages, tool_schemas):
            done = sum(1 for m in messages if m.get("role") == "tool")
            if done >= 6:
                return {"content": f"完成 {done} 步", "tool_calls": []}
            return {"content": None, "tool_calls": [{"id": f"c{done}", "name": "bash", "arguments": {"command": f"echo step{done + 1}"}}]}

    task_id = "daemon_demo"
    clear_checkpoint(task_id)

    stop = threading.Event()
    count = {"n": 0}

    def on_ev(e):
        if e["type"] == "tool_result":
            count["n"] += 1
            if count["n"] >= 3:
                stop.set()  # 第 3 步完成后模拟崩溃

    Agent(SeqMock(), TOOLS, max_steps=8).run("长任务", on_event=on_ev, stop_event=stop, task_id=task_id)

    ck = load_checkpoint(task_id)
    saved_step = ck["step"] if ck else 0

    resume_events = []
    Agent(SeqMock(), TOOLS, max_steps=8).run("长任务", on_event=resume_events.append, task_id=task_id, resume=True)

    resume_from = saved_step + 1
    new_tool_calls = sum(1 for e in resume_events if e["type"] == "tool_result")
    idempotent = new_tool_calls == (6 - saved_step)  # 只补了剩余步数，没重复已完成的
    clear_checkpoint(task_id)
    return resume_from, idempotent


def _trigger_demo() -> int:
    """演示定时触发：推进模拟时钟，统计到点触发的次数。"""
    from agent.daemon import Scheduler, load_routines

    sched = Scheduler(load_routines())
    fired = 0
    for now in (0, 3600):
        fired += len(sched.tick(now))
    return fired


def build_daemon_report() -> dict:
    resume_from_step, idempotent = _resume_demo()
    return {
        "triggers_fired": _trigger_demo(),
        "resume_from_step": resume_from_step,
        "idempotent": idempotent,
    }


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.inspect")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_skills = sub.add_parser("skills", help="生成 skill_report.json")
    p_skills.add_argument("--out", default="skill_report.json")

    p_custom = sub.add_parser("custom", help="生成 custom_report.json")
    p_custom.add_argument("--out", default="custom_report.json")

    p_daemon = sub.add_parser("daemon", help="生成 daemon_report.json")
    p_daemon.add_argument("--out", default="daemon_report.json")

    p_review = sub.add_parser("review", help="生成 review_report.json")
    p_review.add_argument("--out", default="review_report.json")

    p_readiness = sub.add_parser("readiness", help="生成 readiness_report.json")
    p_readiness.add_argument("--out", default="readiness_report.json")

    p_parallel = sub.add_parser("parallel", help="生成 parallel_report.json")
    p_parallel.add_argument("--out", default="parallel_report.json")

    args = parser.parse_args()

    if args.cmd == "skills":
        report = build_skills_report()
    elif args.cmd == "custom":
        report = build_custom_report()
    elif args.cmd == "daemon":
        report = build_daemon_report()
    elif args.cmd == "review":
        from agent.review_engine import build_review_report

        report = build_review_report()
    elif args.cmd == "readiness":
        from agent.readiness import build_readiness_report

        report = build_readiness_report()
    elif args.cmd == "parallel":
        from agent.parallel import build_parallel_report

        report = build_parallel_report()
    else:
        parser.error("未知子命令")

    out = Path(args.out)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\n已写入 {out.resolve()}")


if __name__ == "__main__":
    main()
