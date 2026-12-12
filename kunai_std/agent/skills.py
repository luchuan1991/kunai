"""技能加载：把 kunai 平台 ``skills/`` 下的 SKILL.md 变成智能体可检索的知识。

SKILL.md 约定（kunai 平台）
--------------------------
文件头部是 YAML front matter::

    ---
    name: clinical-research-workbench
    description: 临床研究全流程 13 阶段工作台...
    category: workbench
    ---

正文是给模型看的操作说明。这里只做"发现 + 摘要 + 取全文"，不执行技能里的任何代码，
保证在医院内网可控。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pandas as pd

from ..core.config import load

FRONT_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)


def skills_root(root: str | Path | None = None) -> Path:
    """定位技能目录：显式入参 > KUNAI_SKILLS_DIR > $KUNAI_HOME/skills > 仓库 skills/。

    最后一档是为开发机准备的：``KUNAI_HOME`` 默认 ``/opt/kunai``（医院服务器约定），
    Windows 上这个路径不存在，技能会被静默列成 0 条 —— 看起来像"平台没有技能"。
    """
    if root:
        return Path(root)
    env = os.getenv("KUNAI_SKILLS_DIR", "").strip()
    if env:
        return Path(env)
    base = load().home / "skills"
    if base.is_dir():
        return base
    repo = Path(__file__).resolve().parents[2] / "skills"
    return repo if repo.is_dir() else base


def _parse(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="ignore")
    meta: dict[str, str] = {}
    body = text
    m = FRONT_RE.match(text)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip().strip("\"'")
        body = text[m.end():]
    meta.setdefault("name", path.parent.name)
    meta.setdefault("description", body.strip().splitlines()[0] if body.strip() else "")
    meta["path"] = str(path)
    meta["_body"] = body
    return meta


def list_skills(root: str | Path | None = None, keyword: str | None = None) -> pd.DataFrame:
    """列出可用技能（名称、分类、描述、路径）。``keyword`` 做名称+描述模糊匹配。"""
    base = skills_root(root)
    if not base.is_dir():
        return pd.DataFrame(columns=["name", "category", "description", "path"])
    rows = []
    for p in sorted(base.rglob("SKILL.md")):
        try:
            meta = _parse(p)
        except Exception:
            continue
        rows.append({
            "name": meta.get("name", p.parent.name),
            "category": meta.get("category", ""),
            "description": meta.get("description", "")[:160],
            "path": meta["path"],
        })
    df = pd.DataFrame(rows)
    if keyword and not df.empty:
        kw = keyword.lower()
        mask = df["name"].str.lower().str.contains(kw) | df["description"].str.lower().str.contains(kw)
        df = df[mask]
    return df.reset_index(drop=True)


def get_skill(name: str, root: str | Path | None = None, max_chars: int = 6000) -> dict:
    """按名字取技能全文（截断到 ``max_chars``，避免撑爆上下文）。"""
    base = skills_root(root)
    for p in base.rglob("SKILL.md"):
        meta = _parse(p)
        if meta.get("name") == name or p.parent.name == name:
            return {
                "name": name,
                "description": meta.get("description", ""),
                "path": meta["path"],
                "body": meta["_body"][:max_chars],
            }
    raise KeyError(f"未找到技能 {name}（目录：{base}）")


def suggest_skills(question: str, root: str | Path | None = None, top_k: int = 3) -> list[dict]:
    """按问题关键词粗排技能（不需要向量库，离线可用）。"""
    df = list_skills(root)
    if df.empty:
        return []
    q = question.lower()
    scored = []
    for _, row in df.iterrows():
        text = f"{row['name']} {row['description']}".lower()
        score = sum(1 for ch in set(q) if ch.strip() and ch in text)
        # 中文按字命中偏松，额外加"整词命中"加权
        for kw in ("统计", "生存", "预测", "影像", "病理", "写作", "选题", "伦理", "图谱", "大模型"):
            if kw in question and kw in text:
                score += 3
        scored.append((score, row.to_dict()))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [dict(item, score=s) for s, item in scored[:top_k] if s > 0]
