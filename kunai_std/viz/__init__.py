"""出版级图表：补齐"能投出去"的那一半。

为什么单独一个模块
------------------
``core.io.style()`` 只统一了字体字号，``stats.viz`` 有箱线/散点/相关热图，
但真正卡住投稿的是这几件事：

1. **多面板拼图**（Figure 1A/1B/1C）——期刊要求一张图内分格并标 A/B/C，
   现有工具要么手工拼，要么在 R 里 patchwork，Python 侧一直缺。
2. **桑基图**（患者筛选流程、治疗转换）——审稿人很认这张图，但没有轻量实现。
3. **聚类热图**（表达谱、标志物矩阵）——``corr_heatmap`` 没有行列层次聚类。
4. **KM 曲线 + 风险人数表**——肿瘤/随访类论文的标配，缺 risk table 会被要求返修。
5. **TIFF/EPS 输出**——多数期刊要 300–600dpi TIFF 或矢量 PDF，不是 PNG。

所以本模块只做"缺的那部分"，不重复已有函数。配色统一用 Okabe-Ito 色盲友好色板，
因为红绿对比在色盲审稿人眼里会消失（这也是为什么本模块不用红/绿表示升降）。
"""

# 先定义色板：子模块要 `from . import PALETTE`，必须在导入子模块之前完成
#: Okabe-Ito 色盲友好色板（Nature 系列期刊推荐）
OKABE_ITO = ["#0072B2", "#D55E00", "#009E73", "#CC79A7",
             "#E69F00", "#56B4E9", "#F0E442", "#000000"]

#: 本模块默认色板（去掉纯黄与纯黑，避免浅底不可见）
from ..core import theme  # noqa: E402

PALETTE = theme.palette()
theme.register(globals(), "PALETTE")

from pathlib import Path  # noqa: E402
from .layout import panel_grid, save  # noqa: E402
from .methylation import (  # noqa: E402
    VolcanoStyle,
    dmp_from_beta,
    dmp_volcano,
    save_volcano,
)
from .plots import (  # noqa: E402
    annotated_heatmap,
    clustered_heatmap,
    km_with_risk_table,
    network,
    raincloud,
    sankey,
    waterfall,
)

__all__ = [
    "panel_grid", "save",
    "sankey", "waterfall", "network", "clustered_heatmap", "raincloud",
    "km_with_risk_table", "annotated_heatmap",
    "dmp_volcano", "VolcanoStyle", "dmp_from_beta", "save_volcano",
    "PALETTE", "OKABE_ITO",
]


# ---------------------------------------------------------------------------
# 出版配图桥接（fig4sci，位于 packages/fig4sci）
# ---------------------------------------------------------------------------
def fig4sci_available() -> bool:
    """检查出版配图包 fig4sci 是否可用（需要 packages/fig4sci 在 sys.path 上）。"""
    try:
        import fig4sci  # noqa: F401
        return True
    except Exception:
        return False


def fig4sci_info() -> dict:
    """报告 fig4sci 的实际来源，区分"本仓副本"与"全局安装"。

    本机 site-packages 的 .pth 会把 ``D:////kunai////packages////fig4sci`` 排在 sys.path 前段，
    所以即使本仓有 packages/fig4sci，直接 import 也可能拿到另一份。要看清楚用哪种方式：
    本仓副本 → ``python scripts/fig4sci_cli.py ...``；全局安装 → ``fig4sci ...``。
    """
    try:
        import fig4sci

        pkg = Path(fig4sci.__file__).resolve()
        local_root = Path(__file__).resolve().parents[2] / "packages" / "fig4sci"
        return {
            "available": True,
            "path": str(pkg),
            "local_copy": str(pkg).lower().startswith(str(local_root.resolve()).lower()),
            "local_root": str(local_root),
        }
    except Exception:
        return {"available": False, "path": None, "local_copy": False,
                "local_root": str(Path(__file__).resolve().parents[2] / "packages" / "fig4sci")}


def fig4sci(require: bool = True):
    """返回 fig4sci 模块，供 SCI 级配图使用。

    与 ``kunai_std.viz`` 的分工：这里的函数画"分析图"（ROC、KM、森林图，直接吃结果表）；
    fig4sci 画"论文成品图"（配色、排版、多面板、600 dpi 导出、PDF 字号审计）。
    两者可以组合：先出分析图，再用 fig4sci 统一样式导出投稿文件。

    该包不会随 kunai_std 自动加载；未安装时抛 ImportError 并给安装提示。
    """
    try:
        import fig4sci as _f
        return _f
    except Exception as exc:
        if not require:
            return None
        raise ImportError(
            "未找到 fig4sci。它位于 packages/fig4sci，两种启用方式：\n"
            "  1) 用本仓启动器：python scripts/fig4sci_cli.py doctor\n"
            "  2) 安装到环境：pip install -e packages/fig4sci"
        ) from exc
