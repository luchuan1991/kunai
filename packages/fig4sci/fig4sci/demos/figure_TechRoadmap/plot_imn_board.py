"""IMN 技术路线图（卡片看板版）。

版式：顶部深色横幅 + 左侧数据源卡片 + 中部四条研究内容卡片（每张内嵌一个小图：
面积趋势 / 关联强度 / 注意力热图 / 生存曲线）+ 右侧研究目标卡片 + 底部创新点条。
适合放在申请书「研究方案」首页或答辩 PPT 首屏。

画布构建逻辑在 ``fig4sci.scheme.imn_board()``，本脚本只负责落盘，方便你照抄改内容。

运行：cd 到本目录后 `python plot_imn_board.py`，或 `fig4sci scheme --demo imn`。
"""

import os
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

from fig4sci.scheme import imn_board  # noqa: E402

OUT_DIR = Path("figures")
OUT_DIR.mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    paths = imn_board().save(OUT_DIR / "imn_roadmap_board", formats=["png", "pdf"], dpi=600)
    for p in paths:
        print(f"已生成 {p}")
