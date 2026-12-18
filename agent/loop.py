"""ReAct 循环：模型 → 工具 → 观察 → 再模型，直到给出最终答复或达到步数上限。

支持：技能系统（渐进披露）、AGENTS.md 注入、hooks 硬约束。
"""

from __future__ import annotations

import json
from typing import Callable

from agent.daemon import clear_checkpoint, load_checkpoint, save_checkpoint
from agent.hooks import HookStats, post_tool_hook, pre_tool_hook
from agent.skills import catalog_text, load_skill_body

SYSTEM_PROMPT = """你是「小匠」，运行在一个桌面窗口里的编程智能体，工作目录是 workspace/（沙箱）。

你可以使用这些工具：read（读文件/图片）、write（写文件）、edit（精确替换）、bash（执行命令）。
规则：
1. 所有文件路径都相对 workspace/，不要访问沙箱以外的路径。
2. 改完代码后必须用 bash 跑一次测试，用测试结果说话，不要只说"改好了"。
3. 工具报错是给你的线索：按错误信息调整，不要原样重试同一个错误命令。
4. 完成任务后，用一句话总结你改了什么、测试结果如何。
5. 如果信息已经足够、任务已经完成，就直接给出最终回答，不要反复调用工具试探。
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
    def __init__(
        self,
        model,
        tools: dict,
        max_steps: int = 16,
        skills: list | None = None,
        agents_md: str | None = None,
        hooks: bool = False,
    ):
        self.model = model
        self.tools = tools  # name -> {"fn", "schema"}
        self.max_steps = max_steps
        self.skills = skills or []
        self._skill_by_name = {s["name"]: s for s in self.skills}
        self.agents_md = agents_md
        self.hooks_enabled = hooks
        self.hook_stats = HookStats() if hooks else None

    def _system_prompt(self) -> str:
        base = SYSTEM_PROMPT
        if self.agents_md:
            base += "\n\n## 仓库说明（AGENTS.md）\n" + self.agents_md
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

        # PreToolUse hook：硬约束，直接拒绝
        if self.hooks_enabled:
            allowed, reason = pre_tool_hook(name, arguments)
            if not allowed:
                self.hook_stats.record_denied(name, reason, **arguments)
                return f"已拒绝：{reason}"

        if name not in self.tools:
            return f"未知工具：{name}。可用工具：{', '.join(self.tools)}"
        try:
            obs = str(self.tools[name]["fn"](**arguments))
        except TypeError as e:
            obs = f"参数错误：{e}"
        except Exception as e:
            obs = f"工具执行出错：{e}"

        # PostToolUse hook：write/edit 之后自动跑测试，回注失败摘要
        if self.hooks_enabled and name in ("write", "edit"):
            summary = post_tool_hook(name, self.hook_stats)
            if summary:
                obs += "\n\n" + summary

        return obs

    def _use_skill(self, name: str) -> str:
        if name not in self._skill_by_name:
            return f"未知技能：{name}。可用技能：{', '.join(sorted(self._skill_by_name))}"
        body = load_skill_body(name)
        skill_dir = self._skill_by_name[name]["dir"]
        return f"{body}\n\n---\n本技能目录：{skill_dir}（scripts/ 子目录下有可调用的脚本）"

    def run(self, task: str, on_event: EventCallback = None, stop_event=None, task_id: str | None = None, resume: bool = False) -> str:
        emit = on_event or (lambda e: None)
        messages = [
            {"role": "system", "content": self._system_prompt()},
            {"role": "user", "content": task},
        ]
        start_step = 1

        if task_id and resume:
            ck = load_checkpoint(task_id)
            if ck and ck.get("task") == task:
                messages = ck["messages"]
                start_step = ck["step"] + 1
                emit({"type": "resume", "from_step": start_step})

        for step in range(start_step, self.max_steps + 1):
            if stop_event is not None and stop_event.is_set():
                emit({"type": "interrupted", "message": "已中断"})
                return "已中断"

            emit({"type": "step", "step": step})
            reply = self.model.reply(messages, self._schemas())

            if not reply.get("tool_calls"):
                content = reply.get("content") or ""
                emit({"type": "final", "content": content})
                if task_id:
                    clear_checkpoint(task_id)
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

            if task_id:
                save_checkpoint(task_id, {"task": task, "step": step, "messages": messages})

        msg = "达到步数上限，转人工。"
        emit({"type": "final", "content": msg, "truncated": True})
        if task_id:
            clear_checkpoint(task_id)
        return msg
