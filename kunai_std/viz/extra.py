"""地图与其它类图：词云、中国地图、世界地图、弦图、三元图、动态图。

为什么单独一个模块
------------------
前两批（``gallery`` / ``advanced``）的共同点是"一张表 + 列映射"；这一批的六张图各有
自己的额外输入：地图要边界文件、词云要词频、弦图要流向、动态图要时间轴。它们的
实现方式也与常规图不同（地理投影、文字装箱、贝塞尔缎带、逐帧动画），混进前两个
模块会把那里最常用的分支撑得读不下去。

合规说明（重要）
----------------
* 中国地图底图为阿里云 DataV 省级边界（国内来源，含台湾省、香港、澳门与南海诸岛），
  并附南海诸岛小图；正式发表仍需按《地图管理条例》使用自然资源部标准地图并标注
  审图号 —— 图注里已写明这一点，不省略。
* 世界地图底图为 Natural Earth 1:110m。该数据把台湾单列为一个要素，本模块在绘图前
  把它并入中国（同色、同值），避免出现"两个中国"的错误表达。

依赖
----
只用 numpy/pandas/matplotlib/Pillow（Pillow 用于导出 GIF）。词云不依赖 ``wordcloud``：
用 Archimedean 螺旋做文字装箱，40 个词几百次碰撞检测即可完成，不值得为此多装一个
带 C 扩展的包；弦图不用 ``mne``/``pycirclize``，缎带用 ``Path`` 手写。
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.patches import PathPatch, Polygon
from matplotlib.path import Path as MplPath

from ..core.io import style
from ..core.result import Result
from ..core.validate import require_columns
from .gallery import _colors, _label_col, _need

__all__ = ["extra", "KINDS", "KIND_NAMES"]

KIND_NAMES: dict[str, str] = {
    "umap": "单细胞 UMAP",
    "oncoplot": "突变热图（Oncoplot）",
    "manhattan": "曼哈顿图",
    "tree": "进化树",
    "wordcloud": "词云",
    "china_map": "中国地图",
    "world_map": "世界地图",
    "chord": "弦图",
    "ternary": "三元图",
    "animate": "动态条形图",
}

KINDS: list[str] = list(KIND_NAMES)
_HANDLERS: dict = {}
_DATA_DIR = Path(__file__).resolve().parent / "data"

#: 世界地图里必须并入中国的要素（Natural Earth 把台湾单列）
_MERGE_INTO_CHINA = {"taiwan"}

#: 常见国家的中文名 → Natural Earth 名称（只收高频，未命中时按英文原样匹配）
_CN_COUNTRY = {
    "中国": "China", "美国": "United States of America", "日本": "Japan", "德国": "Germany",
    "法国": "France", "英国": "United Kingdom", "意大利": "Italy", "西班牙": "Spain",
    "加拿大": "Canada", "澳大利亚": "Australia", "巴西": "Brazil", "俄罗斯": "Russia",
    "印度": "India", "韩国": "South Korea", "朝鲜": "North Korea", "墨西哥": "Mexico",
    "印度尼西亚": "Indonesia", "土耳其": "Turkey", "沙特阿拉伯": "Saudi Arabia",
    "南非": "South Africa", "埃及": "Egypt", "尼日利亚": "Nigeria", "阿根廷": "Argentina",
    "波兰": "Poland", "泰国": "Thailand", "越南": "Vietnam", "菲律宾": "Philippines",
    "马来西亚": "Malaysia", "新加坡": "Singapore", "巴基斯坦": "Pakistan",
    "孟加拉国": "Bangladesh", "伊朗": "Iran", "伊拉克": "Iraq", "以色列": "Israel",
    "瑞典": "Sweden", "挪威": "Norway", "丹麦": "Denmark", "芬兰": "Finland",
    "荷兰": "Netherlands", "比利时": "Belgium", "瑞士": "Switzerland", "奥地利": "Austria",
    "葡萄牙": "Portugal", "希腊": "Greece", "新西兰": "New Zealand", "智利": "Chile",
    "哥伦比亚": "Colombia", "秘鲁": "Peru", "乌克兰": "Ukraine", "哈萨克斯坦": "Kazakhstan",
}


def _plt():
    return style()


def _chart(kind: str):
    def deco(fn):
        _HANDLERS[kind] = fn
        return fn

    return deco


def _finish(fig, kind: str, note: str, **meta) -> Result:
    plt = _plt()
    name = KIND_NAMES.get(kind, kind)
    res = Result.create(name, None, **meta)
    res.add_figure(fig, kind)
    plt.close(fig)
    res.add_text(note or f"已生成{name}。")
    res.save()
    return res


# ---------------------------------------------------------------------------
# 词云
# ---------------------------------------------------------------------------
@_chart("wordcloud")
def _wordcloud(plt, df, p):
    """词云：字号∝频次，螺旋装箱避免重叠（不依赖 wordcloud 包）。"""
    word_col = _need(p, "label", "词云")
    freq_col = p.get("value")
    require_columns(df, [word_col] + ([freq_col] if freq_col else []), "词云")
    d = pd.DataFrame({"w": _label_col(df, word_col)})
    d["f"] = pd.to_numeric(df[freq_col], errors="coerce") if freq_col else 1.0
    d = d.dropna(subset=["f"])
    d = d[d["f"] > 0].groupby("w", as_index=False)["f"].sum()
    d = d.nlargest(max(10, int(p.get("top") or 60)), "f")
    if d.empty:
        raise ValueError("没有可用的词频：请选一列词、一列频次")
    # 这里的 W/H 同时是画布尺寸和数据坐标（1 unit = 1 inch），字号是 pt 绝对值。
    # 若画布事后被 Result._fit_page 缩到 6.3 inch 而坐标系仍是 7.2，文字会相对变大、
    # 直接溢出右边界。所以从源头就按 6.3 排布（与 core.result.MAX_W_IN 一致）。
    W, H = 6.3, 4.3
    fig, ax = plt.subplots(figsize=(W, H))
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.set_aspect("equal")
    ax.axis("off")
    # 一个不可见的整幅矩形：否则 bbox_inches="tight" 会把只有几个词的小图裁到中心，
    # 出图变成"满屏两个词"。
    ax.add_patch(Polygon([(0, 0), (W, 0), (W, H), (0, H)], closed=True,
                         facecolor="none", edgecolor="none"))
    fig.subplots_adjust(left=0, right=1, top=1, bottom=0)
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    fmax, fmin = float(d["f"].max()), float(d["f"].min())
    words, used = [], 0
    for _, row in d.iterrows():
        share = (row["f"] - fmin) / (fmax - fmin) if fmax > fmin else .6
        fs = 8 + 30 * float(np.sqrt(share))
        t = ax.text(0, 0, str(row["w"]), fontsize=fs, alpha=0)
        bb = t.get_window_extent(renderer)
        p0, p1 = inv.transform((0, 0)), inv.transform((bb.width, bb.height))
        t.remove()
        w, h = p1[0] - p0[0], p1[1] - p0[1]
        if w > W * .94 or h > H * .84:
            continue
        pos = _place_word(words, w, h, W, H)
        if pos is None:
            continue
        words.append((pos[0], pos[1], w, h))
        ax.text(pos[0], pos[1], str(row["w"]), fontsize=fs, ha="left", va="bottom",
                color=_colors(len(d))[used % len(_colors(len(d)))], fontweight="bold")
        used += 1
    if not words:
        raise ValueError("词太长放不下，减少词数或改用更短的词")
    note = (f"共 {used} 个词（原表 {len(d)} 个，放不下的自动跳过），字号∝频次平方根；"
            "按阿基米德螺旋装箱排版，词间不重叠。")
    return fig, note


def _place_word(placed: list, w: float, h: float, W: float, H: float):
    """阿基米德螺旋找一个不与已放置文字重叠的位置；放不下返回 None。"""
    cx, cy = W / 2, H / 2
    pad = .01
    for k in range(1, 3000):
        r = .022 * k ** .62
        if r > max(W, H):
            break
        th = k * .42
        x = cx + r * np.cos(th) - w / 2
        y = cy + r * np.sin(th) * .62 - h / 2
        if x < .01 or y < .01 or x + w > W - .01 or y + h > H - .01:
            continue
        box = (x - pad, y - pad, w + 2 * pad, h + 2 * pad)
        if any(not (box[0] + box[2] <= b[0] or b[0] + b[2] <= box[0]
                    or box[1] + box[3] <= b[1] or b[1] + b[3] <= box[1]) for b in placed):
            continue
        return x, y
    return None


# ---------------------------------------------------------------------------
# 地图：投影与几何
# ---------------------------------------------------------------------------
@lru_cache(maxsize=4)
def _load_geo(name: str) -> dict:
    path = _DATA_DIR / name
    if not path.exists():
        raise ValueError(f"缺少内置边界文件：{path.name}")
    return json.loads(path.read_text(encoding="utf-8"))


def _albers(lon, lat, lon0=105.0, lat0=36.0, sp1=25.0, sp2=47.0):
    """球面 Albers 等积投影（中国常用参数）。"""
    lam, phi = np.radians(lon), np.radians(lat)
    lam0, phi0 = np.radians(lon0), np.radians(lat0)
    p1, p2 = np.radians(sp1), np.radians(sp2)
    n = (np.sin(p1) + np.sin(p2)) / 2
    c = np.cos(p1) ** 2 + 2 * n * np.sin(p1)
    rho = np.sqrt(np.maximum(c - 2 * n * np.sin(phi), 0)) / n
    rho0 = np.sqrt(c - 2 * n * np.sin(phi0)) / n
    theta = n * (lam - lam0)
    return rho * np.sin(theta), rho0 - rho * np.cos(theta)


def _rings(geom: dict) -> list[list]:
    """把 Polygon / MultiPolygon 统一成"每个面一条外环"的列表。"""
    if not geom:
        return []
    t, coords = geom.get("type"), geom.get("coordinates") or []
    if t == "Polygon":
        return [coords[0]] if coords else []
    if t == "MultiPolygon":
        return [poly[0] for poly in coords if poly]
    return []


def _project_ring(ring, proj):
    arr = np.asarray(ring, dtype=float)
    if arr.ndim != 2 or arr.shape[0] < 3:
        return None
    return proj(arr[:, 0], arr[:, 1])


def _norm_prov(name: str) -> str:
    """省名归一：去掉 省/市/自治区/特别行政区，便于用户只写"北京"。"""
    s = str(name).strip()
    for suf in ("维吾尔自治区", "壮族自治区", "回族自治区", "特别行政区", "自治区", "省", "市"):
        if s.endswith(suf):
            return s[: -len(suf)]
    return s


def _draw_features(ax, feats, color_of, proj, edge="#ffffff", lw=.45, lim=None):
    for f in feats:
        c = color_of(f)
        for ring in _rings(f.get("geometry")):
            xy = _project_ring(ring, proj)
            if xy is None:
                continue
            ax.add_patch(Polygon(np.column_stack(xy), closed=True, facecolor=c,
                                 edgecolor=edge, linewidth=lw))


# ---------------------------------------------------------------------------
# 中国地图
# ---------------------------------------------------------------------------
@_chart("china_map")
def _china_map(plt, df, p):
    """中国省级填色图：省份名按"去掉后缀"匹配，附南海诸岛小图。"""
    name_col = _need(p, "label", "中国地图")
    val_col = p.get("value")
    require_columns(df, [name_col] + ([val_col] if val_col else []), "中国地图")
    d = pd.DataFrame({"n": _label_col(df, name_col)})
    d["v"] = pd.to_numeric(df[val_col], errors="coerce") if val_col else 1.0
    d = d.dropna(subset=["v"])
    values = {_norm_prov(k): float(v) for k, v in zip(d["n"], d["v"], strict=False)}
    geo = _load_geo("china_provinces.geojson")
    feats = geo["features"]
    names = {_norm_prov(f["properties"].get("name") or "") for f in feats}
    hit = sum(1 for k in values if k in names)
    if hit == 0:
        raise ValueError(f"{name_col} 里没有一个省份能匹配边界数据，示例："
                         f"{'、'.join(sorted(n for n in names if n)[:5])}")

    from matplotlib import colormaps
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import Normalize

    vmin, vmax = float(d["v"].min()), float(d["v"].max())
    if vmax == vmin:
        vmax = vmin + 1
    norm = Normalize(vmin=vmin, vmax=vmax)
    cmap = colormaps[p.get("cmap") or "YlGnBu"]
    missing = "#e8ebf2"

    def color_of(f):
        key = _norm_prov(f["properties"].get("name") or "")
        v = values.get(key)
        return missing if v is None else cmap(norm(v))

    fig, ax = plt.subplots(figsize=(6.4, 5.2))
    # 主图只画省级行政区；南海诸岛与九段线单独放进右下角小图。
    # 若把诸岛一并画进主图，整体范围会被拉到北纬 3°，大陆部分被压到上面一小块。
    prov = [f for f in feats if (f["properties"].get("name") or "").strip()]
    islands = [f for f in feats if not (f["properties"].get("name") or "").strip()]
    _draw_features(ax, prov, color_of, _albers, edge="#ffffff", lw=.5)
    ax.set_aspect("equal")
    ax.axis("off")
    # 必须显式 autoscale：patch 刚 add 上去时 get_xlim 还是默认的 (0,1)，
    # 直接按它扩 2% 会把视窗锁在左下角一小块（第一次跑就踩了这个坑）。
    ax.autoscale(enable=True, tight=True)
    ax.margins(.02)

    if islands:
        inset = ax.inset_axes([0.80, 0.02, 0.185, 0.32])
        _draw_features(inset, islands, lambda _f: "#c9d4e6", _albers,
                       edge="#5b6472", lw=.6)
        xs, ys = _albers(np.array([106.0, 123.0, 106.0, 123.0]),
                         np.array([2.0, 2.0, 23.5, 23.5]))
        inset.set_xlim(float(np.min(xs)), float(np.max(xs)))
        inset.set_ylim(float(np.min(ys)), float(np.max(ys)))
        inset.set_xticks([])
        inset.set_yticks([])
        inset.set_facecolor("#f7f9fc")
        for s in inset.spines.values():
            s.set_edgecolor("#9aa4b5")
            s.set_linewidth(.7)
        inset.set_title("南海诸岛", fontsize=7, pad=2)

    sm = ScalarMappable(norm=norm, cmap=cmap)
    cb = fig.colorbar(sm, ax=ax, shrink=.55, pad=.01)
    cb.set_label(val_col or "数值", fontsize=8)
    fig.tight_layout()
    note = (f"匹配到 {hit}/{len(values)} 个地区（按省名去后缀匹配），未匹配的填灰；"
            f"取值范围 {vmin:.2f}–{vmax:.2f}。底图：阿里云 DataV 省级边界（含台湾、港澳与"
            "南海诸岛小图）；正式发表请改用自然资源部标准地图并标注审图号。")
    return fig, note


# ---------------------------------------------------------------------------
# 世界地图
# ---------------------------------------------------------------------------
@_chart("world_map")
def _world_map(plt, df, p):
    """世界国家填色图：中文国名自动映射，台湾要素并入中国后同色显示。"""
    name_col = _need(p, "label", "世界地图")
    val_col = p.get("value")
    require_columns(df, [name_col] + ([val_col] if val_col else []), "世界地图")
    d = pd.DataFrame({"n": _label_col(df, name_col)})
    d["v"] = pd.to_numeric(df[val_col], errors="coerce") if val_col else 1.0
    d = d.dropna(subset=["v"])
    values = {}
    for k, v in zip(d["n"], d["v"], strict=False):
        key = _CN_COUNTRY.get(str(k).strip(), str(k).strip())
        values[key.lower()] = float(v)

    geo = _load_geo("world_countries.geojson")
    feats = geo["features"]

    # Natural Earth 把台湾单列为要素：这里并入中国（取中国的值，避免"两个中国"）
    taiwan_keys = {"taiwan"}
    china_val = values.get("china")

    def val_of(f):
        nm = (f["properties"].get("name") or "").strip().lower()
        if nm in _MERGE_INTO_CHINA:
            return china_val
        return values.get(nm)

    from matplotlib import colormaps
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import Normalize

    vals = [v for k, v in values.items() if k not in taiwan_keys]
    if not vals:
        raise ValueError(f"{name_col} 里没有国家能匹配（示例：China、Japan、Brazil）")
    vmin, vmax = float(min(vals)), float(max(vals))
    if vmax == vmin:
        vmax = vmin + 1
    norm = Normalize(vmin=vmin, vmax=vmax)
    cmap = colormaps[p.get("cmap") or "YlOrRd"]
    missing = "#eef1f6"

    def color_of(f):
        v = val_of(f)
        return missing if v is None else cmap(norm(v))

    def proj(lon, lat):
        return np.asarray(lon, dtype=float), np.asarray(lat, dtype=float)

    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    _draw_features(ax, feats, color_of, proj, edge="#ffffff", lw=.35)
    ax.set_xlim(-180, 180)
    ax.set_ylim(-58, 86)
    ax.set_aspect(1.15)
    ax.axis("off")
    sm = ScalarMappable(norm=norm, cmap=cmap)
    cb = fig.colorbar(sm, ax=ax, shrink=.6, pad=.01)
    cb.set_label(val_col or "数值", fontsize=8)
    fig.tight_layout()
    hit = sum(1 for f in feats if val_of(f) is not None)
    note = (f"{hit} 个国家/地区有数据，未匹配的填浅灰；中文国名自动映射为英文名。"
            "底图：Natural Earth 1:110m，台湾要素已并入中国同色显示；"
            "中文标注与正式发表仍须以自然资源部标准地图为准（示意底图，不用于边界主张）。")
    return fig, note


# ---------------------------------------------------------------------------
# 弦图
# ---------------------------------------------------------------------------
@_chart("chord")
def _chord(plt, df, p):
    """弦图：节点按总量排布在圆周，缎带宽度＝流量。"""
    src = _need(p, "x", "弦图")
    dst = _need(p, "y", "弦图")
    val = _need(p, "value", "弦图")
    require_columns(df, [src, dst, val], "弦图")
    d = pd.DataFrame({"s": _label_col(df, src), "t": _label_col(df, dst),
                      "v": pd.to_numeric(df[val], errors="coerce")}).dropna()
    d = d[d["v"] > 0]
    if d.empty:
        raise ValueError("流向表没有正数流量")
    totals = (pd.concat([d.groupby("s")["v"].sum(), d.groupby("t")["v"].sum()], axis=1)
              .fillna(0).sum(axis=1).sort_values(ascending=False))
    nodes = list(totals.index)
    idx = {n: i for i, n in enumerate(nodes)}
    gap = np.radians(1.6)
    total = float(totals.sum())
    span = 2 * np.pi - gap * len(nodes)
    # 每个节点分到一段弧，内部再按流量切分子弧
    start, arcs = {}, {}
    cursor = np.pi / 2
    for n in nodes:
        width = span * float(totals[n]) / total
        start[n] = cursor
        arcs[n] = [cursor, cursor + width]
        cursor += width + gap
    out_ptr = {n: arcs[n][0] for n in nodes}
    in_ptr = {n: arcs[n][0] for n in nodes}

    fig, ax = plt.subplots(figsize=(5.8, 5.4))
    colors = {n: _colors(len(nodes))[i % len(_colors(len(nodes)))]
              for i, n in enumerate(nodes)}
    R, w = 1.0, .085
    for _, row in d.sort_values("v", ascending=False).iterrows():
        s, t, v = row["s"], row["t"], float(row["v"])
        a0 = out_ptr[s]
        a1 = a0 + span * v / total
        out_ptr[s] = a1
        b0 = in_ptr[t]
        b1 = b0 + span * v / total
        in_ptr[t] = b1
        ax.add_patch(_ribbon(a0, a1, b0, b1, R - w, colors[s], alpha=.55))
        ax.add_patch(_ribbon(a0, a1, b0, b1, R - w, colors[t], alpha=.18))
    # 节点弧
    for n in nodes:
        a0, a1 = arcs[n]
        th = np.linspace(a0, a1, 60)
        outer = np.column_stack([np.cos(th) * R, np.sin(th) * R])
        inner = np.column_stack([np.cos(th) * (R - w * 1.9), np.sin(th) * (R - w * 1.9)])[::-1]
        ax.add_patch(Polygon(np.vstack([outer, inner]), closed=True, facecolor=colors[n],
                             edgecolor="none"))
        mid = (a0 + a1) / 2
        ha = "left" if np.cos(mid) >= 0 else "right"
        upright = abs(np.cos(mid)) < .5
        ax.text((R + .07) * np.cos(mid), (R + .07) * np.sin(mid),
                f"{n}（{totals[n]:,.0f}）", ha=ha, va="center", fontsize=8,
                rotation=np.degrees(mid) if upright else 0,
                rotation_mode="anchor" if upright else "default")
    ax.set_xlim(-1.45, 1.45)
    ax.set_ylim(-1.35, 1.35)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout()
    note = (f"{len(nodes)} 个节点、{len(d)} 条流向；缎带宽度正比于流量，"
            f"节点括号内为该节点总量，总流量 {total:,.0f}。")
    return fig, note


def _ribbon(a0, a1, b0, b1, r, color, alpha=.5):
    """两条弧之间的贝塞尔缎带（控制点压在圆心，得到平滑的"弦"）。"""
    n = 24
    ta = np.linspace(a0, a1, n)
    tb = np.linspace(b0, b1, n)
    pa = np.column_stack([np.cos(ta) * r, np.sin(ta) * r])
    pb = np.column_stack([np.cos(tb) * r, np.sin(tb) * r])
    verts = list(pa) + [(0, 0), (0, 0), tuple(pb[0])] + list(pb[1:]) + [(0, 0), (0, 0), tuple(pa[0])]
    codes = ([MplPath.MOVETO] + [MplPath.LINETO] * (n - 1)
             + [MplPath.CURVE4] * 3 + [MplPath.LINETO] * (n - 1) + [MplPath.CURVE4] * 3)
    return PathPatch(MplPath(verts, codes), facecolor=color, edgecolor="none", alpha=alpha)


# ---------------------------------------------------------------------------
# 三元图
# ---------------------------------------------------------------------------
@_chart("ternary")
def _ternary(plt, df, p):
    """三元图：三个成分（自动归一到 100）在等边三角形内定位。"""
    cols = [c for c in (p.get("cols") or []) if c]
    if len(cols) != 3:
        raise ValueError("三元图需要正好 3 个成分列（和为 100 或会自动归一）")
    require_columns(df, cols, "三元图")
    mat = df[cols].apply(pd.to_numeric, errors="coerce").dropna()
    mat = mat[(mat > 0).all(axis=1)]
    if len(mat) < 3:
        raise ValueError("三个成分都为正的样本不足 3 例")
    share = mat.div(mat.sum(axis=1), axis=0).to_numpy()
    by = p.get("by")
    h = np.sqrt(3) / 2
    vA, vB, vC = np.array([0, 0]), np.array([1, 0]), np.array([.5, h])
    pts = share @ np.vstack([vA, vB, vC])

    fig, ax = plt.subplots(figsize=(5.4, 4.9))
    for t in np.arange(.2, 1.0, .2):
        for a, b in _ternary_grid(t):
            ax.plot([a[0], b[0]], [a[1], b[1]], color="#e6ebf4", linewidth=.7, zorder=0)
    ax.add_patch(Polygon([vA, vB, vC], closed=True, fill=False, edgecolor="#9aa4b5", linewidth=1.1))
    if by:
        groups = _label_col(df.loc[mat.index], by).to_numpy()
        levels = list(dict.fromkeys(groups))[:8]
        for i, g in enumerate(levels):
            m = groups == g
            ax.scatter(pts[m, 0], pts[m, 1], s=26, color=_colors(len(levels))[i],
                       alpha=.8, edgecolors="white", linewidths=.4, label=str(g))
        ax.legend(frameon=False, fontsize=8, loc="upper right", bbox_to_anchor=(1.16, 1.02))
    else:
        ax.scatter(pts[:, 0], pts[:, 1], s=26, color=_colors(1)[0], alpha=.8,
                   edgecolors="white", linewidths=.4)
    for txt, pt, dx, dy, ha, va in (
        (cols[0], vA, 0, -.075, "center", "top"),
        (cols[1], vB, 0, -.075, "center", "top"),
        (cols[2], vC, 0, .045, "center", "bottom"),
    ):
        ax.text(pt[0] + dx, pt[1] + dy, txt, ha=ha, va=va, fontsize=9.5)
    for t in np.arange(.2, 1.0, .2):
        # 三条轴各自标刻度：底边＝b、左边＝a、右边＝c（值都是该成分的百分比）
        pb = _bary(1 - t, t, 0)            # 底边：b 从左到右增大
        ax.text(pb[0], pb[1] - .035, f"{int(round(t * 100))}", fontsize=6.4,
                color="#9aa4b5", ha="center", va="top")
        pa = _bary(t, 0, 1 - t)            # 左边：a 从下到上减小
        ax.text(pa[0] - .022, pa[1], f"{int(round(t * 100))}", fontsize=6.4,
                color="#9aa4b5", ha="right", va="center")
        pc = _bary(0, 1 - t, t)            # 右边：c 从下到上增大
        ax.text(pc[0] + .022, pc[1], f"{int(round(t * 100))}", fontsize=6.4,
                color="#9aa4b5", ha="left", va="center")
    ax.set_xlim(-.13, 1.13)
    ax.set_ylim(-.13, h + .10)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout()
    note = (f"{len(cols)} 个成分各自归一到 100 后在三角形内定位；"
            f"n={len(mat)}" + (f"，按 {by} 着色" if by else "") +
            "。刻度为各轴的百分比线（20% 一档）。")
    return fig, note


def _bary(a, b, c):
    """重心坐标 → 平面坐标（a 左下、b 右下、c 顶点，a+b+c=1）。"""
    h = np.sqrt(3) / 2
    return np.array([b + c * .5, c * h]) / max(a + b + c, 1e-9)


def _ternary_grid(t: float):
    """三条百分比网格线：a=t、b=t、c=t。"""
    return [
        (_bary(t, 0, 1 - t), _bary(t, 1 - t, 0)),
        (_bary(0, t, 1 - t), _bary(1 - t, t, 0)),
        (_bary(1 - t, 0, t), _bary(0, 1 - t, t)),
    ]


# ---------------------------------------------------------------------------
# 动态图
# ---------------------------------------------------------------------------
@_chart("animate")
def _animate(plt, df, p):
    """动态条形图（条形竞赛）：按时间逐帧导出 GIF，同时留一张末帧 PNG。"""
    from matplotlib.animation import FuncAnimation, PillowWriter

    period = _need(p, "x", "动态条形图")
    cat = _need(p, "label", "动态条形图")
    val = _need(p, "value", "动态条形图")
    require_columns(df, [period, cat, val], "动态条形图")
    d = pd.DataFrame({"t": _label_col(df, period), "c": _label_col(df, cat),
                      "v": pd.to_numeric(df[val], errors="coerce")}).dropna()
    if d.empty:
        raise ValueError("没有可用数据")
    periods = list(dict.fromkeys(d["t"]))
    if len(periods) < 2:
        raise ValueError("动态图至少需要 2 个时间点")
    cats = list(dict.fromkeys(d["c"]))
    table = d.pivot_table(index="t", columns="c", values="v", aggfunc="sum").reindex(periods)
    table = table.reindex(columns=cats).fillna(0)

    n_show = max(3, int(p.get("top") or 8))
    colors = {c: _colors(len(cats))[i % len(_colors(len(cats)))] for i, c in enumerate(cats)}
    fig, ax = plt.subplots(figsize=(5.8, max(3.0, .36 * min(n_show, len(cats)) + 1.6)))
    vmax = float(table.to_numpy().max()) or 1.0
    vmax *= 1.22

    def draw(frame: int):
        ax.clear()
        row = table.loc[periods[frame]].sort_values(ascending=False)
        top = row.head(n_show)[::-1]
        ax.barh(top.index, top.to_numpy(), color=[colors[c] for c in top.index],
                height=.66, edgecolor="white")
        for i, v in enumerate(top.to_numpy()):
            ax.text(v + vmax * .012, i, f"{v:,.0f}", va="center", fontsize=8)
        ax.set_xlim(0, vmax)
        ax.set_xlabel(val, fontsize=8.5)
        ax.set_title(f"{periods[frame]}", fontsize=12, loc="left")
        ax.tick_params(labelsize=8)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.grid(axis="x", color="#eef1f7", linewidth=.7)
        ax.set_axisbelow(True)

    anim = FuncAnimation(fig, draw, frames=len(periods), interval=600)
    res = Result.create(KIND_NAMES["animate"], None, n=int(len(d)))
    res.run.figures_dir.mkdir(parents=True, exist_ok=True)
    path = res.run.figures_dir / "animate.gif"
    try:
        anim.save(path, writer=PillowWriter(fps=2))
        res.figures.append(path)
    except Exception as exc:  # 没有 Pillow 时至少给一张静态末帧
        res.warn(f"GIF 导出失败（{type(exc).__name__}），已只保存末帧 PNG")
    draw(len(periods) - 1)
    res.add_figure(fig, "animate")
    _plt().close(fig)
    res.add_text(f"{len(periods)} 个时间点 × {len(cats)} 个类别的条形竞赛，"
                 f"含 GIF 动画 {path.name}；数值为 {val}。")
    res.save()
    return res




# ---------------------------------------------------------------------------
# 组学四图：UMAP / Oncoplot / Manhattan / 进化树
# ---------------------------------------------------------------------------
@_chart("umap")
def _umap(plt, df, p):
    """二维嵌入散点：按细胞类型着色，可选组织来源分面。"""
    import matplotlib.pyplot as plt_mod  # noqa: F401

    num = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    x = p.get("x") or (num[0] if len(num) >= 2 else None)
    y = p.get("y") or (num[1] if len(num) >= 2 else None)
    if not x or not y:
        raise ValueError("UMAP 需要两列数值坐标（x / y）")
    by = p.get("by")
    if by and by not in df.columns:
        by = None
    if not by:
        cats = [c for c in df.columns if not pd.api.types.is_numeric_dtype(df[c])]
        by = cats[0] if cats else None
    fig, ax = plt.subplots(figsize=(6.4, 5.2))
    if by:
        levels = [str(v) for v in pd.unique(df[by].astype(str))]
        cmap = plt.get_cmap("tab20")
        for i, lv in enumerate(levels):
            sub = df[df[by].astype(str) == lv]
            ax.scatter(sub[x], sub[y], s=4, alpha=.75, linewidths=0,
                       color=cmap(i % 20), label=f"{lv}（{len(sub)}）", rasterized=True)
        ax.legend(frameon=False, fontsize=7, markerscale=3, ncol=1,
                  loc="center left", bbox_to_anchor=(1.01, .5))
    else:
        ax.scatter(df[x], df[y], s=4, alpha=.7, color="#2f54eb", linewidths=0,
                   rasterized=True)
    ax.set_xlabel(str(x))
    ax.set_ylabel(str(y))
    # 早先这里硬编码 "UMAP 嵌入（n=…）"，把调用方传的 title 丢掉了；
    # 而 webapp 会在 _finish 之后把 title 再叠一层，结果两个标题压在一起。
    # 改为：调用方给了 title 就用它（自动补 n），没给才用默认文案。
    _t = (p.get("title") or "").strip()
    if _t:
        ax.set_title(f"{_t}（n={len(df)}）", fontsize=11)
    else:
        ax.set_title(f"UMAP 嵌入（n={len(df)}）", fontsize=11)
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_visible(False)
    fig.tight_layout()
    return fig, (f"{len(df)} 个细胞/样本，按 {by or '单一颜色'} 着色；"
                 "坐标为上游 UMAP 结果，本图不做降维计算。")


@_chart("oncoplot")
def _oncoplot(plt, df, p):
    """基因 × 样本突变矩阵：颜色=突变类型，顶部为每样本突变数。"""
    from matplotlib.colors import ListedColormap

    gene_col = p.get("label") or df.columns[0]
    if gene_col not in df.columns:
        gene_col = df.columns[0]
    genes = df[gene_col].astype(str).tolist()
    mat = df.drop(columns=[gene_col])
    samples = [str(c) for c in mat.columns]
    vals = pd.unique(mat.values.ravel())
    cats = [v for v in vals if isinstance(v, str) and v and v.lower() != "nan"]
    if not cats:
        raise ValueError("突变矩阵里没有可识别的突变类型（应为字符串标签）")
    idx = {c: i for i, c in enumerate(cats)}
    M = np.full(mat.shape, np.nan)
    for j, c in enumerate(mat.columns):
        col = mat[c]
        for i, v in enumerate(col):
            if isinstance(v, str) and v in idx:
                M[i, j] = idx[v]
    order_g = np.argsort(-(np.sum(~np.isnan(M), axis=1)))
    order_s = np.argsort(-(np.sum(~np.isnan(M), axis=0)))
    M = M[order_g][:, order_s]
    genes = [genes[i] for i in order_g]
    samples = [samples[i] for i in order_s]

    base = plt.get_cmap("tab20").colors
    cmap = ListedColormap([base[i % len(base)] for i in range(len(cats))])
    cmap.set_bad("#f5f5f5")
    n_s, n_g = len(samples), len(genes)
    fig = plt.figure(figsize=(min(18.0, max(7.0, 0.16 * n_s + 4.0)),
                              max(4.0, 0.26 * n_g + 2.4)))
    gs = fig.add_gridspec(2, 2, height_ratios=[1, 6], width_ratios=[6, 1],
                          hspace=.05, wspace=.04)
    ax_top = fig.add_subplot(gs[0, 0])
    ax = fig.add_subplot(gs[1, 0])
    ax_right = fig.add_subplot(gs[1, 1])
    ax.imshow(M, aspect="auto", cmap=cmap, interpolation="nearest",
              vmin=-.5, vmax=len(cats) - .5)
    # 样本多时不逐列标名：84 个标签挤在一起谁也看不清，改成只标总数
    if n_s <= 40:
        ax.set_xticks(range(n_s), samples, rotation=90, fontsize=6)
        ax.tick_params(axis="x", length=2, pad=1)
        bottom = .30
    else:
        ax.set_xticks([])
        bottom = .18
    ax.set_yticks(range(n_g), genes, fontsize=7)
    ax.set_ylabel("基因")
    ax_top.bar(range(n_s), np.sum(~np.isnan(M), axis=0), color="#8c8c8c", width=.7)
    ax_top.set_xlim(-.5, n_s - .5)
    ax_top.set_xticks([])
    # 用文字标注代替 ylabel：旋转的「突变数」在窄条上会被裁掉
    ax_top.text(-.015, 1.02, "突变数", transform=ax_top.transAxes,
                ha="right", va="bottom", fontsize=7)
    ax_right.barh(range(n_g), np.sum(~np.isnan(M), axis=1), color="#8c8c8c", height=.7)
    ax_right.set_ylim(n_g - .5, -.5)
    ax_right.set_yticks([])
    ax_right.set_xlabel("样本数", fontsize=7)
    fig.suptitle(f"突变图谱：{n_g} 个基因 × {n_s} 个样本", fontsize=10, y=.97)
    handles = [plt.Rectangle((0, 0), 1, 1, color=cmap(i)) for i in range(len(cats))]
    fig.legend(handles, cats, frameon=False, fontsize=7, ncol=min(4, len(cats)),
               loc="lower center", bbox_to_anchor=(.45, .01))
    fig.subplots_adjust(bottom=bottom, top=.93, left=.10, right=.94)
    total = int(np.sum(~np.isnan(M)))
    return fig, (f"{len(genes)} 个基因 × {len(samples)} 个样本，{total} 个突变；"
                 f"{len(cats)} 种突变类型，基因按突变样本数降序。")


@_chart("manhattan")
def _manhattan(plt, df, p):
    """全基因组散点：横轴染色体位置，纵轴关联分数。"""
    chr_col, pos_col = p.get("x"), p.get("y")
    val_col = p.get("value") or p.get("label")
    for nm, c in (("染色体", chr_col), ("位置", pos_col), ("数值", val_col)):
        if not c or c not in df.columns:
            raise ValueError(f"曼哈顿图缺少{nm}列")
    d = df[[chr_col, pos_col, val_col]].copy()
    d[pos_col] = pd.to_numeric(d[pos_col], errors="coerce")
    d[val_col] = pd.to_numeric(d[val_col], errors="coerce")
    d = d.dropna()
    if d.empty:
        raise ValueError("三列数值解析后为空")
    # 染色体自然排序：数字优先，其余按字符串
    def key(v):
        s_ = str(v)
        return (0, int(s_)) if s_.isdigit() else (1, s_)

    chroms = sorted(pd.unique(d[chr_col].astype(str)), key=key)
    offset, ticks, colors = 0.0, [], ["#3b6ff5", "#9aa7b8"]
    parts = []
    for i, ch in enumerate(chroms):
        sub = d[d[chr_col].astype(str) == ch].sort_values(pos_col)
        span = float(sub[pos_col].max() - sub[pos_col].min()) or 1.0
        x = (sub[pos_col] - sub[pos_col].min()) / span + offset
        parts.append((x, sub[val_col].to_numpy(float), colors[i % 2]))
        ticks.append((offset + span / 2, ch))
        offset += span + span * 0.02
    fig, ax = plt.subplots(figsize=(8.0, 3.4))
    for x, y, c in parts:
        ax.scatter(x, y, s=5, color=c, alpha=.8, linewidths=0, rasterized=True)
    ax.set_xticks([t for t, _ in ticks], [c for _, c in ticks], fontsize=7)
    ax.set_xlim(0, offset)
    ax.set_xlabel("染色体")
    ax.set_ylabel(str(val_col))
    ax.set_title(f"曼哈顿图（{len(d):,} 个位点）", fontsize=11)
    ax.grid(axis="y", ls=":", color="#ededed")
    ax.set_axisbelow(True)
    fig.tight_layout()
    return fig, (f"{len(d):,} 个位点、{len(chroms)} 条染色体；纵轴为原始关联分数"
                 f"（{val_col}），未做 -log10 转换。")


@_chart("tree")
def _tree(plt, df, p):
    """样本层次聚类树：Bray-Curtis 距离 + average linkage。"""
    from scipy.cluster.hierarchy import dendrogram, linkage
    from scipy.spatial.distance import pdist

    id_col = p.get("label") or df.columns[0]
    if id_col not in df.columns:
        id_col = df.columns[0]
    mat = df.drop(columns=[id_col]).apply(pd.to_numeric, errors="coerce").fillna(0)
    if mat.shape[1] < 3:
        raise ValueError("进化树至少需要 3 个样本列")
    X = mat.to_numpy(float).T
    D = pdist(X, metric="braycurtis")
    Z = linkage(D, method="average")
    fig, ax = plt.subplots(figsize=(max(6.0, 0.28 * X.shape[0] + 2), 4.2))
    dendrogram(Z, labels=[str(c) for c in mat.columns], ax=ax,
               leaf_rotation=90, leaf_font_size=7,
               color_threshold=float(np.median(Z[:, 2])) if len(Z) else 0)
    ax.set_ylabel("Bray-Curtis 距离")
    ax.set_title(f"样本层次聚类树（n={X.shape[0]}）", fontsize=11)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    return fig, (f"{X.shape[0]} 个样本、{mat.shape[0]} 个特征；"
                 "Bray-Curtis 距离 + average linkage，分支颜色按中位高度切分。")


#: 自己消费 p["title"] 设 ax 标题的 handler。这些图不能再叠 suptitle，否则两个标题重叠。
_TITLE_AWARE = {"umap"}


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def extra(
    data: pd.DataFrame,
    kind: str = "wordcloud",
    x: str | None = None,
    y: str | None = None,
    by: str | None = None,
    cols: list[str] | None = None,
    label: str | None = None,
    value: str | None = None,
    top: int = 60,
    cmap: str = "",
    title: str = "",
    fmt: str = "png",
    method: str = "average",
    metric: str = "braycurtis",
    threshold: float = 0.0,
):
    """地图/词云/弦图/三元图/动态图统一入口。

    ``animate`` 会自己产出 ``Result``（要多存一个 GIF），其余返回 ``(fig, note)``，
    由 :func:`_finish` 统一落盘。
    """
    kind = (kind or "").strip().lower()
    handler = _HANDLERS.get(kind)
    if handler is None:
        raise ValueError(f"未知图形类型：{kind!r}；可选 {', '.join(KINDS)}")
    if data is None or len(data) == 0:
        raise ValueError("数据为空，先上传 CSV/Excel 或选择示例数据")
    p = {"x": x, "y": y, "by": by, "cols": cols or [], "label": label,
         "value": value, "top": top, "cmap": cmap, "method": method,
         "metric": metric, "threshold": threshold, "title": title}
    plt = _plt()
    out = handler(plt, data.copy(), p)
    if isinstance(out, Result):
        return out
    fig, note = out
    # 各 handler 若已经用 p["title"] 设了 ax 标题，就不要再叠 suptitle——两个标题会压在一起。
    # _umap 已改为消费 p["title"]；其余 handler 仍走 suptitle，保持原样。
    if title and kind not in _TITLE_AWARE:
        fig.suptitle(title, fontsize=11)
    return _finish(fig, kind, note, n=int(len(data)))
