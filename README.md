# 小匠 Craft（v1.0）

《Python 编程与案例实务》智能体专题 · 第一个大作业：一个会**读 / 写 / 改 / 跑**的桌面智能体，名字叫「小匠」。

```
模型（负责决定下一步） + 工具（read/write/edit/bash，真正动手） + 循环（ReAct）
```

## 一、三步启动

```bash
cd desktop-agent

# 1. 创建虚拟环境（只需一次）
python -m venv .venv

# 2. 安装依赖
.venv\Scripts\python -m pip install -r requirements.txt -r requirements-dev.txt

# 3. 启动桌面窗口
.venv\Scripts\python launcher.py
```

也可以直接**双击 `run.bat`**（只弹桌面窗口，不带黑色控制台）。

- **调试 / 看日志**：双击 `run_debug.bat`（带控制台，报错会打印出来）。
- 只跑后端（不弹窗口）：双击 `run_backend.bat`，或：

```bash
.venv\Scripts\python -m server.app
# 然后浏览器打开 http://127.0.0.1:8000
```

## 二、接真实模型（可选，但上台演示建议接）

复制 `.env.example` 为 `.env`，填入你的 API key（OpenAI 兼容接口均可）：

```bash
copy .env.example .env
```

`.env` 内容（以 DeepSeek 为例）：

```
MODEL_BASE_URL=https://api.deepseek.com/v1
MODEL_NAME=deepseek-chat
MODEL_API_KEY=你的key
```

- **填了 key** → 走真实模型，能处理任意需求。
- **不填 key** → 自动进入 Mock 模式，无网无 key 也能验证「模型 → 工具 → 观察 → 答复」整条链路。

> 上台那 5 分钟老师是**现场给需求**的，Mock 接不了任意需求，建议提前接一个真实模型。

## 三、四个工具

| 工具 | 作用 | 关键语义 |
|---|---|---|
| `read` | 读文本（带行号、可翻页）/ 图片（base64） | 路径越界直接拒绝；大文件分页并提示"还有 N 行" |
| `write` | 写文件 | 自动建父目录、原子写、覆盖时报告行数变化 |
| `edit` | 精确替换 | `old` 出现 0 次或多次都报错（不猜） |
| `bash` | 执行命令 | 返回 exit_code + stdout + stderr，带超时 |

所有文件路径都限制在 `workspace/` 沙箱内。

## 四、MCP

`mcp_server.py` 是一个纯标准库的最小 MCP 服务（`get_weather` / `get_time`）。
`mcp.json` 里配了它，启动时智能体会自动把它挂成两个外部工具。
试着对它说「查一下杭州天气」。

## 五、打包成 .exe

```bash
.venv\Scripts\pyinstaller --noconfirm --windowed --name XiaoJiang `
  --add-data "ui/index.html;ui" --add-data "mcp_server.py;." --add-data "mcp.json;." `
  --add-data "skills;skills" --add-data "AGENTS.md;." --add-data "routines.yaml;." launcher.py
```

生成的程序在 `dist/XiaoJiang/XiaoJiang.exe`（双击启动）。

> 路径已按「源码 / 打包」两种情况处理（见 `agent/paths.py`）：
> - 只读资源（界面、技能、AGENTS.md）打包后从 `sys._MEIPASS` 读；
> - 可写数据（workspace、.env、日志）打包后写到 exe 同级目录。
>
> - 打包版要用真实模型：把 `.env` 复制到 `dist/XiaoJiang/` 下。
> - 首次双击未签名 exe，Windows 可能弹「已保护你的电脑」→ 点「更多信息」→「仍要运行」。

## 六、目录结构

```
desktop-agent/
├── agent/            # 核心：循环 + 四个工具 + 模型层 + MCP 客户端
│   ├── loop.py       # ReAct 循环
│   ├── tools.py      # read/write/edit/bash
│   ├── model.py      # 真实模型 + Mock
│   └── workspace/    # 沙箱目录（示例文件）
├── server/app.py     # FastAPI 后端（事件流独立于界面）
├── ui/index.html     # 单页三栏界面（资源管理器 / 文件 / 对话+工具调用）
├── mcp_server.py     # 最小 MCP 服务
├── mcp.json          # MCP 配置
├── launcher.py       # 桌面窗口入口（pywebview）
└── run.bat           # 一键启动
```
