"""桌面窗口入口：先起后端，再开一个原生窗口（pywebview）加载界面。

双击 run.bat 只弹桌面窗口（pythonw 无控制台）；调试用 run_debug.bat（带控制台）。
"""

from __future__ import annotations

import sys
import threading
import time
import urllib.request
from pathlib import Path

from agent.paths import data_dir

_ROOT = data_dir()

# 无控制台（pythonw.exe）运行时，把标准输出/错误重定向到日志文件，避免 uvicorn 写 stderr 报错
if sys.stdout is None or sys.stderr is None:
    _log = open(_ROOT / "agent.log", "a", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = _log
    if sys.stderr is None:
        sys.stderr = _log


def _server_ready() -> bool:
    try:
        urllib.request.urlopen("http://127.0.0.1:8000/api/tree", timeout=1)
        return True
    except Exception:
        return False


def main() -> None:
    import uvicorn

    from server.app import app, HOST, PORT

    threading.Thread(
        target=uvicorn.run,
        kwargs={"app": app, "host": HOST, "port": PORT, "log_level": "warning"},
        daemon=True,
    ).start()

    for _ in range(50):
        if _server_ready():
            break
        time.sleep(0.1)

    import webview

    webview.create_window(
        "小匠 Craft",
        f"http://{HOST}:{PORT}/",
        width=1200,
        height=800,
        min_size=(800, 500),
    )
    webview.start()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback

        err = traceback.format_exc()
        try:
            with open(_ROOT / "agent.log", "a", encoding="utf-8") as f:
                f.write("\n" + err + "\n")
        except Exception:
            pass
        raise
