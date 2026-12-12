"""输入输出与作图风格：把"临床数据"和"期刊图"这两件事固定下来。

两条约定
--------
* **读表**：csv/tsv/xlsx 自动识别分隔符与编码（中文 Excel 常见 GBK/utf-8-sig）。
* **作图**：所有图统一走 :func:`style`（300 dpi、无上右边框、中文可读字体），
  避免同一篇文章里出现三种字号。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

#: 期刊图统一参数（300dpi / 字号 12 / 线宽 2，与原平台默认出图风格一致）
# 字号按「图宽 4–6 英寸、直接以 300 dpi 使用」定档。
# 原来是 12/13/12/10/10（matplotlib 的默认量级），在 4.4 英寸宽的柱状图上
# 「bmi（mean）」这类轴标题会占去近 4% 的图宽，比期刊常见的 7–9 pt 明显偏大；
# 而各绘图函数里又大量硬编码 fontsize=8~9，两者并存造成同一平台里图的字
# 忽大忽小。统一到 9.5/10.5/9.5/8.5/8.5 后，未硬编码的地方与已硬编码的地方
# 落在同一档位，整批图的观感才一致。
JOURNAL = {
    "savefig.dpi": 300,
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.labelsize": 9.5,
    "legend.fontsize": 8.5,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "figure.figsize": (6.0, 4.6),
    "axes.spines.top": False,
    "axes.spines.right": False,
    "savefig.bbox": "tight",
}

_MISSING_TOKENS = {"", "na", "n/a", "nan", "none", "null", "-", "无", "缺失", "."}


def read_table(path: str | Path, **kwargs) -> pd.DataFrame:
    """读 csv/tsv/xlsx，自动处理编码与缺失值记号。"""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"数据文件不存在：{p}")
    suffix = p.suffix.lower()

    if suffix in {".xlsx", ".xls"}:
        df = pd.read_excel(p, **kwargs)
    else:
        sep = kwargs.pop("sep", None) or ("\t" if suffix in {".tsv", ".txt"} else ",")
        last_err: Exception | None = None
        for enc in ("utf-8-sig", "utf-8", "gbk", "gb18030"):
            try:
                df = pd.read_csv(p, sep=sep, encoding=enc, **kwargs)
                break
            except UnicodeDecodeError as exc:  # 换下一个编码
                last_err = exc
        else:
            raise ValueError(f"无法识别编码：{p}（{last_err}）")

    df.columns = [str(c).strip() for c in df.columns]
    # 统一缺失值记号：临床上 NA/-/无 混用极常见
    obj_cols = df.select_dtypes(include="object").columns
    for c in obj_cols:
        s = df[c].astype("string").str.strip()
        df[c] = s.mask(s.str.lower().isin(_MISSING_TOKENS))
    return df


def save_table(df: pd.DataFrame, path: str | Path, index: bool = False) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(p, index=index, encoding="utf-8-sig")
    return p


def write_json(obj: Any, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return p


def read_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))



# 图库卡片「图形设置」里调的样式：字号倍率、配色主题。
# 为什么要放模块级：绘图入口五花八门（viz / forest / enrich / omics…），
# 每个函数签名都不一样，只有 rcParams 能一处覆盖全部。
_USER_STYLE: dict[str, Any] = {}
_FONT_KEYS = ("font.size", "axes.titlesize", "axes.labelsize", "xtick.labelsize",
              "ytick.labelsize", "legend.fontsize", "figure.titlesize")


def set_user_style(**kw) -> dict:
    """登记本轮绘图的样式覆盖（空值/default 视为不覆盖）。"""
    _USER_STYLE.clear()
    for k, v in (kw or {}).items():
        if v in (None, "", "default"):
            continue
        _USER_STYLE[k] = v
    return dict(_USER_STYLE)


def _apply_user_style(plt) -> None:
    if not _USER_STYLE:
        return
    try:
        k = float(_USER_STYLE.get("font_scale") or 1.0)
    except (TypeError, ValueError):
        k = 1.0
    if 0.6 <= k <= 2.0 and abs(k - 1.0) > 1e-3:
        for key in _FONT_KEYS:
            v = plt.rcParams.get(key)
            if isinstance(v, (int, float)):
                plt.rcParams[key] = round(float(v) * k, 2)

def style(rc: dict | None = None):
    """应用期刊图风格，返回 matplotlib.pyplot。

    配色由 :mod:`kunai_std.core.theme` 统一管理：``style()`` 会把当前主题写进
    ``rcParams``，所以先 ``theme.use("nature")`` 再画图即可整体换色。
    """
    import matplotlib

    matplotlib.use("Agg", force=False)
    import matplotlib.pyplot as plt

    params = {**JOURNAL, **(rc or {})}
    # 字体统一交给 core.fonts：英文走 Arial/Times，汉字按字形回退到雅黑/黑体/思源，
    # 列表只含本机已安装的字体，缺字体不会报错也不会画成方框。
    from .fonts import set_font
    from .theme import apply as apply_theme

    lang = params.pop("font.lang", None)
    serif = bool(params.pop("font.serif", False))
    plt.rcParams.update(params)
    apply_theme(plt)
    set_font(lang=lang, serif=serif)
    _apply_user_style(plt)
    return plt


def save_fig(fig, path: str | Path, dpi: int = JOURNAL["savefig.dpi"]) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=dpi, bbox_inches="tight")
    return p


def fmt_p(p: float, digits: int = 3) -> str:
    """P 值格式化：<0.001 一律写作 ``<0.001``（期刊通用规范）。"""
    if p is None or (isinstance(p, float) and np.isnan(p)):
        return "-"
    if p < 0.001:
        return "<0.001"
    return f"{p:.{digits}f}"


def p_stars(p: float) -> str:
    if p is None or (isinstance(p, float) and np.isnan(p)):
        return ""
    return "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else ""


def ci_text(est: float, lo: float, hi: float, digits: int = 2) -> str:
    """``1.23 (0.98–1.55)`` 风格的估计值+置信区间文本。"""
    return f"{est:.{digits}f} ({lo:.{digits}f}–{hi:.{digits}f})"
