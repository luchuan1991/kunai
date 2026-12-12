"""复刻周武广东省自然科学基金（面上）V5 申请书图1：IMN 技术路线图（彩色分区版）。

版式对照原图：
  顶部两个红色标题条（队列1 / 队列2）
  → 结局链（IMN 确诊 · 高风险 · 医疗干预 · 自发缓解 / ESRD / 持续性蛋白尿）
  → 左侧「临床」「舌面象」竖条 + 研究内容1 白区（舌象 / 特征 / 证候网络）
  → 研究内容2 绿区（WSI → Patch → ResNet）
  → 右侧「研究目标」黄区（前馈+自注意力模块、融合、神经网络、图例、可解释性）

运行：cd 到本目录后 `python plot_imn_scheme.py`。
"""

import os
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

from fig4sci.scheme import (  # noqa: E402
    BLUE,
    BLUE_M,
    GREEN,
    GREEN_L,
    INK,
    LINE,
    PURPLE,
    RED,
    YELLOW_L,
    Scheme,
)

OUT_DIR = Path("figures")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def build() -> Scheme:
    s = Scheme(width=1060, height=716, title="图 1　拟定的技术路线图", fontsize=10.0)

    # ---------------- 顶部：两个队列 ----------------
    s.pill(24, 16, 566, 34, "队列 1：本地人群 IMN 队列（500 例）", fill=RED, size=11)
    s.pill(606, 16, 424, 34, "队列 2：肾病病理公开数据集（2000 例）", fill=RED, size=11)

    # ---------------- 结局链 ----------------
    y0 = 78
    s.dot(36, y0)
    s.text(48, y0, "IMN 确诊", size=10.0)
    s.arrow((104, y0), (138, y0), color=LINE, lw=1.0)
    s.box(138, y0 - 13, 66, 26, "高风险", fill="none", edge=RED, color=RED, size=9.5, dashed=True)
    s.arrow((206, y0), (240, y0), color=LINE, lw=1.0)
    s.box(240, y0 - 14, 78, 28, "医疗干预", fill=GREEN_L, edge=GREEN, size=9.5, dashed=False)
    s.arrow((320, y0), (352, y0), color=LINE, lw=1.0)
    s.dot(356, y0)
    s.arrow((362, y0), (396, y0), color=LINE, lw=1.0)
    s.text(404, y0, "自发缓解", size=10.0)
    s.arrow((464, y0), (494, y0), color=LINE, lw=1.0)
    s.text(502, y0, "ESRD", size=10.0, color=RED, bold=True)
    s.arrow((548, y0), (578, y0), color=LINE, lw=1.0)
    s.text(586, y0, "持续性蛋白尿", size=10.0)
    s.text(700, y0, "转归终点 → 分层建模标签", size=8.5, color="#7A828C")

    # ---------------- 左侧竖条 ----------------
    s.vbar(24, 116, 40, 236, "临床", fill=BLUE, size=11)
    s.vbar(24, 360, 40, 236, "舌面象", fill=BLUE, size=11)

    # ---------------- 研究内容 1 ----------------
    s.zone(
        72,
        110,
        516,
        242,
        title="研究内容 1：证候 / 理化指标 / 舌面象关联分析",
        fill="#FFFFFF",
        edge="#C9CDD3",
    )
    s.deco("tongue", 84, 140, 120, 88, seed=3)
    s.text(144, 240, "舌象 / 面象采集", size=9.0, ha="center")
    s.deco("grid", 216, 140, 120, 78, seed=11)
    s.text(276, 240, "苔色 · 苔质特征", size=9.0, ha="center")
    s.net(352, 152, 112, 64, layers=(3, 5, 3), node_r=3.2, node_fill=BLUE_M, link_lw=0.4)
    s.text(408, 240, "证候关联网络", size=9.0, ha="center")
    s.text(
        84,
        292,
        "临床指标（血常规 · 尿蛋白定量 · 生化 · 抗 PLA2R）＋ 舌面象 → 证候要素量化",
        size=9.0,
        color="#4A5460",
    )

    # ---------------- 研究内容 2 ----------------
    s.zone(
        72,
        360,
        516,
        232,
        title="研究内容 2：病理视觉特征分析",
        fill=GREEN_L,
        edge=GREEN,
    )
    s.deco("slide", 84, 386, 106, 148, seed=5)
    s.text(137, 548, "肾活检 WSI", size=9.0, ha="center")
    s.box(206, 408, 70, 56, "Patch\n切分", fill="#FFFFFF", edge=GREEN, size=9.0)
    s.arrow((278, 436), (306, 436), color=LINE, lw=1.0)
    s.box(308, 408, 104, 56, "ResNet\n特征提取", fill="#FFFFFF", edge=GREEN, size=9.0)
    s.arrow((414, 436), (598, 436), color=LINE, lw=1.0)
    s.text(206, 500, "MIL 弱监督聚合 · 注意力热图", size=9.0, color="#3F5B36")

    # ---------------- 研究目标 ----------------
    s.zone(604, 110, 432, 482, title="研究目标", fill=YELLOW_L, edge="#D9B85C", title_pos="right")
    blocks = ["前馈 + 自注意力\n（结构支路）", "前馈 + 自注意力\n（病理支路）", "前馈 + 自注意力\n（融合层）"]
    for i, b in enumerate(blocks):
        s.box(622, 146 + i * 82, 112, 66, b, fill="#FFFFFF", edge=GREEN, size=8.5)
        s.arrow((738, 179 + i * 82), (752, 179 + i * 82), color=LINE, lw=0.9)
    s.net(754, 142, 152, 288, layers=(5, 8, 3), node_r=4.2, highlight=(0,))
    s.text(680, 404, "多模态特征融合与组合", size=9.0, ha="center", color=INK)
    s.legend(
        [("高风险", RED), ("低风险", BLUE), ("夹杂证候", PURPLE)],
        922,
        160,
        gap=20,
        size=9.0,
        kind="dot",
    )
    s.box(646, 462, 128, 42, "可解释性分析", fill="#FFFFFF", edge=GREEN, size=9.5)
    s.box(792, 462, 220, 42, "风险概率 · 证候分型 · 分层曲线", fill="#FFFFFF", edge=GREEN, size=9.0)
    s.chain([(800, 434), (800, 462), (858, 462)], color=LINE, lw=1.0, dashed=True)
    s.text(646, 528, "输出：个体化风险概率、证候分型与可解释证据链，支持干预时点决策", size=8.8, color="#6B5A24")

    # ---------------- 底部：研究内容 3 ----------------
    s.text(
        530,
        656,
        "研究内容 3：多模态融合建模　（临床 + 舌面象 + 病理 → 风险分层 / 证候分类）",
        size=10.5,
        bold=True,
        ha="center",
    )
    return s


if __name__ == "__main__":
    fig = build()
    paths = fig.save(OUT_DIR / "imn_technical_route", formats=["png", "pdf"], dpi=600)
    for p in paths:
        print(f"已生成 {p}")
