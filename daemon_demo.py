"""手动演示崩溃续跑。

用法：
  python daemon_demo.py run demo       # 跑一个 6 步长任务（每步 sleep 1 秒）
  （等它跑到第 3 步左右，另开终端 taskkill /F /PID <pid> 杀掉它）
  python daemon_demo.py resume demo    # 从断点续跑，而不是从第 1 步重来
"""

import sys

from agent.daemon import clear_checkpoint, load_checkpoint
from agent.loop import Agent
from agent.tools import TOOLS


class LongTaskMock:
    """一个 6 步的长任务 mock，每一步都是幂等的（echo + sleep，方便中途杀掉）。"""

    def reply(self, messages, tool_schemas):
        done = sum(1 for m in messages if m.get("role") == "tool")
        if done >= 6:
            return {"content": f"长任务完成，共 {done} 步", "tool_calls": []}
        return {
            "content": None,
            "tool_calls": [{"id": f"c{done}", "name": "bash", "arguments": {"command": f"echo 第{done + 1}步 && sleep 1"}}],
        }


def _emit(e: dict) -> None:
    if e["type"] == "step":
        print(f"  step {e['step']}")
    elif e["type"] == "resume":
        print(f"  ▶ 从第 {e['from_step']} 步继续")
    elif e["type"] == "final":
        print(f"  结果: {e['content'][:60]}")
    elif e["type"] == "interrupted":
        print("  (被中断)")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    task_id = sys.argv[2] if len(sys.argv) > 2 else "demo"
    agent = Agent(LongTaskMock(), TOOLS, max_steps=8)

    if cmd == "run":
        clear_checkpoint(task_id)
        print(f"开始长任务 {task_id}（6 步，每步约 1 秒，可中途 kill -9）")
        agent.run("长任务", on_event=_emit, task_id=task_id)
    elif cmd == "resume":
        ck = load_checkpoint(task_id)
        if not ck:
            print(f"没有 {task_id} 的 checkpoint，先 run 一次")
            return
        print(f"恢复 {task_id}（上次存到第 {ck['step']} 步）")
        agent.run("长任务", on_event=_emit, task_id=task_id, resume=True)
    else:
        print("用法: python daemon_demo.py run|resume [task_id]")


if __name__ == "__main__":
    main()
