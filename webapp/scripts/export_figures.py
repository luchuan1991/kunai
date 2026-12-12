"""把图库里能出图的卡片统一导出四件套：PNG(300dpi) / PDF(矢量) / SVG / TIFF(LZW)。

做法不是改内核的保存逻辑（那样每个任务都要多写三份、拖慢日常运行），
而是在**本进程**里临时接管 ``Figure.savefig``：原始保存照旧走平台目录，
随后把同一张 fig 另存到 ``figures/图库四件套/<卡片名>/``。

用法：
    python webapp/scripts/export_figures.py            # 全部
    python webapp/scripts/export_figures.py bar box    # 只导指定的卡片 id
"""
from __future__ import annotations

import io
import os
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib.figure import Figure  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))            # kunai_std 在仓库根
sys.path.insert(0, str(ROOT / "webapp"))  # app.chart_catalog 在 webapp

from app import chart_catalog as cc  # noqa: E402

OUT = ROOT / "figures" / "图库四件套"
EXTS = ("png", "pdf", "svg", "tif")
CURRENT = {"name": ""}
STAT = {"ok": 0, "figs": 0, "fail": []}

_orig_savefig = Figure.savefig


def _safe(name: str) -> str:
    """目录名去掉 Windows 不允许的字符，其余（含中文）保留。"""
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "未命名"


def savefig_multi(self, fname, **kw):
    _orig_savefig(self, fname, **kw)
    name = CURRENT["name"]
    if not name:
        return
    d = OUT / _safe(name)
    d.mkdir(parents=True, exist_ok=True)
    stem = Path(str(fname)).stem
    for ext in EXTS:
        try:
            _orig_savefig(self, str(d / f"{stem}.{ext}"), **kw)
        except Exception as e:  # 个别后端不支持某格式时不要让整张图失败
            print(f"    [跳过] {stem}.{ext}: {type(e).__name__}", flush=True)
    for ext in ("png", "tif"):
        try:
            to_rgb_lzw(d / f"{stem}.{ext}")
        except Exception as e:
            print(f"    [后处理失败] {stem}.{ext}: {type(e).__name__}", flush=True)


def to_rgb_lzw(path: Path) -> None:
    """位图统一转成 RGB、TIFF 用 LZW 压缩。

    matplotlib 存出来的 PNG/TIFF 都是 RGBA，多数期刊系统只收 RGB；
    而 TIFF 默认不压缩，一张 1352×1141 的图能到 6 MB，95 张就是 500 MB 以上。
    """
    from PIL import Image

    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.split()[-1])
        im = bg
    elif im.mode != "RGB":
        im = im.convert("RGB")
    if path.suffix.lower() in (".tif", ".tiff"):
        im.save(path, dpi=(300, 300), compression="tiff_lzw")
    else:
        im.save(path, dpi=(300, 300))


Figure.savefig = savefig_multi


def pick_data(c) -> str:
    """优先用 demo 里写明的示例文件，否则退回 clinic。

    必须给**绝对路径**：cap_driver 按进程工作目录解析相对路径，
    而本脚本是在 webapp/ 下启动的，`_data/...` 会落到 webapp/_data 上。
    """
    for v in (c.get("demo") or {}).values():
        if isinstance(v, str) and v.startswith("_data/") and v.endswith((".csv", ".xlsx")):
            return str(ROOT / v)
    return str(ROOT / "_data" / "demo" / "clinic.csv")


def abs_params(demo: dict) -> dict:
    """demo 里的示例文件也是相对路径，同样要转绝对。

    ``{"rows": "_data/demo/forest_demo.csv"}`` 这类参数会被 cap_driver 按
    进程工作目录解析，脚本在 webapp/ 下启动时就会报 FileNotFoundError。
    """
    out = {}
    for k, v in (demo or {}).items():
        if isinstance(v, str) and v.startswith("_data/"):
            out[k] = str(ROOT / v)
        elif isinstance(v, list):
            out[k] = [str(ROOT / x) if isinstance(x, str) and x.startswith("_data/") else x
                      for x in v]
        else:
            out[k] = v
    return out


# 少数卡片的示例数据是"专属文件"，demo 里只写了列名，得靠这张表补路径
EXTRA_DATA = {
    "wordcloud": "_data/demo/words_demo.csv",
    "china_map": "_data/demo/map_china_demo.csv",
    "world_map": "_data/demo/map_world_demo.csv",
    "chord": "_data/demo/chord_demo.csv",
    "ternary": "_data/demo/ternary_demo.csv",
    "animate": "_data/demo/animate_demo.csv",
    "trajectory": "_data/demo/trajectory.csv",
    "funnel": "_data/demo/meta_demo.csv",
}


def main() -> int:
    import kunai_std.cap_driver as cd

    charts = [c for c in cc.CHARTS if not c.get("tool") and c.get("entry")]
    only = set(sys.argv[1:])
    if only:
        charts = [c for c in charts if c["id"] in only]

    print(f"待导出 {len(charts)} 张卡 → {OUT}", flush=True)
    for k, c in enumerate(charts, 1):
        CURRENT["name"] = c["name"]
        demo = abs_params(c.get("demo") or {})
        data = (str(ROOT / EXTRA_DATA[c["id"]]) if c["id"] in EXTRA_DATA
                else pick_data(c))
        spec = {
            "entry": c["entry"],
            "params": {**(c.get("preset") or {}), **demo},
            "data": data,
            "name": c["name"],
        }
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                code = cd.run(spec)
        except Exception as e:
            code, _ = 1, print(f"    异常 {type(e).__name__}: {e}")
        if code == 0:
            STAT["ok"] += 1
            STAT["figs"] += 1
            print(f"  [{k:>3}/{len(charts)}] {c['name']:<16} ok", flush=True)
        else:
            msg = [l for l in buf.getvalue().split("\n") if "缺少必需列" in l or "ERROR" in l]
            STAT["fail"].append((c["id"], c["name"], (msg[0][:70] if msg else "见日志")))
            print(f"  [{k:>3}/{len(charts)}] {c['name']:<16} FAIL", flush=True)
        CURRENT["name"] = ""

    print(f"\n完成：成功 {STAT['ok']} 张卡", flush=True)
    if STAT["fail"]:
        print(f"失败 {len(STAT['fail'])} 张（需专属示例文件，另行处理）：")
        for cid, name, why in STAT["fail"]:
            print(f"  {cid:<18} {name:<14} {why}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
