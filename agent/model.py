"""模型层：真实 OpenAI 兼容接口 + 稳定 Mock 兜底。

选择逻辑：读 .env 里的 MODEL_API_KEY，有 key 走真模型，没有走 Mock。
两者暴露同一个接口：reply(messages, tool_schemas) -> {"content", "tool_calls"}。
"""

from __future__ import annotations

import json
from pathlib import Path

from agent.paths import data_dir

_ROOT = data_dir()


def load_env() -> dict:
    """用标准库解析 .env（避免引入 python-dotenv 依赖）。"""
    env: dict = {}
    p = _ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env


class MockModel:
    """无 key 时的稳定 mock：按关键词决定第一个工具调用，收到工具结果后给最终答复。

    它不追求聪明，只保证「模型 → 工具 → 观察 → 最终答复」这条循环能端到端跑通，
    供开发阶段在没有 API key 的情况下验证整个链路。
    """

    def reply(self, messages, tool_schemas):
        names = {s["name"] for s in tool_schemas}
        has_tool_result = any(m.get("role") == "tool" for m in messages)

        if has_tool_result:
            last = next((m for m in reversed(messages) if m.get("role") == "tool"), None)
            summary = (last["content"][:200] if last else "")
            return {
                "content": f"（mock）我已拿到工具结果，任务处理完成。最后一条工具返回摘要：\n{summary}",
                "tool_calls": [],
            }

        user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                user = m.get("content") or ""
                break

        def call(tool_name, **args):
            return {"content": None, "tool_calls": [{"id": "mock-1", "name": tool_name, "arguments": args}]}

        has_skill = "use_skill" in names

        if "天气" in user and "get_weather" in names:
            return call("get_weather", city="杭州")
        if ("时间" in user or "几点" in user) and "get_time" in names:
            return call("get_time")
        if has_skill and any(k in user for k in ("测试", "test", "跑")):
            return call("use_skill", name="run-tests")
        if has_skill and ("diff" in user or "审" in user):
            return call("use_skill", name="review-diff")
        if has_skill and "issue" in user:
            return call("use_skill", name="fetch-issue")
        if any(k in user for k in ("测试", "test", "跑")) and "bash" in names:
            return call("bash", command="python -m pytest -q")
        if any(k in user for k in ("读", "看", "文件", "read")) and "read" in names:
            return call("read", path="README.md")
        if "列表" in user and "bash" in names:
            return call("bash", command="ls -la")
        return {
            "content": "（mock）收到任务，但当前 mock 不识别这个请求。接入真实模型后即可处理任意需求。",
            "tool_calls": [],
        }


class OpenAIModel:
    def __init__(self, base_url: str, api_key: str, model: str):
        from openai import OpenAI

        self.client = OpenAI(base_url=base_url, api_key=api_key)
        self.model = model

    def reply(self, messages, tool_schemas):
        tools = [{"type": "function", "function": s} for s in tool_schemas] or None
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools,
            tool_choice="auto" if tools else None,
            temperature=0.2,
        )
        msg = resp.choices[0].message
        tool_calls = []
        if getattr(msg, "tool_calls", None):
            for tc in msg.tool_calls:
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                tool_calls.append({"id": tc.id, "name": tc.function.name, "arguments": args})
        return {"content": msg.content, "tool_calls": tool_calls}


def build_model():
    env = load_env()
    base_url = env.get("MODEL_BASE_URL", "https://api.deepseek.com/v1")
    api_key = env.get("MODEL_API_KEY", "")
    model = env.get("MODEL_NAME", "deepseek-chat")
    if api_key:
        return OpenAIModel(base_url, api_key, model)
    return MockModel()
