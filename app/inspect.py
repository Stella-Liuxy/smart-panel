"""技能系统验收命令：python -m app.inspect skills --out skill_report.json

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


def main() -> None:
    parser = argparse.ArgumentParser(prog="app.inspect")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_skills = sub.add_parser("skills", help="生成 skill_report.json")
    p_skills.add_argument("--out", default="skill_report.json")
    args = parser.parse_args()

    if args.cmd == "skills":
        report = build_skills_report()
        out = Path(args.out)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print(f"\n已写入 {out.resolve()}")


if __name__ == "__main__":
    main()
