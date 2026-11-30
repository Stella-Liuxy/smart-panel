"""最小 MCP 客户端（纯标准库，JSON-RPC over stdio）。

读取 mcp.json，为每个 server 起一个子进程，把它的工具挂到智能体的工具表里。
这样「查天气」这类外部能力会真正走 MCP 协议，而不是硬编码在本地。
"""

from __future__ import annotations

import json
import subprocess
import threading
from pathlib import Path


class MCPClient:
    def __init__(self, command: str, args: list, cwd: str = None):
        self.proc = subprocess.Popen(
            [command, *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            cwd=cwd,
        )
        self._lock = threading.Lock()
        self._id = 0

    def request(self, method: str, params: dict | None = None) -> dict:
        with self._lock:
            self._id += 1
            req = {"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or {}}
            self.proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("MCP server 无响应（可能已退出）")
            return json.loads(line)

    def list_tools(self) -> list:
        return self.request("tools/list")["result"]["tools"]

    def call_tool(self, name: str, arguments: dict) -> str:
        r = self.request("tools/call", {"name": name, "arguments": arguments})
        content = r.get("result", {}).get("content", [])
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict))

    def close(self) -> None:
        try:
            self.proc.terminate()
        except Exception:
            pass


def _make_fn(client: MCPClient, tname: str):
    def fn(**kwargs):
        return client.call_tool(tname, kwargs)

    return fn


def load_mcp_tools(mcp_json_path) -> dict:
    """读取 mcp.json，返回 {tool_name: {"fn", "schema", "client"}}。"""
    path = Path(mcp_json_path)
    if not path.exists():
        return {}
    root = str(path.parent)
    cfg = json.loads(path.read_text(encoding="utf-8"))
    tools: dict = {}
    for name, srv in cfg.get("mcpServers", {}).items():
        command = srv.get("command")
        args = srv.get("args", [])
        if not command:
            continue
        try:
            client = MCPClient(command, args, cwd=root)
            for schema in client.list_tools():
                tname = schema["name"]
                tools[tname] = {"fn": _make_fn(client, tname), "schema": schema, "client": client}
        except Exception:
            # 打包后可能没有 python，MCP 起不来就跳过，不影响主功能
            continue
    return tools
