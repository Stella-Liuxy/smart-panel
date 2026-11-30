#!/usr/bin/env python
"""收集工作区最近的代码改动（供 review-diff 技能调用）。"""

import os
import subprocess


def main() -> None:
    try:
        r = subprocess.run(["git", "diff", "--stat"], capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            print(r.stdout.strip() or "(没有未提交的改动)")
            return
    except Exception:
        pass
    # 不是 git 仓库时，退化为列出当前目录的源码文件，便于人工审查
    files = sorted(f for f in os.listdir(".") if f.endswith((".py", ".md")))
    if files:
        print("(当前目录不是 git 仓库) 现有文件：\n" + "\n".join("  " + f for f in files))
    else:
        print("(当前目录不是 git 仓库，且没有 .py/.md 文件)")


if __name__ == "__main__":
    main()
