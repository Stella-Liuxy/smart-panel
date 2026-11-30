import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

print("=== 1. 四个工具 ===")
from agent.tools import read, write, edit, bash, WORKSPACE

print("read README.md:", read("README.md")[:70].replace("\n", " | "))
print("write:", write("_tmp.txt", "hello\nworld\n"))
print("edit:", edit("_tmp.txt", "hello", "nihao"))
print("bash echo:", bash("echo hi").strip().splitlines()[0])
print("bash pytest(故意跑带bug的测试):", bash("python -m pytest -q").strip().splitlines()[-1])
(WORKSPACE / "_tmp.txt").unlink(missing_ok=True)

print("\n=== 2. 循环 + Mock ===")
from agent.loop import Agent
from agent.model import MockModel
from agent.tools import TOOLS

events = []
a = Agent(MockModel(), TOOLS, max_steps=6)
result = a.run("帮我跑一下测试", on_event=events.append)
print("最终答复:", result[:60].replace("\n", " "))
print("工具调用:", [e["name"] for e in events if e["type"] == "tool_call"])

print("\n=== 3. 越界拒绝 ===")
try:
    read("../outside.txt")
    print("FAIL: 越界没被拦")
except ValueError as e:
    print("越界已拦截:", e)

print("\n=== 4. edit 唯一性 ===")
write("_tmp2.txt", "aaa bbb aaa")
try:
    edit("_tmp2.txt", "aaa", "x")
    print("FAIL: 不唯一没报错")
except ValueError as e:
    print("不唯一已拦截:", e)
(WORKSPACE / "_tmp2.txt").unlink(missing_ok=True)

print("\n=== 5. MCP ===")
from agent.mcp import load_mcp_tools

mt = load_mcp_tools(Path(__file__).resolve().parent / "mcp.json")
print("MCP 工具:", list(mt.keys()))
print("get_weather:", mt["get_weather"]["fn"](city="杭州"))

print("\n=== 6. openai SDK 可导入 ===")
from openai import OpenAI

print("OpenAI 导入 OK")

print("\n=== 7. FastAPI 服务可导入 ===")
from server.app import app

print("FastAPI app:", app.title)

print("\nALL OK ✅")
