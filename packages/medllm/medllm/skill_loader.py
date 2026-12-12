"""SKILL.md 加载器。

对应资产库第一百零一章「SKILL.md 规范五要素」。
解析 Agent 技能的 SKILL.md 文件：元数据、描述、依赖、输入输出、错误处理。

用法：
    from medllm import SkillLoader
    loader = SkillLoader()
    skill = loader.load("path/to/SKILL.md")
    skill.name          # 技能名
    skill.description   # 技能描述（供 Agent 匹配）
"""

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class Skill:
    """一个 Agent 技能。"""
    name: str
    description: str = ""
    metadata: Dict[str, str] = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)
    inputs: List[str] = field(default_factory=list)
    outputs: List[str] = field(default_factory=list)
    path: Optional[str] = None

    def match_score(self, query: str) -> float:
        """技能描述与查询的简单匹配分（词重叠率）。"""
        q_words = set(query)
        d_words = set(self.description)
        if not d_words:
            return 0.0
        return len(q_words & d_words) / len(d_words)


class SkillLoader:
    """从 SKILL.md 加载技能，支持目录批量扫描。"""

    def load(self, path: str) -> Skill:
        """加载单个 SKILL.md 文件。"""
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        return self.parse(content, path=path)

    def parse(self, content: str, path: str = None) -> Skill:
        """解析 SKILL.md 文本内容。"""
        # 提取 frontmatter（YAML 头部）
        meta = {}
        if content.startswith("---"):
            end = content.find("---", 3)
            if end != -1:
                front = content[3:end]
                meta = dict(re.findall(r"^(\w+):\s*(.+)$", front, re.M))
                content = content[end + 3:]

        name = meta.get("name", os.path.splitext(os.path.basename(path or ""))[0])
        # 提取描述（标题后第一段）
        desc = ""
        m = re.search(r"#{1,2}\s*(.+?)\n+([^\n#]+)", content)
        if m:
            desc = m.group(2).strip()
        elif content.strip():
            desc = content.strip().split("\n")[0]

        # 提取依赖/输入/输出（粗粒度，支持中英文 key）
        deps = re.findall(r"(?:dependenc\w*|依赖)[:：]\s*(.+)", content, re.I)
        inputs = re.findall(r"(?:input\w*|输入)[:：]\s*(.+)", content, re.I)
        outputs = re.findall(r"(?:output\w*|输出)[:：]\s*(.+)", content, re.I)

        return Skill(
            name=name,
            description=desc,
            metadata=meta,
            dependencies=[d.strip() for d in deps],
            inputs=[i.strip() for i in inputs],
            outputs=[o.strip() for o in outputs],
            path=path,
        )

    def scan_dir(self, dirpath: str) -> List[Skill]:
        """扫描目录下所有 SKILL.md，返回技能列表。"""
        skills = []
        for root, _, files in os.walk(dirpath):
            if "SKILL.md" in files:
                skills.append(self.load(os.path.join(root, "SKILL.md")))
        return skills

    def match(self, query: str, skills: List[Skill], top_k: int = 3) -> List[Skill]:
        """按描述匹配度返回 Top-K 技能。"""
        ranked = sorted(skills, key=lambda s: s.match_score(query), reverse=True)
        return ranked[:top_k]
