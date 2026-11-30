"""技能系统：扫描 skills/ 目录，支持渐进披露。

设计：启动时只加载「目录」（每个技能一行 name + description），
正文不进上下文；模型判断需要用某个技能时，调 use_skill(name) 才把正文注入。
"""

from __future__ import annotations

import re
from pathlib import Path

from agent.paths import resource_dir

SKILLS_DIR = resource_dir() / "skills"


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """解析 SKILL.md 的 YAML 头（--- ... ---），返回 (meta, body)。"""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    fm = text[3:end]
    body = text[end + 4 :].lstrip("\n")
    meta: dict = {}
    for line in fm.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip().strip('"').strip("'")
    return meta, body


def load_catalog(skills_dir: Path | None = None) -> list[dict]:
    """扫描目录，只返回每个技能一行（name + description），不含正文。"""
    skills_dir = Path(skills_dir) if skills_dir else SKILLS_DIR
    catalog: list[dict] = []
    if not skills_dir.exists():
        return catalog
    for d in sorted(skills_dir.iterdir()):
        sk = d / "SKILL.md"
        if not d.is_dir() or not sk.exists():
            continue
        meta, _ = parse_frontmatter(sk.read_text(encoding="utf-8"))
        if not meta.get("name"):
            continue
        catalog.append(
            {
                "name": meta.get("name", d.name),
                "description": meta.get("description", ""),
                "dir": str(d),
                "has_scripts": (d / "scripts").is_dir(),
                "uses_mcp": str(meta.get("uses_mcp", "")).lower() in ("true", "1", "yes"),
            }
        )
    return catalog


def load_skill_body(name: str, skills_dir: Path | None = None) -> str:
    """按需加载某个技能的正文（去掉 frontmatter）。"""
    skills_dir = Path(skills_dir) if skills_dir else SKILLS_DIR
    sk = skills_dir / name / "SKILL.md"
    if not sk.exists():
        return f"未知技能：{name}"
    _, body = parse_frontmatter(sk.read_text(encoding="utf-8"))
    return body


def catalog_text(catalog: list[dict]) -> str:
    """把目录渲染成给模型看的紧凑文本。"""
    lines = ["## 可用技能（判断需要时，用 use_skill 加载详细步骤）"]
    for s in catalog:
        lines.append(f"- {s['name']}: {s['description']}")
    return "\n".join(lines)


def estimate_tokens(text: str) -> int:
    """粗略估算 token 数：中文按字、英文按词。用于计算渐进披露比例。"""
    cjk = len(re.findall(r"[一-鿿]", text))
    rest = re.sub(r"[一-鿿]", " ", text)
    return cjk + len(rest.split())


def extract_triggers(description: str) -> list[str]:
    """从 description 的 "Use this when ..." 后面提取触发语。

    优先取引号里的内容（支持中文引号 "" 和英文引号 "），否则按顿号/逗号切分。
    """
    m = re.search(r"Use this when\s*(.*)", description)
    if not m:
        return []
    rest = m.group(1)
    quoted = re.findall(r'["“]([^"”]+)["”]', rest)
    if quoted:
        return [q.strip() for q in quoted if q.strip()]
    return [t.strip() for t in re.split(r"[、，,]", rest) if t.strip()]


def match_skill(query: str, catalog: list[dict]) -> str | None:
    """按触发语做子串匹配，返回命中的技能名；没命中返回 None。"""
    q = query.lower()
    for s in catalog:
        for trig in extract_triggers(s["description"]):
            if trig and trig.lower() in q:
                return s["name"]
    return None
