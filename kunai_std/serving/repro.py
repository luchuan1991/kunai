"""投稿交付：环境快照、产物清单、素材体检、复现包。

为什么这四件事归在「本地服务」这条线下
--------------------------------------
这条线原来的能力是"起一个本地 HTTP 服务，把方案与运行记录存下来"。论文写作端真正缺的
不是再跑一个模型，而是把**已经跑出来的东西**变成能被审稿人检验的材料：软件版本写得出、
图表编号对得上、图的分辨率与栏宽合格、附表里没有标识符、别人拿到压缩包能重跑。
四件事都只读文件系统，不训练、不调模型，所以放在同一条"交付"线上最自然。

两条约定
--------
1. **只登记不修改**：清单与体检绝不重命名、不压缩、不删文件。图要重新导出是作者的决定，
   自动改文件名会让正文里的 Figure 1A 对不上。
2. **默认值是期刊惯例**：300 dpi、单栏 85 mm、双栏 170 mm。不同刊要求不同，参数可改，
   但改了要在方法里说明。
"""
from __future__ import annotations

import csv
import json
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import time
import zipfile
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd

from ..core.config import RunContext, load
from ..core.io import style
from ..core.result import Result

__all__ = ["env_snapshot", "inventory", "precheck", "bundle"]

#: Methods 里最常被要求写版本的包。用 importlib.metadata 查，避免 import torch 拖十几秒
PKGS = ["numpy", "pandas", "scipy", "scikit-learn", "matplotlib", "statsmodels",
        "torch", "Pillow", "lifelines", "xgboost", "lightgbm", "shap"]

#: 附表里不该出现的列名（直接标识符）。只做提示：作者可能已获伦理批准，
#: 但投稿附表默认必须去标识，这一点值得在提交前再确认一次。
PHI_STRICT = re.compile(
    r"(姓名|患者名|病人名|身份证|住院号|门诊号|病历号|病案号|电话|手机|住址|"
    r"patient_id|patient_name|mrn|id_card|phone|mobile|email)", re.I)
#: 只报"提醒"级别：``name`` 在技能表/变量表里是完全正常的列名，
#: 一律判高优先会把 2000 张表全标红，等于没检查。
PHI_WEAK = re.compile(r"(^|_)(name|id)$|^姓名$", re.I)

#: 交付类命令自己也会产生运行目录。若把它们也扫进来，每次体检都会把上一次的
#: 体检表当成"论文附表"，清单越滚越大 —— 扫描父目录时直接跳过。
META_RUNS = re.compile(r"(环境与版本快照|产物清单|投稿素材体检|复现包)")


# ---------------------------------------------------------------------------
# 公共工具
# ---------------------------------------------------------------------------
def _runs_root(runs_dir: str | Path | None) -> Path:
    """定位运行目录。空值默认 ``<out_dir>/runs``；也接受直接指向某一个 run。"""
    if runs_dir:
        p = Path(str(runs_dir)).expanduser()
        return p if p.is_absolute() else (Path.cwd() / p)
    return load().out_dir / "runs"


def _iter_runs(root: Path, recent: int = 0) -> list[Path]:
    """返回 run 目录列表（新→旧）。若 root 本身就是 run 目录，就只返回它。

    ``recent`` 用来截断历史：一个平台跑几个月会攒下上千个运行，
    全扫一遍既慢又没有意义 —— 论文引用的是特定的几次，不是全部历史。
    """
    if not root.exists():
        return []
    if ((root / "figures").is_dir() or (root / "tables").is_dir()
            or (root / "metrics.json").exists() or (root / "summary.md").exists()):
        return [root]
    runs = [d for d in root.iterdir() if d.is_dir() and not META_RUNS.search(d.name)]
    runs.sort(key=lambda d: d.stat().st_mtime, reverse=True)
    return runs[:recent] if recent and recent > 0 else runs


def _png_meta(path: Path) -> tuple[int, int, float | None] | None:
    """读 PNG 的像素尺寸与 dpi，不依赖 Pillow。

    dpi 存在 pHYs 块里（单位：像素/米）。很多导出工具根本不写这一块，
    此时返回 None —— 不能拿"文件里没有"当成 300 dpi 合格。
    """
    try:
        with open(path, "rb") as f:
            if f.read(8) != b"\x89PNG\r\n\x1a\n":
                return None
            f.read(4)                      # IHDR 长度
            if f.read(4) != b"IHDR":
                return None
            w, h = struct.unpack(">II", f.read(8))
            f.read(5)                      # 位深/颜色类型/压缩/滤波/隔行
            while True:
                head = f.read(4)
                if len(head) < 4:
                    break
                n = struct.unpack(">I", head)[0]
                typ = f.read(4)
                if typ == b"pHYs":
                    x, _y, unit = struct.unpack(">IIB", f.read(9))
                    return w, h, (x * 0.0254 if unit == 1 else None)
                f.seek(n + 4, 1)
            return w, h, None
    except (OSError, struct.error):
        return None


def _csv_shape(path: Path, max_lines: int = 200_000) -> tuple[int, int] | None:
    try:
        with open(path, "r", encoding="utf-8-sig", errors="ignore", newline="") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if not header:
                return 0, 0
            rows = 0
            for rows, _ in enumerate(reader, start=1):
                if rows >= max_lines:
                    break
            return rows, len(header)
    except OSError:
        return None


def _scan(root: Path, recent: int = 5) -> tuple[list[dict], list[Path]]:
    """扫描最近若干个 run 下的图与表。返回 (条目列表, 实际扫到的 run 目录)。"""
    items: list[dict] = []
    seen_runs: list[Path] = []
    for run in _iter_runs(root, recent):
        seen_runs.append(run)
        for p in sorted((run / "figures").glob("*")) if (run / "figures").is_dir() else []:
            if p.suffix.lower() not in (".png", ".pdf", ".svg", ".tif", ".tiff", ".jpg", ".jpeg"):
                continue
            item = {
                "run": run.name, "kind": "图", "path": p,
                "rel": f"{run.name}/{p.relative_to(run).as_posix()}",
                "fmt": p.suffix.lstrip(".").upper(), "kb": round(p.stat().st_size / 1024, 1),
            }
            if p.suffix.lower() == ".png":
                meta = _png_meta(p)
                if meta:
                    item["w"], item["h"], item["dpi"] = meta
                    # matplotlib 默认不写 pHYs，绝大多数图都没有 dpi 字段。
                    # 因此宽度按 300 dpi 折算并标明来源，而不是判成"信息缺失"。
                    eff = meta[2] or 300.0
                    item["dpi_eff"] = eff
                    item["dpi_src"] = "文件内" if meta[2] else "按 300 折算"
                    item["mm"] = round(meta[0] / eff * 25.4, 1)
                    # 单栏 300 dpi 需要 1004 px：像素不够才是真问题，dpi 字段不是
                    item["enough_px"] = meta[0] >= 300 * 85 / 25.4 - 5
            items.append(item)
        for p in sorted((run / "tables").glob("*.csv")) if (run / "tables").is_dir() else []:
            shape = _csv_shape(p)
            items.append({
                "run": run.name, "kind": "表", "path": p,
                "rel": f"{run.name}/{p.relative_to(run).as_posix()}",
                "fmt": "CSV", "kb": round(p.stat().st_size / 1024, 1),
                "rows": shape[0] if shape else None, "cols": shape[1] if shape else None,
            })
    return items, seen_runs


def _fmt_size(kb: float) -> str:
    return f"{kb:.0f} KB" if kb < 1024 else f"{kb/1024:.1f} MB"


# ---------------------------------------------------------------------------
# 1) 环境快照
# ---------------------------------------------------------------------------
def env_snapshot(seed: int = 42, run: RunContext | None = None) -> Result:
    """记录软件版本、硬件与代码版本，直接对应 Methods 的"软件与版本"一段。

    审稿人复算失败，八成是因为版本没写全（尤其 numpy/pandas 的默认行为差异）。
    这里把能自动取到的都取出来，取不到的显式写"未知"，不留空白。
    """
    res = Result.create("环境与版本快照", run)
    rows: list[dict] = []

    def add(项: str, 值) -> None:
        rows.append({"项": 项, "值": str(值)})

    add("操作系统", platform.platform())
    add("Python", sys.version.split()[0])
    add("处理器", platform.processor() or platform.machine())
    add("CPU 核数", os.cpu_count())
    add("随机种子", seed)

    for name in PKGS:
        try:
            add(name, metadata.version(name))
        except metadata.PackageNotFoundError:
            continue

    # GPU：用 nvidia-smi 而不是 import torch —— 只为拿型号，没必要加载几百 MB
    gpu = "未检测到"
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
                capture_output=True, text=True, timeout=4, encoding="utf-8", errors="replace")
            if out.stdout.strip():
                gpu = "; ".join(line.strip() for line in out.stdout.strip().splitlines())
        except (OSError, subprocess.SubprocessError):
            pass
    add("GPU", gpu)

    # 代码版本：有 git 才写 commit，没纳入版本控制要如实说
    repo = Path(__file__).resolve().parents[2]
    commit = "未纳入版本控制"
    if shutil.which("git") and (repo / ".git").exists():
        try:
            out = subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"],
                                 capture_output=True, text=True, timeout=4,
                                 encoding="utf-8", errors="replace")
            if out.returncode == 0 and out.stdout.strip():
                dirty = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                                       capture_output=True, text=True, timeout=6,
                                       encoding="utf-8", errors="replace")
                commit = out.stdout.strip() + ("（工作区有未提交改动）" if dirty.stdout.strip() else "")
        except (OSError, subprocess.SubprocessError):
            pass
    add("代码版本", commit)

    table = pd.DataFrame(rows)
    res.add_table("环境快照", table)

    versions = {r["项"]: r["值"] for r in rows}
    key = "、".join(f"{k} {versions[k]}" for k in ("numpy", "pandas", "scipy", "matplotlib")
                    if k in versions)
    sentence = (f"全部分析在 Python {versions.get('Python', '?')}（{key}）"
                f"{'，' + versions['操作系统'] if '操作系统' in versions else ''} 上完成，"
                f"随机种子固定为 {seed}；代码版本 {versions.get('代码版本', '未知')}。")
    res.add_text(sentence)
    res.add_text("这段可直接进 Methods；如果用了 R/SPSS 做补充分析，请把它们的版本一并写进同一句。")

    # 落一份 CSV，复现包里会带上
    try:
        out = res.run.path("env", "environment.csv")
        res.run.path("env").mkdir(parents=True, exist_ok=True)
        table.to_csv(out, index=False, encoding="utf-8-sig")
        res.add_text(f"快照已写入 {out.relative_to(res.run.dir).as_posix()}（复现包会自动带上）。")
    except OSError as exc:
        res.warn(f"环境快照未能落盘：{type(exc).__name__}")

    res.add_metric("包数量", len([r for r in rows if r["项"] not in
                                 ("操作系统", "Python", "处理器", "CPU 核数", "随机种子", "GPU", "代码版本")]))
    res.save()
    return res


# ---------------------------------------------------------------------------
# 2) 产物清单与编号
# ---------------------------------------------------------------------------
def inventory(runs_dir: str = "", recent: int = 5, limit: int = 60,
              run: RunContext | None = None) -> Result:
    """列出所有图与表，给建议编号，并标出尺寸与分辨率。

    编号只是**建议**：正文里的 Figure 1 由作者排，工具不猜叙事顺序。
    但"图有几个、分别多大、是不是 300 dpi"必须先摆在一张表上，
    否则投稿前一天才发现 Figure 4 是 150 dpi 就来不及重画。
    """
    root = _runs_root(runs_dir)
    items, runs = _scan(root, recent)
    res = Result.create("产物清单", run, n=len(items))
    if not items:
        res.warn(f"在 {root} 下没有找到图或表。先跑一个分析，或把 runs_dir 指到有产物的目录")
        res.save()
        return res

    figs = [i for i in items if i["kind"] == "图"]
    tabs = [i for i in items if i["kind"] == "表"]
    rows = []
    for idx, i in enumerate(figs[:limit], start=1):
        rows.append({
            "建议编号": f"图 {idx}", "文件": i["rel"], "格式": i["fmt"],
            "像素": f'{i["w"]}×{i["h"]}' if i.get("w") else "—",
            "DPI": (f'{round(i["dpi"])}' if i.get("dpi")
                    else f'{round(i.get("dpi_eff", 300))}（折算）'),
            "宽(mm)": i.get("mm", "—"),
            "大小": _fmt_size(i["kb"]),
        })
    for idx, i in enumerate(tabs[:limit], start=1):
        rows.append({
            "建议编号": f"表 {idx}", "文件": i["rel"], "格式": i["fmt"],
            "像素": f'{i["rows"]} 行 × {i["cols"]} 列' if i.get("rows") is not None else "—",
            "DPI": "—", "宽(mm)": "—", "大小": _fmt_size(i["kb"]),
        })
    table = pd.DataFrame(rows)
    res.add_table("清单", table)
    res.add_metric("图", len(figs))
    res.add_metric("表", len(tabs))

    # 图：宽度 vs 常见栏宽。宽度是排版时最常返工的一项
    widths = [(i.get("mm"), i["rel"].split("/")[-1]) for i in figs if i.get("mm")]
    if widths:
        try:
            import matplotlib.pyplot as plt

            style()
            fig, ax = plt.subplots(figsize=(5.6, 2.9))
            names = [w[1][:24] for w in widths][:20]
            vals = [w[0] for w in widths][:20]
            ax.barh(np.arange(len(vals)), vals, color="#4C72B0", height=.6)
            ax.axvline(85, color="#C44E52", ls="--", lw=1.1)
            ax.axvline(170, color="#C44E52", ls="--", lw=1.1)
            # 阈值写进轴标签而不是图内文字：图内文字会和标题/柱子打架
            ax.set_yticks(np.arange(len(vals)), names, fontsize=7.5)
            ax.invert_yaxis()
            # 数值与 precheck 的默认一致（85/170）；清单本身不做判定，只给参照线
            ax.set_xlabel("图宽（mm，按 dpi 折算；虚线为单栏 85 / 双栏 170）")
            ax.set_title("图宽与期刊栏宽")
            ax.spines[["top", "right"]].set_visible(False)
            fig.tight_layout()
            res.add_figure(fig, "widths")
        except Exception as exc:  # noqa: BLE001
            res.warn(f"宽度图未生成：{type(exc).__name__}")
    else:
        res.warn("没有可折算宽度的图（缺 dpi 或非 PNG），建议导出时勾选写入 dpi")

    res.add_text(
        f"共扫到 {len(runs)} 个运行目录、{len(figs)} 张图、{len(tabs)} 张表"
        f"{'（默认只看最近 ' + str(recent) + ' 次；要看某一次就把运行目录指到它）' if recent else ''}。"
        "编号仅为建议，正文顺序由作者排；正式投稿前把这份清单与正文的 Figure/Table 逐一对照，"
        "缺一张就是一次返修。"
    )
    if len(items) > limit * 2:
        res.warn(f"条目较多，清单只显示前 {limit} 张图与前 {limit} 张表；完整数据见 CSV")

    try:
        out = res.run.path("inventory", "inventory.csv")
        res.run.path("inventory").mkdir(parents=True, exist_ok=True)
        table.to_csv(out, index=False, encoding="utf-8-sig")
    except OSError:
        pass
    res.save()
    return res


# ---------------------------------------------------------------------------
# 3) 投稿素材体检
# ---------------------------------------------------------------------------
def precheck(runs_dir: str = "", recent: int = 5, min_dpi: int = 300,
             single_mm: float = 85, double_mm: float = 170,
             run: RunContext | None = None) -> Result:
    """按期刊硬要求检查图与附录表：分辨率、栏宽、命名、标识符。

    只报"投稿系统会卡住"的问题，不评价审美。级别分三档：
    高 = 会被退改或违反伦理要求，中 = 排版容易返工，低 = 建议但不影响录用。
    """
    root = _runs_root(runs_dir)
    items, runs = _scan(root, recent)
    res = Result.create("投稿素材体检", run, n=len(items))
    if not items:
        res.warn(f"在 {root} 下没有找到图或表，未做检查")
        res.save()
        return res

    issues: list[dict] = []

    def add(level: str, obj: str, problem: str, fix: str) -> None:
        issues.append({"级别": level, "对象": obj, "问题": problem, "怎么改": fix})

    figs = [i for i in items if i["kind"] == "图"]
    tabs = [i for i in items if i["kind"] == "表"]

    need_px = int(min_dpi * single_mm / 25.4)
    for i in figs:
        if i["fmt"] in ("PNG", "TIFF", "TIF", "JPG", "JPEG"):
            if i.get("dpi") and i["dpi"] < min_dpi:
                add("高", i["rel"], f"文件内 dpi 为 {i['dpi']:.0f}（要求 ≥{min_dpi}）",
                    "按目标 dpi 重新导出；位图放大补不回像素")
            elif i.get("enough_px") is False:
                add("高", i["rel"],
                    f"像素宽 {i.get('w', '?')}，单栏 {single_mm:.0f} mm @{min_dpi} dpi 需 ≥{need_px} px",
                    "重新出图时把 figsize×dpi 提上去；直接把小图拉大会糊")
            elif not i.get("dpi"):
                add("低", i["rel"], "PNG 未写入 dpi（宽度按 300 dpi 折算）",
                    "多数投稿系统按像素判断，可不处理；介意就在导出时勾选写入 dpi")
        if i.get("mm"):
            mm = i["mm"]
            if mm < 70:
                add("中", i["rel"], f"宽 {mm:.0f} mm，明显窄于单栏（{single_mm:.0f} mm）",
                    "确认是否被裁过；过窄的图排进 PDF 后字会小到看不清")
            elif mm > double_mm + 8:
                add("中", i["rel"], f"宽 {mm:.0f} mm，超过双栏（{double_mm:.0f} mm）",
                    "缩到双栏后字号会同比变小，6 pt 以下印刷就吃力")
        if re.search(r"[\s\u4e00-\u9fa5]", i["path"].stem):
            add("中", i["rel"], "文件名含空格或中文",
                "投稿系统常会重命名，正文引用就对不上；统一改成 figure-1a 这类英文短名")
        if i["kb"] < 8 and i["fmt"] == "PNG":
            add("低", i["rel"], f"仅 {i['kb']:.0f} KB，可能是一张空图",
                "打开确认不是白底；空白图上传后审稿人只会看到一片白")
        if i["fmt"] in ("PNG", "JPG", "JPEG") and i["kb"] > 8 * 1024:
            add("低", i["rel"], f"{i['kb']/1024:.0f} MB，偏大",
                "投稿系统多有单文件上限，可转 TIFF-LZW 或降采样")

    for t in tabs:
        try:
            with open(t["path"], "r", encoding="utf-8-sig", errors="ignore", newline="") as f:
                header = next(csv.reader(f), [])
        except OSError:
            continue
        hit = [c for c in header if PHI_STRICT.search(str(c))]
        weak = [c for c in header if PHI_WEAK.search(str(c)) and c not in hit]
        if hit:
            add("高", t["rel"], f"列名疑似直接标识符：{hit[:3]}",
                "投稿附表须去标识；确需保留请改为研究编号，并附伦理批件说明")
        elif weak:
            add("低", t["rel"], f"列名含 name/id：{weak[:3]}",
                "若是患者姓名或编号，须改为研究编号；若只是变量名可忽略此提醒")
        if t.get("rows") is not None and t["rows"] == 0:
            add("中", t["rel"], "表里只有表头、没有数据", "确认是否跑失败后仍写出了空表")
        if t.get("cols") is not None and t["cols"] > 25:
            add("低", t["rel"], f"{t['cols']} 列，超出 A4 横排可读范围",
                "拆成主表 + 补充表，或只放关键变量")

    if not figs:
        add("高", "—", "没有任何图", "多数期刊要求至少一张主图；只有表会被要求补图")
    if not tabs:
        add("低", "—", "没有任何表", "基线表（Table 1）通常是必需的")

    res.add_table("问题清单", pd.DataFrame(issues) if issues else pd.DataFrame(
        [{"级别": "—", "对象": "全部", "问题": "未发现硬性问题", "怎么改": "投稿前再核对一次图注与正文引用"}]))

    hi = sum(1 for i in issues if i["级别"] == "高")
    mid = sum(1 for i in issues if i["级别"] == "中")
    res.add_metric("高优先", hi)
    res.add_metric("中优先", mid)
    res.add_metric("图", len(figs))
    res.add_metric("表", len(tabs))

    # 有 dpi 就画分布；没有就画像素宽 vs 单栏所需的阈值 ——
    # matplotlib 导出的 PNG 基本都没有 dpi 字段，只画直方图会得到一张空图。
    dpis = [i["dpi"] for i in figs if i.get("dpi")]
    widths_px = [(i.get("w"), i["rel"].split("/")[-1]) for i in figs if i.get("w")]
    try:
        import matplotlib.pyplot as plt

        style()
        if dpis:
            fig, ax = plt.subplots(figsize=(4.8, 2.8))
            ax.hist(dpis, bins=min(8, max(3, len(dpis))), color="#4C72B0", edgecolor="white")
            ax.axvline(min_dpi, color="#C44E52", ls="--", lw=1.2)
            ax.text(min_dpi, ax.get_ylim()[1] * .92, f" {min_dpi} dpi", color="#C44E52", fontsize=7.5)
            ax.set_xlabel("图分辨率（dpi）")
            ax.set_ylabel("张数")
            ax.set_title("图分辨率分布")
            ax.spines[["top", "right"]].set_visible(False)
            fig.tight_layout()
            res.add_figure(fig, "dpi")
        elif widths_px:
            fig, ax = plt.subplots(figsize=(5.2, max(2.4, .38 * len(widths_px[:14]) + 1.2)))
            names = [n[:20] for _, n in widths_px[:14]]
            vals = [w for w, _ in widths_px[:14]]
            ax.barh(np.arange(len(vals)), vals, color="#4C72B0", height=.6)
            ax.axvline(need_px, color="#C44E52", ls="--", lw=1.2)
            # 同上：阈值走轴标签
            ax.set_yticks(np.arange(len(vals)), names, fontsize=7.5)
            ax.invert_yaxis()
            ax.set_xlabel(f"图宽（像素）；虚线为单栏 {min_dpi} dpi 所需 {need_px} px")
            ax.set_title("图像素宽与单栏下限")
            ax.spines[["top", "right"]].set_visible(False)
            fig.tight_layout()
            res.add_figure(fig, "pixels")
    except Exception as exc:  # noqa: BLE001
        res.warn(f"分辨率图未生成：{type(exc).__name__}")

    res.add_text(
        f"检查最近 {len(runs)} 个运行目录、{len(figs)} 张图、{len(tabs)} 张表："
        f"高优先问题 {hi} 条、中优先 {mid} 条。"
        + ("先把高优先问题清完再打包，否则投出去大概率在技术审查阶段被退回。" if hi
           else "没有阻断性问题，可以进「复现包」。")
    )
    res.save()
    return res


# ---------------------------------------------------------------------------
# 4) 复现包
# ---------------------------------------------------------------------------
def bundle(runs_dir: str = "", recent: int = 5, paper_title: str = "",
           authors: str = "", data_note: str = "", max_mb: float = 300,
           run: RunContext | None = None) -> Result:
    """把运行目录、环境快照、图表清单与 README 打成一个 zip。

    包里放的是"别人拿到就能重跑"的最小集合：产物 + 参数 + 版本 + 复现步骤。
    原始数据默认**不打包**（多数数据不能出院/再分发），README 里留出获取途径的位置，
    这比塞一个没人能合法使用的数据副本更符合数据可用性声明的要求。
    """
    root = _runs_root(runs_dir)
    items, runs = _scan(root, recent)
    res = Result.create("复现包", run, n=len(runs))
    if not runs:
        res.warn(f"在 {root} 下没有运行目录，无法打包")
        res.save()
        return res

    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_dir = res.run.dir.parent.parent / "bundles"
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / f"repro-{stamp}.zip"

    # 环境表：bundle 自己算一遍，避免依赖上一次 env_snapshot 的产物
    env_rows = [{"项": "操作系统", "值": platform.platform()},
                {"项": "Python", "值": sys.version.split()[0]},
                {"项": "随机种子", "值": load().seed}]
    for name in PKGS:
        try:
            env_rows.append({"项": name, "值": metadata.version(name)})
        except metadata.PackageNotFoundError:
            continue
    env = pd.DataFrame(env_rows)

    inv = pd.DataFrame([{
        "run": i["run"], "kind": i["kind"], "rel": i["rel"], "kb": i["kb"],
        "dpi": round(i["dpi"]) if i.get("dpi") else "",
        "宽mm": i.get("mm", ""),
    } for i in items])

    # README：给审稿人/合作者看的是"怎么重跑"，不是"我们做了什么"
    lines = [
        f"# 复现包：{paper_title or '未命名研究'}", "",
        f"- 生成时间：{time.strftime('%Y-%m-%d %H:%M')}",
        f"- 作者：{authors or '（待填）'}",
        f"- 运行目录数：{len(runs)}（最近 {recent} 次范围）；"
        f"图 {sum(1 for i in items if i['kind']=='图')} 张、"
        f"表 {sum(1 for i in items if i['kind']=='表')} 张",
        "", "## 1. 环境", "",
        "| 项 | 值 |", "| --- | --- |",
        *[f"| {r['项']} | {r['值']} |" for r in env_rows],
        "", "## 2. 运行记录", "",
    ]
    for r in runs[:40]:
        # 目录名末尾带 4 位随机哈希，不能直接当命令名用
        cmd = "（未记录）"
        params: dict = {}
        metrics: dict = {}
        for fname, key in (("params.json", "params"), ("metrics.json", "metrics")):
            path = r / fname
            if not path.exists():
                continue
            try:
                obj = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if key == "params":
                params = obj
            else:
                cmd = obj.get("name") or cmd
                metrics = obj.get("metrics") or {}
        lines += [f"### {r.name}", "",
                  f"- 命令：`{cmd}`",
                  f"- 参数：`{json.dumps(params, ensure_ascii=False) or '（未记录）'}`",
                  f"- 关键指标：`{json.dumps(metrics, ensure_ascii=False)}`", ""]
    missing = [r.name for r in runs[:40] if not (r / "params.json").exists()]
    if missing:
        lines += ["", f"> 注：{len(missing)} 个运行目录没有 params.json（多为旧版本产生的运行），"
                  "参数需从运行记录页补入：" + "、".join(missing[:3])
                  + ("等" if len(missing) > 3 else ""), ""]
    lines += [
        "## 3. 复现步骤", "",
        "1. 按上表安装同版本依赖（Python 与关键包版本差异会改变默认行为）；",
        "2. 把数据放回 `_data/demo/` 或环境变量 `KUNAI_EXTERNAL_DATA` 指向的目录；",
        "3. 逐条运行上表中的命令与参数；产物应落在 `runs/<同一名称>/`；",
        "4. 对比 `inventory.csv` 中的图与表数量，数量一致即可认为复现成功。",
        "", "## 4. 数据可用性", "",
        data_note or "（数据不随包分发。获取途径、伦理批号与申请流程请在此补充。）", "",
        "## 5. 说明", "",
        "- 原始数据未打包：多数临床数据不允许再分发；",
        "- 图中若含患者影像，须确认已去标识；",
        "- 中间产物一并保留，便于审稿人复算具体数字。", "",
    ]

    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("README.md", "\n".join(lines))
            zf.writestr("environment.csv", env.to_csv(index=False))
            if len(inv):
                zf.writestr("inventory.csv", inv.to_csv(index=False))
            for r in runs:
                for p in sorted(r.rglob("*")):
                    if p.is_file():
                        zf.write(p, f"runs/{r.name}/{p.relative_to(r).as_posix()}")
        size_mb = zip_path.stat().st_size / 1024 / 1024
    except OSError as exc:
        res.warn(f"打包失败：{type(exc).__name__}: {exc}")
        res.save()
        return res

    if size_mb > max_mb:
        res.warn(f"包体 {size_mb:.0f} MB，超过 {max_mb:.0f} MB：多数投稿系统的补充材料上限在 100–500 MB，"
                 "建议剔除中间图或改用外部仓库链接")

    contents = pd.DataFrame([
        {"文件": "README.md", "用途": "复现步骤、环境、数据可用性模板"},
        {"文件": "environment.csv", "用途": "环境快照（Methods 用）"},
        {"文件": "inventory.csv", "用途": "图表清单与建议编号"},
        {"文件": f"runs/（{len(runs)} 个目录）", "用途": "全部产物与 manifest 参数"},
    ])
    res.add_table("包内容", contents)
    res.add_metric("大小(MB)", round(size_mb, 1))
    res.add_metric("文件数", sum(1 for r in runs for f in r.rglob("*") if f.is_file()) + 3)
    res.add_text(f"复现包：{zip_path}")
    res.add_text(
        "README 已留出数据可用性声明的位置。若是公开数据（如 NHANES），写库名与访问日期；"
        "若是院内数据，写伦理批号与申请途径；不要把「可向通讯作者索取」当成唯一说明 —— "
        "越来越多期刊要求写明具体流程与响应时限。"
    )
    res.save()
    return res
