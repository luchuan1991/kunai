"""中英文字体统一：一张图里中文不缺字、英文用出版字体。

为什么需要这一层
----------------
matplotlib 默认只认一个字体族，遇到没有的字形就画成方框（"豆腐块"）。
临床图表里同时出现中文变量名（"收缩压"）和英文单位/缩写（"SBP, mmHg"）是常态，
所以过去只能整张图都用黑体，英文观感差；或者整张图用 Arial，中文全变方框。

matplotlib 3.6 起支持 ``font.family`` 列表**按字形回退**：列表里第一个字体缺某个
字符时自动找下一个。于是可以排成 ``["Arial", "Microsoft YaHei"]``：
英文/数字走 Arial（期刊要求），汉字落到微软雅黑（或思源黑体/苹方）。

本模块只做三件事
----------------
1. 探测本机实际装了哪些候选字体，排出一个**只含可用字体**的栈（缺字体不会报错）；
2. 提供 ``set_font(lang="zh"|"en", serif=False)`` 一键切换，``style()`` 会自动调用；
3. 提供 ``L(zh, en)`` 双语标签，让同一张图能按语言输出（投稿英文刊时不必手改每条标签）。

字体栈的取舍
------------
* 无衬线（默认）：英文 Arial → Helvetica → DejaVu Sans；中文 微软雅黑 → 黑体 →
  思源黑体 → 苹方 → 文泉驿，最后兜底 DejaVu Sans。
* 衬线（``serif=True``）：英文 Times New Roman → Nimbus Roman → DejaVu Serif；
  中文同上。医学期刊正文多用 Times，图注有时也要求，故保留这条路径。
* 不把中文字体排在英文前面：Arial 覆盖的拉丁字符质量更好，且数字宽度一致。
"""
from __future__ import annotations

import matplotlib

_FAMILY_SANS_EN = ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"]
_FAMILY_SANS_ZH = [
    "Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC",
    "Source Han Sans CN", "PingFang SC", "Hiragino Sans GB", "WenQuanYi Zen Hei",
    "SimSun",
    # Linux 服务器：matplotlib 只登记 .ttc 里的第一个族名，Noto CJK 在这里叫 JP；
    # 汉字字形齐全，可作中文回退。Droid Sans Fallback 兜底。
    "Noto Sans CJK JP", "Droid Sans Fallback", "AR PL UMing CN",
    "DejaVu Sans",
]
_FAMILY_SERIF_EN = ["Times New Roman", "Nimbus Roman", "Liberation Serif", "DejaVu Serif"]
_FAMILY_SERIF_ZH = [
    "SimSun", "Songti SC", "Source Han Serif SC", "Noto Serif CJK SC",
    "Microsoft YaHei", "SimHei", "Noto Serif CJK JP", "Noto Sans CJK JP",
    "Droid Sans Fallback", "DejaVu Serif",
]

_LANG = "zh"
_installed: set[str] | None = None


def _available() -> set[str]:
    """本机已安装的字体名（缓存，首次调用稍慢）。"""
    global _installed
    if _installed is None:
        from matplotlib import font_manager as fm

        _installed = {f.name for f in fm.fontManager.ttflist}
    return _installed


def available_fonts() -> dict[str, list[str]]:
    """按类别列出本机可用的候选字体，供 ``kunai-std doctor`` 与排查用。"""
    have = _available()
    return {
        "sans_en": [f for f in _FAMILY_SANS_EN if f in have],
        "sans_zh": [f for f in _FAMILY_SANS_ZH if f in have],
        "serif_en": [f for f in _FAMILY_SERIF_EN if f in have],
        "serif_zh": [f for f in _FAMILY_SERIF_ZH if f in have],
    }


def font_stack(lang: str = "zh", serif: bool = False) -> list[str]:
    """返回按「英文优先、中文回退」排列的字体栈（只含本机可用字体）。

    ``lang`` 只影响标签语言；无论哪种语言，中文字体都保留在栈尾兜底，
    避免数据里的中文列名/分类水平变成方框。
    """
    have = _available()
    en = _FAMILY_SERIF_EN if serif else _FAMILY_SANS_EN
    zh = _FAMILY_SERIF_ZH if serif else _FAMILY_SANS_ZH
    # DejaVu 是"本机什么都没有"时的兜底，必须排到最后。
    # 它没有中文字形、却带 400/700 两档字重，若排在中文之前，
    # 中文粗体标题会先匹配到它（无字形）再落到黑体，而黑体只有单一字重，
    # 于是 matplotlib 报 "Failed to find font weight bold"、标题加粗失效。
    fallback = {"DejaVu Sans", "DejaVu Serif"}
    stack = [f for f in en if f in have and f not in fallback]
    # 中文字体放在英文之后：``lang`` 决定标签用哪种语言，
    # 但数据里难免有中文（列名、分类水平），留一个中文字体才不会画成方框。
    stack += [f for f in zh if f in have and f not in stack]
    stack += [f for f in en if f in have and f in fallback and f not in stack]
    return stack or ["DejaVu Sans"]


def set_font(lang: str | None = None, serif: bool = False, size: float | None = None) -> dict:
    """设置全局字体并返回实际生效的字体栈。

    ``lang``
        ``"zh"``（默认，中英混排）或 ``"en"``（纯英图，中文标签仍需翻译）。
    ``serif``
        用衬线（Times 系），适合正文插图；默认无衬线。
    ``size``
        基础字号，缺省不动。
    """
    global _LANG
    if lang is not None:
        if lang not in ("zh", "en"):
            raise ValueError("lang 只能是 zh 或 en")
        _LANG = lang
    stack = font_stack(_LANG, serif)
    # 关键：font.family 必须**直接是字体名列表**，逐字形回退才生效。
    # 若写成 ["sans-serif"] 再配 font.sans-serif，matplotlib 只取列表第一个可用字体，
    # 汉字仍会变成方框（这是 3.6+ fallback 最容易踩的坑）。
    matplotlib.rcParams["font.family"] = stack
    fam = "serif" if serif else "sans-serif"
    matplotlib.rcParams[f"font.{fam}"] = stack
    matplotlib.rcParams["axes.unicode_minus"] = False
    if size is not None:
        matplotlib.rcParams["font.size"] = float(size)
    return {"lang": _LANG, "serif": serif, "stack": stack}


def set_language(lang: str) -> dict:
    """只切语言，不动衬线/字号。"""
    return set_font(lang=lang)


def get_language() -> str:
    return _LANG


def L(zh: str, en: str, lang: str | None = None) -> str:
    """双语标签：中文环境返回 ``zh``，英文环境返回 ``en``。

    用法::

        ax.set_xlabel(L("随访时间（月）", "Follow-up (months)"))
    """
    use = lang or _LANG
    return en if use == "en" else zh


def bilingual(zh: str, en: str, sep: str = " / ") -> str:
    """中英并排（适合内部汇报图，不需要切换语言）。"""
    return f"{zh}{sep}{en}"
