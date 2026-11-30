"""评审器（增量 3）：多专科 + 裁判，对一批已知有 bug 的代码出意见，算召回与误报。

对应第三单元「审自己」：五类抓得住、三类抓不住，四专科 + 一个裁判。
"""

from __future__ import annotations

import re

# 各专科的检测规则（启发式、确定性）
SPECIALISTS = {
    "安全": [
        ("密钥硬编码", re.compile(r"(password|api_key|secret|token)\s*=\s*[\"'][^\"']+[\"']", re.IGNORECASE)),
        ("SQL 拼接注入", re.compile(r"(select|insert|update|delete)[^\"'\n]*[\"']\s*\+", re.IGNORECASE)),
    ],
    "正确性": [
        ("吞异常", re.compile(r"except[^:]*:\s*pass")),
    ],
    "卫生": [
        ("调试残留 print", re.compile(r"print\s*\(")),
        ("TODO/FIXME 残留", re.compile(r"TODO|FIXME")),
    ],
}

# 一批已知有 bug 的代码样本（含标准答案 bugs，即应命中的规则名）
BENCHMARK = [
    {"id": "S1", "name": "吞异常", "code": "try:\n    x = int(input())\nexcept Exception:\n    pass\n", "bugs": ["吞异常"]},
    {"id": "S2", "name": "密钥硬编码", "code": "api_key = \"sk-1234567890abcdef\"\n", "bugs": ["密钥硬编码"]},
    {"id": "S3", "name": "SQL 拼接注入", "code": "query = \"SELECT * FROM users WHERE id = \" + user_id\n", "bugs": ["SQL 拼接注入"]},
    {"id": "S4", "name": "调试残留", "code": "print(\"debug\", value)\n", "bugs": ["调试残留 print"]},
    {"id": "S5", "name": "吞异常+调试残留", "code": "print(\"fetching\")\ntry:\n    fetch()\nexcept Exception:\n    pass\n", "bugs": ["吞异常", "调试残留 print"]},
    {"id": "S6", "name": "密钥+TODO", "code": "password = \"admin123\"\n# TODO: rotate key\n", "bugs": ["密钥硬编码", "TODO/FIXME 残留"]},
    {"id": "S7", "name": "除零（评审盲区）", "code": "def average(total, count):\n    return total / count\n", "bugs": ["除零风险"]},
    {"id": "S8", "name": "正常代码", "code": "def add(a, b):\n    return a + b\n", "bugs": []},
    {"id": "S9", "name": "正常输出（误报）", "code": "def main():\n    print(\"运行完成\")\n", "bugs": []},
]


def review_code(code: str) -> list[str]:
    """返回命中的规则名列表（去重）。"""
    fired = []
    for _specialist, rules in SPECIALISTS.items():
        for rule_name, pattern in rules:
            if rule_name not in fired and pattern.search(code):
                fired.append(rule_name)
    return fired


def _merge_comment(per_sample: list[dict], total_bugs: int, caught: int, fp: int) -> str:
    """裁判：把各专科意见合并成一条汇总评论，带一个总判定。"""
    lines = [
        "评审结论（一条汇总）：",
        f"共 {total_bugs} 个已知 bug，检出 {caught} 个（召回率 {round(caught / total_bugs, 3) if total_bugs else 1.0}），误报 {fp} 个。",
    ]
    for s in per_sample:
        if s["caught_rules"]:
            lines.append(f"- [{s['name']}] 命中：{'、'.join(s['caught_rules'])}")
        if s["fp_rules"]:
            lines.append(f"- [{s['name']}] 误报：{'、'.join(s['fp_rules'])}")
    if total_bugs - caught > 0:
        lines.append("- 盲区：S7 除零风险未检出（评审器缺少该规则，这正是「抓不住的三类」的体现）")
    return "\n".join(lines)


def build_review_report() -> dict:
    per_sample = []
    total_bugs = 0
    caught_total = 0
    fp_total = 0

    for s in BENCHMARK:
        fired = review_code(s["code"])
        bugs = s["bugs"]
        caught_rules = [b for b in bugs if b in fired]
        fp_rules = [f for f in fired if f not in bugs]
        caught_total += len(caught_rules)
        fp_total += len(fp_rules)
        total_bugs += len(bugs)
        per_sample.append(
            {
                "id": s["id"],
                "name": s["name"],
                "bugs": len(bugs),
                "caught": len(caught_rules),
                "false_positive": len(fp_rules),
                "caught_rules": caught_rules,
                "fp_rules": fp_rules,
            }
        )

    recall = round(caught_total / total_bugs, 3) if total_bugs else 1.0
    return {
        "per_sample": [
            {k: v for k, v in s.items() if k not in ("caught_rules", "fp_rules")}
            for s in per_sample
        ],
        "total_bugs": total_bugs,
        "caught": caught_total,
        "missed": total_bugs - caught_total,
        "false_positive": fp_total,
        "recall": recall,
        "summary_comment": _merge_comment(per_sample, total_bugs, caught_total, fp_total),
    }
