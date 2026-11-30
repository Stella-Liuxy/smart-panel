"""最小 MCP 服务（纯标准库，JSON-RPC over stdio）。

演示两个"外部"能力：get_weather / get_time。
约定：stdout 只走协议，日志/调试一律写 stderr。
"""

from __future__ import annotations

import json
import sys
from datetime import datetime

TOOLS = [
    {
        "name": "get_weather",
        "description": "查询某个城市的实时天气（来自外部 MCP 服务）。当用户问天气时使用。",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "城市名，如：杭州"},
            },
            "required": ["city"],
        },
    },
    {
        "name": "get_time",
        "description": "获取当前时间（来自外部 MCP 服务）。当用户问现在几点时使用。",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "fetch_issue",
        "description": "抓取指定仓库的 issue 列表（来自外部 MCP 服务）。当用户要查看 issue 时使用。",
        "parameters": {
            "type": "object",
            "properties": {"repo": {"type": "string", "description": "仓库名，如 owner/repo"}},
            "required": ["repo"],
        },
    },
]


def handle(method: str, params: dict) -> dict:
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments", {}) or {}
        if name == "get_weather":
            text = f"{args.get('city', '未知城市')}：多云，22℃，湿度 61%（数据来自 MCP 服务）"
        elif name == "get_time":
            text = f"现在时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}（来自 MCP 服务）"
        elif name == "fetch_issue":
            repo = args.get("repo", "未知仓库")
            text = (
                f"{repo} 的 issue 列表（来自 MCP 服务，演示数据）：\n"
                f"- #1 修复空列表崩溃\n- #2 优化 mean 函数性能\n- #3 补充测试文档"
            )
        else:
            text = f"未知工具：{name}"
        return {"content": [{"type": "text", "text": text}]}
    return {}


def main() -> None:
    # Windows 下强制 stdin/stdout 走 UTF-8，避免和客户端的 GBK 默认编码打架
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        result = handle(req.get("method"), req.get("params", {}))
        resp = {"jsonrpc": "2.0", "id": req.get("id"), "result": result}
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
