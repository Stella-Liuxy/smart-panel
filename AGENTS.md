# 项目地图
agent/         智能体核心：loop.py 循环、tools.py 四工具、model.py 模型层、skills.py 技能加载
server/app.py  FastAPI 后端，装配模型与工具，WebSocket 事件流
ui/index.html  单页三栏界面，不依赖构建
skills/        技能目录，每个技能一个文件夹 + SKILL.md

# 构建与测试
python -m pytest -q          # 跑测试，不要用 -v（输出太长）
python selftest.py           # 自检，10 秒内跑完

# 代码风格
- 只用标准库 + fastapi + uvicorn + openai + pywebview + websockets，不引新依赖
- 工具出错要抛可读信息，不要 except: pass

# 坑
- Python 3.12，`X | None` 可以直接写
- workspace/ 是沙箱根目录，所有文件路径都要过 tools.py 的 _resolve()
- bash 工具里 `python` 已指向 venv，装依赖要用 .venv\Scripts\python
