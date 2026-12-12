"""投稿格式导出：把已生成的图按期刊要求换容器、补 dpi、统一命名。

为什么不用原来的 ``viz.save``
----------------------------
``save`` 的入参是内存里的 matplotlib ``Figure`` 对象。网页端只拿得到文件路径，
构造不出这个对象，所以它一直标着"不可用"。而投稿需要的恰恰是"把 runs/ 里的
PNG 变成 PDF/TIFF + 正确 dpi"，这是文件到文件的事，与 Figure 对象无关。

一条必须说清的限制
------------------
换容器**不会增加像素**。一张 1200 px 宽的位图，即使标成 600 dpi，物理宽度也只有
50.8 mm —— 标 dpi 只是告诉排版软件"按这个密度排"，不是"让它变清楚"。
真正要更高分辨率只能在出图时把 figsize×dpi 提上去，所以这里对像素不足的图
一律给出明确警告，而不是默默生成一个看起来合规的 TIFF。
"""
from __future__ import annotations

import shutil
from pathlib import Path

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result

__all__ = ["export_figures"]

RASTER = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
VECTOR = {".pdf", ".svg", ".eps"}
FMT_SUFFIX = {"pdf": ".pdf", "png": ".png", "tiff": ".tiff", "svg": ".svg"}

#: 常见栏宽（mm）。像素够不够，按单栏 85 mm 判断最严，先过这一关再说双栏
COL_MM = 85.0


def _resolve(p: str) -> Path:
    """相对路径按仓库根解析。

    任务的工作目录不一定是仓库根（gap_service 会切 cwd），这里显式对齐仓库根，
    让用户在表单里写 ``_data/_outputs/runs/...`` 这类路径时行为一致。
    """
    path = Path(p).expanduser()
    if path.is_absolute():
        return path
    repo = Path(__file__).resolve().parents[2]
    cand = repo / path
    return cand if cand.exists() else Path.cwd() / path


def _split(paths) -> list[str]:
    if isinstance(paths, (list, tuple)):
        return [str(p).strip() for p in paths if str(p).strip()]
    if not paths:
        return []
    return [p.strip() for p in str(paths).replace("，", ",").split(",") if p.strip()]


def export_figures(
    paths: str = "",
    formats: str = "pdf,png",
    dpi: int = 600,
    target_dir: str = "",
    prefix: str = "fig",
    run: RunContext | None = None,
) -> Result:
    """把若干图导出为 PDF / PNG / TIFF，并按目标 dpi 计算实际物理宽度。

    ``paths`` 接受逗号分隔的路径，建议直接用 runs/ 下的相对路径；
    ``target_dir`` 留空则写到本次运行目录的 ``export/`` 下，避免覆盖原始产物。
    """
    res = Result.create("投稿格式导出", run, dpi=dpi)
    items = _split(paths)
    if not items:
        raise ValueError("请填写要导出的图片路径（逗号分隔），例如 _data/_outputs/runs/<id>/figures/ablation.png")

    fmts = [f.strip().lower() for f in str(formats or "pdf,png").replace("，", ",").split(",") if f.strip()]
    bad = [f for f in fmts if f not in FMT_SUFFIX]
    if bad:
        raise ValueError(f"不支持的格式 {bad}，可选：{list(FMT_SUFFIX)}")

    target = Path(target_dir).expanduser() if target_dir else (res.run.dir / "export")
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ValueError(f"输出目录不可写：{target}（{exc}）") from exc

    rows: list[dict] = []
    made: list[Path] = []
    for idx, raw in enumerate(items, start=1):
        src = _resolve(raw)
        if not src.exists():
            rows.append({"源文件": raw, "输出": "—", "格式": "—", "像素": "—",
                         "状态": "找不到文件"})
            continue
        suffix = src.suffix.lower()
        if src.stat().st_size == 0:
            rows.append({"源文件": raw, "输出": "—", "格式": suffix.lstrip(".").upper(),
                         "像素": "—", "状态": "空文件"})
            continue

        w = h = None
        if suffix in VECTOR:
            # 矢量图直接复制：转成位图只会更差，除非用户明确要 PNG
            for f in fmts:
                if f == "png":
                    rows.append({"源文件": raw, "输出": "—", "格式": "PNG",
                                 "像素": "—", "状态": "矢量图不转位图，请直接用 PDF/SVG"})
                    continue
                dst = target / f"{prefix}{idx}_{src.stem}{FMT_SUFFIX[f]}"
                if suffix == FMT_SUFFIX[f]:
                    shutil.copy2(src, dst)
                else:
                    rows.append({"源文件": raw, "输出": "—", "格式": f.upper(),
                                 "像素": "—", "状态": f"矢量格式互转不支持（{suffix} → {f}）"})
                    continue
                made.append(dst)
                rows.append({"源文件": raw, "输出": str(dst), "格式": f.upper(),
                             "像素": "矢量", "状态": "已导出"})
            continue

        if suffix not in RASTER:
            rows.append({"源文件": raw, "输出": "—", "格式": suffix.lstrip(".").upper(),
                         "像素": "—", "状态": "不支持的输入格式"})
            continue

        try:
            from PIL import Image

            with Image.open(src) as im:
                w, h = im.size
                for f in fmts:
                    dst = target / f"{prefix}{idx}_{src.stem}{FMT_SUFFIX[f]}"
                    if f == "svg":
                        rows.append({"源文件": raw, "输出": "—", "格式": "SVG", "像素": f"{w}×{h}",
                                     "状态": "位图无法转矢量（会被栅格化），请重新出图"})
                        continue
                    out = im.convert("RGB") if f == "pdf" else im
                    if f == "tiff":
                        out.save(dst, format="TIFF", compression="tiff_lzw",
                                 dpi=(dpi, dpi))
                    elif f == "pdf":
                        out.save(dst, format="PDF", resolution=dpi)
                    else:
                        out.save(dst, format="PNG", dpi=(dpi, dpi))
                    made.append(dst)
                    mm = w / dpi * 25.4
                    rows.append({
                        "源文件": raw, "输出": str(dst), "格式": f.upper(),
                        "像素": f"{w}×{h}", "按目标dpi宽(mm)": round(mm, 1),
                        "状态": "已导出" if mm >= COL_MM else f"像素不足（{mm:.0f} mm < {COL_MM:.0f} mm）",
                    })
        except ImportError:
            # 没有 Pillow 时只能出 PNG（matplotlib 存 PNG 带 dpi 元数据），
            # PDF/TIFF 不硬凑 —— 半成品格式比没有更麻烦
            try:
                import matplotlib.image as mpimg
                import matplotlib.pyplot as plt

                arr = mpimg.imread(src)
                h, w = arr.shape[0], arr.shape[1]
                if "png" in fmts:
                    dst = target / f"{prefix}{idx}_{src.stem}.png"
                    plt.imsave(dst, arr, dpi=dpi)
                    made.append(dst)
                    mm = w / dpi * 25.4
                    rows.append({"源文件": raw, "输出": str(dst), "格式": "PNG",
                                 "像素": f"{w}×{h}", "按目标dpi宽(mm)": round(mm, 1),
                                 "状态": "已导出" if mm >= COL_MM else f"像素不足（{mm:.0f} mm < {COL_MM:.0f} mm）"})
                for f in [x for x in fmts if x != "png"]:
                    rows.append({"源文件": raw, "输出": "—", "格式": f.upper(), "像素": f"{w}×{h}",
                                 "状态": "缺 Pillow，无法导出该格式（pip install pillow）"})
            except Exception as exc:  # noqa: BLE001
                rows.append({"源文件": raw, "输出": "—", "格式": "—", "像素": "—",
                             "状态": f"导出失败：{type(exc).__name__}"})
        except Exception as exc:  # noqa: BLE001
            rows.append({"源文件": raw, "输出": "—", "格式": suffix.lstrip(".").upper(),
                         "像素": "—", "状态": f"导出失败：{type(exc).__name__}"})

    table = pd.DataFrame(rows)
    res.add_table("导出结果", table)

    ok = sum(1 for r in rows if r.get("状态") == "已导出")
    low = [r for r in rows if str(r.get("状态", "")).startswith("像素不足")]
    res.add_metric("成功", ok)
    res.add_metric("像素不足", len(low))
    res.add_text(f"导出目录：{target}（共 {ok} 个文件）")

    if low:
        res.warn(f"{len(low)} 个文件在 {dpi} dpi 下宽度不足 {COL_MM:.0f} mm："
                 "换容器不会增加像素，必须在出图时把 figsize 或 dpi 提上去，再重新导出")
    if ok == 0:
        res.warn("一个文件都没导出：检查路径是否写对（建议直接复制 runs/ 下的相对路径）")

    res.add_text(
        "投稿顺序建议：先在「图库」按目标栏宽出图（单栏 3.35 in / 双栏 6.69 in @300 dpi），"
        "再用「多面板拼图」组合，最后在这里统一导出 PDF（矢量优先）+ TIFF（600 dpi 备份）。"
    )
    try:
        res.run.path("export", "manifest.csv").write_text(
            table.to_csv(index=False), encoding="utf-8-sig")
    except OSError:
        pass
    res.save()
    return res
