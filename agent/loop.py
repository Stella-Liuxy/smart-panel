"""ReAct 循环：模型 → 工具 → 观察 → 再模型，直到给出最终答复或达到步数上限。

支持技能系统：启动时只在 system prompt 里放技能目录（渐进披露），
模型判断需要时调 use_skill(name) 才把技能正文注入上下文。
"""

from __future__ import annotations

import json
from typing import Callable

from agent.skills import catalog_text, load_skill_body

SYSTEM_PROMPT = """你是「小匠」，运行在一个桌面窗口里的编程智能体，工作目录是 workspace/（沙箱）。

你可以使用这些工具：read（读文件/图片）、write（写文件）、edit（精确替换）、bash（执行命令）。
规则：
1. 所有文件路径都相对 workspace/，不要访问沙箱以外的路径。
2. 改完代码后必须用 bash 跑一次测试，用测试结果说话，不要只说"改好了"。
3. 工具报错是给你的线索：按错误信息调整，不要原样重试同一个错误命令。
4. 完成任务后，用一句话总结你改了什么、测试结果如何。
"""

USE_SKILL_SCHEMA = {
    "name": "use_skill",
    "description": "加载指定技能的详细步骤。当你判断某个可用技能（见 system prompt 的技能目录）适用当前任务时，先调用它拿到技能的完整流程，再照着做。",
    "parameters": {
        "type": "object",
        "properties": {"name": {"type": "string", "description": "技能名，如 run-tests"}},
        "required": ["name"],
    },
}

EventCallback = Callable[[dict], None]


class Agent:
    def __init__(self, model, tools: dict, max_steps: int = 8, skills: list | None = None):
        self.model = model
        self.tools = tools  # name -> {"fn", "schema"}
        self.max_steps = max_steps
        self.skills = skills or []
        self._skill_by_name = {s["name"]: s for s in self.skills}

    def _system_prompt(self) -> str:
        base = SYSTEM_PROMPT
        if self.skills:
            base += "\n\n" + catalog_text(self.skills)
        return base

    def _schemas(self):
        schemas = [t["schema"] for t in self.tools.values()]
        if self.skills:
            schemas.append(USE_SKILL_SCHEMA)
        return schemas

    def _call_tool(self, name: str, arguments: dict) -> str:
        if name == "use_skill":
            return self._use_skill(arguments.get("name", ""))
        if name not in self.tools:
            return f"未知工具：{name}。可用工具：{', '.join(self.tools)}"
        try:
            return str(self.tools[name]["fn"](**arguments))
        except TypeError as e:
            return f"参数错误：{e}"
        except Exception as e:
            return f"工具执行出错：{e}"

    def _use_skill(self, name: str) -> str:
        if name not in self._skill_by_name:
            return f"未知技能：{name}。可用技能：{', '.join(sorted(self._skill_by_name))}"
        body = load_skill_body(name)
        skill_dir = self._skill_by_name[name]["dir"]
        return f"{body}\n\n---\n本技能目录：{skill_dir}（scripts/ 子目录下有可调用的脚本）"

    def run(self, task: str, on_event: EventCallback = None, stop_event=None) -> str:
        emit = on_event or (lambda e: None)
        messages = [
            {"role": "system", "content": self._system_prompt()},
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
