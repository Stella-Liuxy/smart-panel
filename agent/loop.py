"""ReAct 循环：模型 → 工具 → 观察 → 再模型，直到给出最终答复或达到步数上限。"""

from __future__ import annotations

import json
from typing import Callable

SYSTEM_PROMPT = """你是「小匠」，运行在一个桌面窗口里的编程智能体，工作目录是 workspace/（沙箱）。

你可以使用这些工具：read（读文件/图片）、write（写文件）、edit（精确替换）、bash（执行命令）。
规则：
1. 所有文件路径都相对 workspace/，不要访问沙箱以外的路径。
2. 改完代码后必须用 bash 跑一次测试，用测试结果说话，不要只说"改好了"。
3. 工具报错是给你的线索：按错误信息调整，不要原样重试同一个错误命令。
4. 完成任务后，用一句话总结你改了什么、测试结果如何。
"""

EventCallback = Callable[[dict], None]


class Agent:
    def __init__(self, model, tools: dict, max_steps: int = 8):
        self.model = model
        self.tools = tools  # name -> {"fn", "schema"}
        self.max_steps = max_steps

    def _schemas(self):
        return [t["schema"] for t in self.tools.values()]

    def _call_tool(self, name: str, arguments: dict) -> str:
        if name not in self.tools:
            return f"未知工具：{name}。可用工具：{', '.join(self.tools)}"
        try:
            return str(self.tools[name]["fn"](**arguments))
        except TypeError as e:
            return f"参数错误：{e}"
        except Exception as e:
            return f"工具执行出错：{e}"

    def run(self, task: str, on_event: EventCallback = None, stop_event=None) -> str:
        emit = on_event or (lambda e: None)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": task},
        ]

        for step in range(1, self.max_steps + 1):
            if stop_event is not None and stop_event.is_set():
                emit({"type": "interrupted", "message": "已中断"})
                return "已中断"

            emit({"type": "step", "step": step})
            reply = self.model.reply(messages, self._schemas())

            if not reply.get("tool_calls"):
                content = reply.get("content") or ""
                emit({"type": "final", "content": content})
                return content

            assistant_msg = {
                "role": "assistant",
                "content": reply.get("content"),
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(tc.get("arguments", {}), ensure_ascii=False),
                        },
                    }
                    for tc in reply["tool_calls"]
                ],
            }
            messages.append(assistant_msg)

            for tc in reply["tool_calls"]:
                name = tc["name"]
                args = tc.get("arguments", {})
                emit({"type": "tool_call", "name": name, "arguments": args})
                obs = self._call_tool(name, args)
                emit({"type": "tool_result", "name": name, "ok": not obs.startswith("工具执行出错"), "output": obs})
                messages.append({"role": "tool", "tool_call_id": tc["id"], "content": obs})

        msg = "达到步数上限，转人工。"
        emit({"type": "final", "content": msg, "truncated": True})
        return msg
