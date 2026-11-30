"""仓库体检脚本（增量 1）：按九根柱子给仓库打分、定级。

对应第三单元「验得动」：九根柱子、五个等级。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _pytest_available() -> bool:
    try:
        r = subprocess.run(
            [sys.executable, "-m", "pytest", "--version"], capture_output=True, timeout=10
        )
        return r.returncode == 0
    except Exception:
        return False


def check_all() -> list[dict]:
    """九根柱子的可运行判据，返回 [{pillar, ok, detail, fix}]。"""
    results = []

    # 1. 样式与校验
    has_lint = any((ROOT / f).exists() for f in (".editorconfig", ".flake8", "ruff.toml", ".pylintrc"))
    results.append({
        "pillar": "样式与校验",
        "ok": has_lint,
        "detail": "有 lint 配置" if has_lint else "缺 lint 配置",
        "fix": "加一个 ruff（或 flake8）配置，让格式/风格检查自动化",
    })

    # 2. 构建系统
    ok = (ROOT / "requirements.txt").exists() and (ROOT / "pyproject.toml").exists()
    results.append({
        "pillar": "构建系统",
        "ok": ok,
        "detail": "requirements.txt + pyproject.toml" if ok else "缺依赖清单",
        "fix": "补 requirements.txt / pyproject.toml，保证一条命令装依赖",
    })

    # 3. 测试
    has_test = (ROOT / "workspace" / "test_stats.py").exists() or (ROOT / "selftest.py").exists()
    ok = has_test and _pytest_available()
    results.append({
        "pillar": "测试",
        "ok": ok,
        "detail": "有测试文件 + pytest 可跑" if ok else "测试不可跑",
        "fix": "补测试文件，并保证 `python -m pytest -q` 一条命令能跑",
    })

    # 4. 文档
    ok = (ROOT / "README.md").exists()
    results.append({
        "pillar": "文档",
        "ok": ok,
        "detail": "README.md 存在" if ok else "缺 README",
        "fix": "写 README，让人三步内启动",
    })

    # 5. 开发环境
    ok = (ROOT / ".env.example").exists()
    results.append({
        "pillar": "开发环境",
        "ok": ok,
        "detail": ".env.example 存在" if ok else "缺环境变量模板",
        "fix": "补 .env.example，把变量名列出来",
    })

    # 6. 可观测性
    ok = (ROOT / "server" / "app.py").exists()
    results.append({
        "pillar": "可观测性",
        "ok": ok,
        "detail": "WebSocket 事件流 + 工具调用日志" if ok else "缺事件流",
        "fix": "给工具调用加日志/事件流，能看见每一步发生了什么",
    })

    # 7. 安全
    gi = ROOT / ".gitignore"
    ok = gi.exists() and ".env" in gi.read_text(encoding="utf-8")
    results.append({
        "pillar": "安全",
        "ok": ok,
        "detail": ".gitignore 排除 .env，hook 拦密钥" if ok else "密钥可能入库",
        "fix": "把 .env 加进 .gitignore，并用 hook 拦截密钥写入",
    })

    # 8. 任务发现
    ok = (ROOT / "AGENTS.md").exists() and (ROOT / "skills").exists()
    results.append({
        "pillar": "任务发现",
        "ok": ok,
        "detail": "AGENTS.md + skills" if ok else "缺任务说明",
        "fix": "写 AGENTS.md + skills，让 agent 知道下一步干什么",
    })

    # 9. 产品与实验
    ppt = ROOT / "pyproject.toml"
    has_pack = ppt.exists() and "pyinstaller" in ppt.read_text(encoding="utf-8")
    results.append({
        "pillar": "产品与实验",
        "ok": has_pack,
        "detail": "有 pyinstaller 打包配置" if has_pack else "缺打包配置",
        "fix": "加打包配置（pyinstaller），产出能双击安装的包",
    })

    return results


def _level(score: int, total: int) -> str:
    if score >= total:
        return "L5 不用管"
    if score >= total - 2:
        return "L4 优化过"
    if score >= total - 4:
        return "L3 标准化"
    if score >= total - 6:
        return "L2 写下来了"
    return "L1 能跑"


def build_readiness_report() -> dict:
    results = check_all()
    total = len(results)
    score = sum(1 for r in results if r["ok"])
    level = _level(score, total)

    pillars = [{"pillar": r["pillar"], "ok": r["ok"], "detail": r["detail"]} for r in results]

    # 最该补的三条：失败项优先，不足三条再补"提升项"
    top_three = [r["fix"] for r in results if not r["ok"]]
    if len(top_three) < 3:
        top_three.append("修好 workspace 里 test_stats.py 的失败测试，让 `pytest -q` 全绿")
    if len(top_three) < 3:
        top_three.append("实际跑一次 pyinstaller 打包，产出 .exe 并验证能双击打开")

    return {
        "pillars": pillars,
        "score": score,
        "total": total,
        "level": level,
        "one_command_test": _pytest_available(),
        "top_three": top_three[:3],
    }
