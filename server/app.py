"""FastAPI 后端：把智能体循环暴露成事件流，独立于界面运行。

后端不依赖前端——关掉界面，用 curl / 浏览器打开 http://127.0.0.1:8000 也能看到事件流。
"""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse

from agent.agents_md import load_agents_md
from agent.loop import Agent
from agent.mcp import load_mcp_tools
from agent.model import build_model, load_env
from agent.paths import resource_dir
from agent.reviewer import REVIEW_SCHEMA, review_workspace
from agent.skills import load_catalog
from agent.tools import TOOLS, WORKSPACE, _resolve

ROOT = resource_dir()
UI = ROOT / "ui"
HOST = "127.0.0.1"
PORT = 8000

app = FastAPI(title="小匠 Craft")

_env = load_env()
_mcp_tools = load_mcp_tools(ROOT / "mcp.json") if _env.get("ENABLE_MCP", "1") == "1" else {}
_all_tools = {**TOOLS, **_mcp_tools}
if _env.get("ENABLE_REVIEWER", "1") == "1":
    _all_tools["review"] = {"fn": lambda **kw: review_workspace(), "schema": REVIEW_SCHEMA}
_skills = load_catalog() if _env.get("ENABLE_SKILLS", "1") == "1" else []
_agents_md = load_agents_md()["content"]
_hooks = _env.get("ENABLE_HOOKS", "1") == "1"
agent = Agent(build_model(), _all_tools, skills=_skills, agents_md=_agents_md, hooks=_hooks)


@app.get("/")
async def index():
    return FileResponse(UI / "index.html")


@app.get("/api/tree")
async def tree():
    """返回 workspace/ 的文件树（给左侧资源管理器用）。"""
    items = []
    for p in sorted(WORKSPACE.rglob("*")):
        if p.name.startswith(".tmp_"):
            continue
        if "__pycache__" in p.parts or p.suffix == ".pyc":
            continue
        rel = p.relative_to(WORKSPACE)
        items.append({"path": str(rel).replace("\\", "/"), "is_dir": p.is_dir()})
    return {"root": "workspace", "items": items}


@app.get("/api/file")
async def api_read_file(path: str):
    try:
        p = _resolve(path)
        if not p.exists() or p.is_dir():
            return JSONResponse({"error": f"不存在：{path}"}, status_code=404)
        return {"path": path, "content": p.read_text(encoding="utf-8", errors="replace")}
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=403)


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    loop = asyncio.get_running_loop()
    q: asyncio.Queue = asyncio.Queue()
    current = {"stop": threading.Event()}

    async def sender():
        while True:
            item = await q.get()
            if item is None:
                break
            await websocket.send_json(item)

    sender_task = asyncio.create_task(sender())

    def emit(e: dict):
        loop.call_soon_threadsafe(q.put_nowait, e)

    def run_agent(task: str, stop_ev: threading.Event):
        try:
            agent.run(task, on_event=emit, stop_event=stop_ev)
        except Exception as e:
            emit({"type": "error", "message": str(e)})

    try:
        while True:
            msg = await websocket.receive_json()
            kind = msg.get("type")
            if kind == "task":
                current["stop"] = threading.Event()
                emit({"type": "task_start", "task": msg.get("task", "")})
                threading.Thread(
                    target=run_agent,
                    args=(msg.get("task", ""), current["stop"]),
                    daemon=True,
                ).start()
            elif kind == "stop":
                current["stop"].set()
                emit({"type": "interrupted", "message": "已请求中断"})
    except WebSocketDisconnect:
        pass
    finally:
        current["stop"].set()
        await q.put(None)
        sender_task.cancel()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT)
