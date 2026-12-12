"""配色：一个开关控制全库出图的主色序列，语义色单独可换。

为什么需要这一层
----------------
改配图颜色原来要动很多地方：库里有四套互不相同的色板
（``stats.viz`` 7 色、``stats.km`` 6 色、``omics.enrich`` 6 色、``viz`` Okabe-Ito），
另有 150 多处硬编码色值。投稿时期刊要求换配色，只能一个一个文件改，
而且改完容易漏——同一篇文章里 Figure 1 和 Figure 3 的"组 A"变成两个颜色。

这一层把两件事分开：

* **序列色**（多分组、多模型、柱状/折线/散点的第 1、2、3…个颜色）→ 跟主题走
* **语义色**（上调/下调、显著/不显著、参考线/网格）→ 跟语义走，不随主题乱变

前者换主题整体替换，后者用 :func:`semantic` 取，避免"上调红"在某个主题里变成绿色。

用法
----
::

    from kunai_std.core import theme

    theme.use("nature")          # 或 "okabe-ito" / "lancet" / "jama" / "grayscale"
    theme.use(["#123456", "#654321"])   # 也可以直接给色值
    theme.colors(3)              # 取前 3 个颜色
    theme.semantic("up")         # 语义色

    import kunai_std as ks
    plt = ks.core.io.style()     # style() 会把当前主题写进 rcParams

不想改代码时用环境变量：``KUNAI_PALETTE=nature`` 或 ``KUNAI_PALETTE=#111,#222``。

已知边界
--------
主题只影响"按序号取色"的图（分组柱、多模型 ROC、聚类着色等）。图中写死的语义色
（火山图上调红、森林图无效线灰）不受影响，这是有意的——那些颜色表达含义，不是装饰。
"""
from __future__ import annotations

import os
from typing import Any

#: 内置序列色板（前 6–7 色按期刊常用顺序排列）
PALETTES: dict[str, list[str]] = {
    # 默认：原 antd 蓝系，本库历史出图就用它，换主题前保持一致
    "default": ["#2f54eb", "#eb2f96", "#13c2c2", "#fa8c16",
                "#722ed1", "#52c41a", "#8c8c8c"],
    # 色盲友好（Okabe-Ito），红绿色盲也能区分
    "okabe-ito": ["#0072B2", "#D55E00", "#009E73", "#CC79A7",
                  "#E69F00", "#56B4E9", "#000000"],
    # 常见期刊配色（投稿时按目标期刊选，视觉一致性最省事）
    "nature": ["#E64B35", "#4DBBD5", "#00A087", "#3C5488",
               "#F39B7F", "#8491B4", "#91D1C2"],
    "lancet": ["#00468B", "#ED0000", "#42B540", "#0099B4",
               "#925E9F", "#FDAF91", "#AD002A"],
    "jama": ["#374E55", "#DF8F44", "#00A1D5", "#B24745",
             "#79AF97", "#6A6599", "#80796B"],
    "nejm": ["#BC3C29", "#0072B5", "#E18727", "#20854E",
             "#7876B1", "#6F99AD", "#FFDC91"],
    # 黑白打印：灰度递进，投稿要求"黑白可辨"时用
    "grayscale": ["#1a1a1a", "#4d4d4d", "#737373", "#999999",
                  "#b3b3b3", "#cccccc", "#e6e6e6"],
}

#: 语义色：表达含义而非装饰，默认不随主题改变
SEMANTIC: dict[str, str] = {
    "up": "#d4380d",        # 上调 / 升高 / 正相关（医学惯例：暖色为增）
    "down": "#2f54eb",      # 下调 / 降低 / 负相关
    "neutral": "#bfbfbf",   # 不显著 / 无差异
    "ref": "#8c8c8c",       # 参考线、阈值线
    "grid": "#e8e8e8",      # 网格
    "highlight": "#faad14",  # 强调（当前最优、选中点）
    "na": "#f0f0f0",        # 缺失
}

#: 语义色的深色模式（深底图纸/PPT 用）
SEMANTIC_DARK: dict[str, str] = {
    "up": "#ff7875", "down": "#69b1ff", "neutral": "#8c8c8c",
    "ref": "#595959", "grid": "#303030", "highlight": "#ffc53d", "na": "#434343",
}

_current: dict[str, Any] = {"name": "default", "colors": list(PALETTES["default"]),
                            "semantic": dict(SEMANTIC)}
#: ``theme.use()`` 时要同步更新的模块级变量（各模块 import 时登记）
_BINDINGS: list[tuple[dict, str]] = []


def register(namespace: dict, key: str = "PALETTE") -> None:
    """让某个模块的 ``PALETTE`` 常量跟随主题切换。

    各绘图模块在文件末尾调用一次即可，``use()`` 时会把新色板写回这些变量，
    所以旧代码里 ``PALETTE[i % len(PALETTE)]`` 的写法不用改。
    """
    if (namespace, key) not in _BINDINGS:
        _BINDINGS.append((namespace, key))


def available() -> dict[str, int]:
    """可用主题 → 颜色数。"""
    return {k: len(v) for k, v in PALETTES.items()}


def _parse(spec: str) -> list[str] | None:
    """``"#111,#222"`` → 色值列表；不是色值时返回 None（当主题名处理）。"""
    parts = [p.strip() for p in spec.split(",") if p.strip()]
    if parts and all(p.startswith("#") and len(p) in (4, 7) for p in parts):
        return parts
    return None


def use(name: str | list[str] | tuple[str, ...] | None = None,
        semantic: dict[str, str] | None = None) -> dict:
    """切换主题（全局生效，影响之后绘制的图）。

    参数
    ----
    name
        内置主题名、色值列表，或 ``None``（读环境变量 ``KUNAI_PALETTE``，再退回 ``default``）。
    semantic
        覆盖语义色，例如 ``{"up": "#c00", "down": "#06c"}``；只传要改的键。
    """
    spec = name if name is not None else os.environ.get("KUNAI_PALETTE") or "default"
    if isinstance(spec, (list, tuple)):
        colors = [str(c) for c in spec]
        label = f"custom({len(colors)})"
    else:
        colors = _parse(str(spec))
        if colors is None:
            key = str(spec).strip().lower()
            if key in PALETTES:
                colors = list(PALETTES[key])
                label = key
            else:
                # 也可能是 matplotlib colormap 名（原平台 display.colors 常写
                # Set1 / viridis / gist_yarg），展开成离散色
                try:
                    colors = from_cmap(str(spec).strip())
                    label = f"cmap:{key}"
                except KeyError:
                    raise KeyError(
                        f"没有主题 {spec!r}；可用：{sorted(PALETTES)}"
                        f"（或给 #RRGGBB 列表、colormap 名，或设 KUNAI_PALETTE）") from None
        else:
            label = f"custom({len(colors)})"

    _current["name"] = label
    _current["colors"] = colors
    if semantic:
        unknown = [k for k in semantic if k not in SEMANTIC]
        if unknown:
            raise KeyError(f"未知语义色 {unknown}；可用：{sorted(SEMANTIC)}")
        _current["semantic"] = {**SEMANTIC, **semantic}
    for ns, key in _BINDINGS:
        ns[key] = colors
    return current()


def palette() -> list[str]:
    """当前序列色。"""
    return list(_current["colors"])


def colors(n: int = 1, offset: int = 0) -> list[str]:
    """取 ``n`` 个颜色（超出长度时循环，保证任何分组数都有色可用）。"""
    if n <= 0:
        return []
    pal = _current["colors"]
    return [pal[(offset + i) % len(pal)] for i in range(n)]


def color(index: int = 0) -> str:
    """取单个颜色。"""
    return colors(1, offset=index)[0]


def semantic(key: str) -> str:
    """语义色：``up`` / ``down`` / ``neutral`` / ``ref`` / ``grid`` / ``highlight`` / ``na``。"""
    try:
        return _current["semantic"][key]
    except KeyError as exc:
        raise KeyError(f"未知语义色 {key!r}；可用：{sorted(_current['semantic'])}") from exc


def dark(on: bool = True) -> dict:
    """切到深色语义色（PPT/深底展板用），不改序列色。"""
    _current["semantic"] = dict(SEMANTIC_DARK if on else SEMANTIC)
    return current()


def current() -> dict:
    """当前主题快照，便于写进报告以便复现。"""
    return {"name": _current["name"], "colors": list(_current["colors"]),
            "semantic": dict(_current["semantic"])}


def apply(plt=None) -> Any:
    """把当前主题写进 matplotlib rcParams（``style()`` 内部会调用）。

    设置 ``axes.prop_cycle`` 后，未显式指定颜色的 ``plot/scatter`` 会自动按主题循环；
    显式取色的图（本库多数如此）由 :func:`colors` 与各模块 ``PALETTE`` 负责。
    """
    if plt is None:
        import matplotlib.pyplot as plt  # 延迟导入：本模块自身保持零依赖

    from cycler import cycler

    plt.rcParams["axes.prop_cycle"] = cycler(color=palette())
    plt.rcParams["axes.edgecolor"] = "#333333"
    plt.rcParams["grid.color"] = semantic("grid")
    plt.rcParams["lines.color"] = palette()[0] if palette() else "#333333"
    return plt


def describe() -> str:
    """一句话说明当前主题（写进图注或 run 记录）。"""
    return f"palette={_current['name']} ({len(_current['colors'])} 色)"


# ---------------------------------------------------------------------------
# 从配置文件读配色（对齐原平台的 display.colors 习惯）
# ---------------------------------------------------------------------------
#: 认这些键：原平台是 ``display.colors``（扁平键，不是嵌套），本库同时接受几种写法
CONFIG_KEYS = ("display.colors", "display.color", "colors", "palette", "配色")


def _to_hex(c) -> str:
    """matplotlib 颜色（tuple/名称）→ #RRGGBB。"""
    from matplotlib.colors import to_hex

    return to_hex(c, keep_alpha=False)


def from_cmap(name: str, n: int = 7) -> list[str]:
    """取 matplotlib colormap 的前 ``n`` 个颜色。

    原平台的 ``display.colors`` 可以直接写 ``Set1`` / ``viridis`` / ``gist_yarg``，
    这类值不是 hex 列表，需要展开。定性色板（Set1/Set2/tab10）按自身颜色顺序取，
    连续色板（viridis/Blues）等距采样——后者用在分组上会难分辨，只建议用于热图。
    """
    from matplotlib import colormaps

    try:
        cmap = colormaps[name]
    except KeyError as exc:
        raise KeyError(
            f"没有名为 {name!r} 的 colormap；可用：{sorted(colormaps)[:12]}…"
        ) from exc
    if hasattr(cmap, "colors") and len(cmap.colors) >= 3:
        return [_to_hex(c) for c in cmap.colors][:n]
    if n == 1:
        return [_to_hex(cmap(0.5))]
    return [_to_hex(cmap(i / (n - 1))) for i in range(n)]


def from_config(cfg: dict | str | "os.PathLike") -> dict:
    """按配置里的配色字段切换主题。

    支持三种来源，写法与原平台的 ``config.yaml`` 对齐::

        display.colors: Set1                                   # colormap 名
        display.colors: ['#1021F8', '#CE3E3A', '#60D830']      # hex 列表
        palette: nature                                        # 本库内置主题名

    ``cfg`` 可以是 dict、yaml/json 路径，也可以是已解析的配置对象。
    """
    import json
    from pathlib import Path

    if isinstance(cfg, (str, os.PathLike)):
        path = Path(cfg)
        if not path.exists():
            raise FileNotFoundError(f"配置文件不存在：{path}")
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() in (".yaml", ".yml"):
            try:
                import yaml  # 可选依赖：没有 yaml 时给出明确提示
            except ImportError as exc:
                raise ImportError("读 yaml 需要 PyYAML：pip install pyyaml；"
                                  "或把配色写成 json / 直接传 dict") from exc
            data = yaml.safe_load(text) or {}
        else:
            data = json.loads(text)
    else:
        data = cfg or {}

    spec = None
    for key in CONFIG_KEYS:
        if key in data and data[key]:
            spec = data[key]
            break
    if spec is None:
        raise KeyError(f"配置里没有配色字段（认这些键：{list(CONFIG_KEYS)}）")

    if isinstance(spec, (list, tuple)):
        return use([str(c) for c in spec])
    text = str(spec).strip()
    # 形如 "['#1021F8', '#CE3E3A']" 的字符串（从 yaml 单行里抠出来的）先抽 hex
    if text.startswith("["):
        import re

        cols = re.findall(r"#[0-9a-fA-F]{3,6}", text)
        if cols:
            return use(cols)
    if text in PALETTES or _parse(text) is not None:
        return use(text)
    # 既不是内置主题也不是 hex 列表 → 当 colormap 名处理
    return use(from_cmap(text, n=int(data.get("display.color_n", 7))))


def save(path: str | os.PathLike, key: str = "display.colors") -> str:
    """把当前配色写进配置文件（与方案一起存档，换机器出图颜色不变）。"""
    import json
    from pathlib import Path

    p = Path(path)
    payload = {key: palette()}
    if p.suffix.lower() in (".yaml", ".yml"):
        lines = [f"# 由 kunai_std.core.theme.save() 生成：{describe()}",
                 f"{key}: [{', '.join(repr(c) for c in palette())}]"]
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    else:
        p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(p)
