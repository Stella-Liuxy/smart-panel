"""常驻能力：崩溃续跑（checkpoint）+ 定时触发（routines）。

把 agent 循环从「关掉终端就死」变成「能被唤醒 / 能接着跑」。
"""

from __future__ import annotations

import json
from pathlib import Path

from agent.paths import data_dir, resource_dir

CHECKPOINT_DIR = data_dir() / ".checkpoints"
ROUTINES_FILE = resource_dir() / "routines.yaml"


# ---- 崩溃续跑：checkpoint ----

def save_checkpoint(task_id: str, data: dict) -> None:
    CHECKPOINT_DIR.mkdir(parents=True, exist_ok=True)
    (CHECKPOINT_DIR / f"{task_id}.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )


def load_checkpoint(task_id: str) -> dict | None:
    p = CHECKPOINT_DIR / f"{task_id}.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return None


def clear_checkpoint(task_id: str) -> None:
    (CHECKPOINT_DIR / f"{task_id}.json").unlink(missing_ok=True)


# ---- 定时触发：routines ----

def load_routines(path: Path | None = None) -> list[dict]:
    """解析 routines.yaml（结构简单，标准库手写解析，不引 PyYAML）。"""
    path = Path(path) if path else ROUTINES_FILE
    routines: list[dict] = []
    current: dict | None = None
    if not path.exists():
        return routines
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.split("#", 1)[0].strip()  # 去掉行内注释
        if s.startswith("- name:"):
            if current:
                routines.append(current)
            current = {"name": s.split(":", 1)[1].strip()}
        elif s.startswith("interval:") and current is not None:
            current["interval"] = int(s.split(":", 1)[1].strip())
        elif s.startswith("task:") and current is not None:
            current["task"] = s.split(":", 1)[1].strip().strip('"').strip("'")
    if current:
        routines.append(current)
    return routines


class Scheduler:
    """极简调度器：tick(now) 返回此刻该触发的 routines。"""

    def __init__(self, routines: list[dict]):
        self.routines = routines
        self._next = {r["name"]: 0 for r in routines}

    def tick(self, now: int) -> list[dict]:
        due = []
        for r in self.routines:
            if now >= self._next[r["name"]]:
                due.append(r)
                self._next[r["name"]] = now + r.get("interval", 3600)
        return due
