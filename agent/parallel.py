"""并行（增量 2）：用 git worktree 开两个工位，同时改两件不相干的事，再合回来。

对应第三单元「派出去」：切得开才并行，碰得上就串行。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = ROOT / ".parallel_demo"
GIT = shutil.which("git") or "C:\\Program Files\\Git\\cmd\\git.exe"


def _git(cwd, *args):
    return subprocess.run([GIT, *args], cwd=str(cwd), capture_output=True, text=True, timeout=60)


def _worker(worktree, branch, filename, funcname, retval, result):
    """模拟一个 agent 在自己的工位里改一个不相干文件。"""
    start = time.time()
    time.sleep(0.8)  # 模拟真实工作耗时
    code = f"def {funcname}():\n    return {retval!r}\n"
    (worktree / filename).write_text(code, encoding="utf-8")
    _git(worktree, "add", filename)
    _git(worktree, "commit", "-q", "-m", f"{branch}: add {filename}")
    result["elapsed"] = round(time.time() - start, 3)
    result["branch"] = branch
    result["changed"] = [filename]


def build_parallel_report() -> dict:
    # 1. 准备一个干净的 git 仓库 + 两个 worktree
    if DEMO_DIR.exists():
        shutil.rmtree(DEMO_DIR)
    DEMO_DIR.mkdir(parents=True)
    _git(DEMO_DIR, "init", "-q", "-b", "main")
    (DEMO_DIR / "README.md").write_text("# 并行演示\n", encoding="utf-8")
    _git(DEMO_DIR, "add", ".")
    _git(DEMO_DIR, "commit", "-q", "-m", "init")

    wt_a = DEMO_DIR / "wt-a"
    wt_b = DEMO_DIR / "wt-b"
    _git(DEMO_DIR, "worktree", "add", "-q", "-b", "feat/a", str(wt_a))
    _git(DEMO_DIR, "worktree", "add", "-q", "-b", "feat/b", str(wt_b))

    # 2. 两个 agent 并行改不相干文件
    res_a, res_b = {}, {}
    wall_start = time.time()
    t1 = threading.Thread(target=_worker, args=(wt_a, "feat/a", "a.py", "func_a", "A", res_a))
    t2 = threading.Thread(target=_worker, args=(wt_b, "feat/b", "b.py", "func_b", "B", res_b))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    wall_time = round(time.time() - wall_start, 3)

    # 3. 合回 main
    merged = (
        _git(DEMO_DIR, "merge", "feat/a").returncode == 0
        and _git(DEMO_DIR, "merge", "feat/b").returncode == 0
    )

    # 4. 冲突检测
    status = _git(DEMO_DIR, "status", "--short").stdout
    conflict_files = [ln.split()[-1] for ln in status.splitlines() if ln[:2] in ("UU", "AA", "DD", "AU", "UA")]

    # 5. 合并后跑测试：两个文件都要能 import 且返回正确
    tests_pass = False
    if merged and not conflict_files:
        try:
            r = subprocess.run(
                [sys.executable, "-c",
                 "import sys; sys.path.insert(0,'.'); import a, b; assert a.func_a()=='A' and b.func_b()=='B'; print('OK')"],
                cwd=str(DEMO_DIR), capture_output=True, text=True, timeout=30,
            )
            tests_pass = r.returncode == 0
        except Exception:
            tests_pass = False

    # 6. 清理 worktree 和分支
    _git(DEMO_DIR, "worktree", "remove", "--force", str(wt_a))
    _git(DEMO_DIR, "worktree", "remove", "--force", str(wt_b))
    _git(DEMO_DIR, "branch", "-D", "feat/a")
    _git(DEMO_DIR, "branch", "-D", "feat/b")
    shutil.rmtree(DEMO_DIR, ignore_errors=True)

    if conflict_files:
        conflict_reason = f"冲突：{conflict_files}（两个分支改了同一个文件，后合并的要重做）"
    else:
        conflict_reason = (
            f"无冲突：feat/a 只改 {res_a.get('changed')}，feat/b 只改 {res_b.get('changed')}，"
            "两个分支在文件层面互不相碰，所以能并行（切得开才并行）"
        )

    return {
        "branches": [
            {"branch": res_a["branch"], "elapsed": res_a["elapsed"], "changed": res_a["changed"]},
            {"branch": res_b["branch"], "elapsed": res_b["elapsed"], "changed": res_b["changed"]},
        ],
        "parallel_wall_time": wall_time,
        "serial_estimate": round(res_a["elapsed"] + res_b["elapsed"], 3),
        "merged": merged,
        "conflict_files": conflict_files,
        "conflict_reason": conflict_reason,
        "tests_pass": tests_pass,
    }
