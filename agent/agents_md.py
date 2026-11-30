"""AGENTS.md 自动注入：全局 + 项目两层，按「全局 → 项目」顺序拼接进 system prompt。"""

from __future__ import annotations

from pathlib import Path

from agent.paths import resource_dir

PROJECT_AGENTS = resource_dir() / "AGENTS.md"
GLOBAL_AGENTS = Path.home() / ".agents" / "AGENTS.md"


def load_agents_md() -> dict:
    """返回 {found, bytes, layers, content}。"""
    layers: list[str] = []
    parts: list[str] = []
    total = 0
    for label, path in (("global", GLOBAL_AGENTS), ("project", PROJECT_AGENTS)):
        if path.exists():
            text = path.read_text(encoding="utf-8")
            layers.append(label)
            parts.append(text)
            total += len(text.encode("utf-8"))
    return {
        "found": bool(layers),
        "bytes": total,
        "layers": layers,
        "content": "\n\n".join(parts),
    }
