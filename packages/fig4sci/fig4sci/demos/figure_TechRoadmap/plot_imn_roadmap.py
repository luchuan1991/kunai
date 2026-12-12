"""复刻周武广东省自然科学基金（面上）V5 申请书图1：IMN 技术路线图。

来源：ima 个人知识库「周武-广东省自然科学基金-面上项目申请书V5.docx」，
项目名称「基于跨模态深度学习的特发性膜性肾病风险分层与证候分类多任务预测研究」。

结构：研究队列 → 三个研究内容泳道 → 多模态融合建模 → 结局分支。
用 fig4sci.roadmap 的声明式 API 重建，中文由 Microsoft YaHei 自动渲染。

运行：cd 到本目录后 `python plot_imn_roadmap.py`，或
     `fig4sci run TechRoadmap`（会把 figures/ 的产物收进 kunai 输出目录）。
"""

import os
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

from fig4sci.roadmap import imn_roadmap  # noqa: E402

OUT_DIR = Path("figures")
OUT_DIR.mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    rm = imn_roadmap()
    paths = rm.finalize(OUT_DIR / "imn_technical_roadmap", formats=["png", "pdf"], dpi=600)
    for p in paths:
        print(f"已生成 {p}")
