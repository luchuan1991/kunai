"""成图像素级验收（fig4sci audit-figure）。

``check`` 审的是源码文本，``audit-figure`` 审的是**渲染结果**：饱和度、色族数、
填充色数、留白比例、墨色深浅、四边白边，以及（给了 PDF 时）实测最小字号。

阈值来自 91 张顶刊/顶会配图的实测分布（彩色像素饱和度中位 0.16、明度中位 0.88、
纯白占比中位 42.5%、纯黑像素 0.7%），不是主观偏好。规则编号 V-01…V-12 与规范文档
一致；V-11 / V-12 依赖图内文字语义，像素端只能标记为人工核。
"""

from __future__ import annotations

import argparse
import colorsys
import json
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

#: 判定等级排序，供汇总使用
LEVEL_ORDER = {"PASS": 0, "MANUAL": 1, "WARN": 2, "FAIL": 3}

#: 判定阈值（V-01…V-09）；键为规则 ID
THRESHOLDS: dict[str, dict[str, Any]] = {
    "V-01": {"metric": "饱和度中位", "max": 0.35, "level": "FAIL"},
    "V-02": {"metric": "饱和度 P90", "max": 0.55, "level": "WARN"},
    "V-03": {"metric": "明度中位", "min": 0.80, "level": "WARN"},
    # 语料实测 20 张图的主要色族数：中位 6、P75 6、max 8 → 上限取 6 且只记 WARN。
    # 真正决定观感的是饱和度（V-01），色族数只是辅助信号。
    "V-04": {"metric": "主要色族数", "max": 6, "level": "WARN"},
    "V-05": {"metric": "填充色数", "max": 6, "level": "WARN"},
    # 白底占比强依赖图型：语料框架图中位 42.5%，统计型成图中位 71.8%（fig4sci 自有 8 张实测 51–88%）。
    # 因此上限只做「画布是不是几乎全空」的兜底，不能拿框架图的区间去卡统计图。
    "V-06": {"metric": "纯白占比", "min": 0.25, "max": 0.90, "level": "WARN"},
    "V-07": {"metric": "四边最小白边", "min": 2.0, "level": "FAIL"},
    "V-08": {"metric": "最暗 1% 亮度", "max": 0.20, "level": "WARN"},
    "V-09": {"metric": "纯黑像素占比", "max": 0.02, "level": "WARN"},
}

#: 彩色像素判据：饱和度下限与明度下限（排除白底与墨色）
CHROMA_SAT_MIN = 0.10
CHROMA_VAL_MIN = 0.55

#: 判定「整行/整列全白」的灰度阈值与占比
EDGE_WHITE = 247
EDGE_WHITE_RATIO = 0.985


@dataclass
class AuditFinding:
    """单条验收结论。"""

    check_id: str
    level: str
    message: str
    evidence: list[str] = field(default_factory=list)


@dataclass
class AuditReport:
    """一张图的完整验收结果。"""

    path: str
    size: tuple[int, int]
    dpi: float
    findings: list[AuditFinding]

    @property
    def counts(self) -> dict[str, int]:
        return {lv: sum(f.level == lv for f in self.findings) for lv in LEVEL_ORDER}

    def ready(self, strict: bool = False) -> bool:
        """``strict`` 下 WARN 也算未通过；MANUAL 是人工步骤，不拦交付。"""
        if any(f.level == "FAIL" for f in self.findings):
            return False
        return not (strict and any(f.level == "WARN" for f in self.findings))

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "size": list(self.size),
            "dpi": round(self.dpi, 1),
            "counts": self.counts,
            "ready": self.ready(),
            "findings": [asdict(f) for f in self.findings],
        }


def _hue_family(hue_deg: float) -> str:
    if hue_deg < 15 or hue_deg >= 345:
        return "红"
    if hue_deg < 45:
        return "橙"
    if hue_deg < 70:
        return "黄"
    if hue_deg < 160:
        return "绿"
    if hue_deg < 200:
        return "青"
    if hue_deg < 250:
        return "蓝"
    if hue_deg < 290:
        return "紫"
    return "粉/品红"


def _load(path: Path, max_width: int = 1400) -> tuple[np.ndarray, np.ndarray, tuple[int, int]]:
    """读图，返回 (缩略 RGB float 0–1 平铺, 全尺寸灰度, 原始尺寸)。"""
    with Image.open(path) as im:
        rgb = im.convert("RGB")
        gray = np.asarray(rgb.convert("L"))
        width, height = rgb.size
        if width > max_width:
            ratio = max_width / width
            rgb = rgb.resize((max_width, max(1, int(height * ratio))), Image.LANCZOS)
        arr = np.asarray(rgb).astype(np.float32) / 255.0
    return arr.reshape(-1, 3), gray, (width, height)


def _edge_white_px(gray: np.ndarray, side: str, limit: int = 400) -> int:
    """从某条边向内数，连续「整行/整列几乎全白」的像素数。"""
    probe = {"top": gray, "bottom": gray[::-1], "left": gray.T, "right": gray.T[::-1]}[side]
    count = 0
    for row in probe[:limit]:
        if (row > EDGE_WHITE).mean() > EDGE_WHITE_RATIO:
            count += 1
        else:
            break
    return count


def _fill_colors(arr: np.ndarray, min_pct: float = 2.0, bins: int = 32) -> list[tuple[str, float]]:
    """量化出占比≥min_pct 的彩色填充色（排除白底与墨色）。"""
    pixels = (np.clip(arr, 0, 1) * 255).astype(np.uint8).reshape(-1, 3)
    side = max(1, int(np.ceil(np.sqrt(len(pixels)))))
    canvas = np.zeros((side * side, 3), dtype=np.uint8)
    canvas[: len(pixels)] = pixels
    quant = Image.fromarray(canvas.reshape(side, side, 3), "RGB").quantize(
        colors=bins, method=Image.MEDIANCUT
    )
    palette_pixels = np.asarray(quant.convert("RGB")).reshape(-1, 3)

    out: list[tuple[str, float]] = []
    total = len(palette_pixels)
    for color, count in Counter(map(tuple, palette_pixels)).most_common(bins):
        pct = 100.0 * count / total
        _, sat, val = colorsys.rgb_to_hsv(*(c / 255.0 for c in color))
        if pct >= min_pct and sat > 0.08 and val > 0.5:
            out.append(("#" + bytes(color).hex().upper(), round(pct, 1)))
    return out


def _range_finding(
    check_id: str,
    value: float,
    *,
    unit: str = "",
    fmt: str = "{:.3f}",
    label: str = "",
    as_percent: bool = False,
) -> AuditFinding:
    """按 THRESHOLDS 判一个数值型指标，越界时用该指标自带的级别。

    ``as_percent=True`` 时，数值与阈值都换算成百分数显示（比值型指标用）。
    """
    spec = THRESHOLDS[check_id]
    name = label or spec["metric"]
    low, high = spec.get("min"), spec.get("max")
    factor = 100.0 if as_percent else 1.0
    shown_unit = "%" if as_percent else unit
    show_fmt = "{:.1f}%" if as_percent else fmt
    detail = f"{name} = {show_fmt.format(value * factor)}"
    if not as_percent:
        detail += shown_unit
    if as_percent:
        bounds = [
            f"{op}{bound * factor:g}%"
            for op, bound in (("≥", low), ("≤", high))
            if bound is not None
        ]
    else:
        bounds = [
            f"{op}{bound:g}{shown_unit}"
            for op, bound in (("≥", low), ("≤", high))
            if bound is not None
        ]
    if low is not None and value < low:
        return AuditFinding(
            check_id, spec["level"], f"{detail}，低于下限 {show_fmt.format(low * factor)}"
        )
    if high is not None and value > high:
        return AuditFinding(
            check_id, spec["level"], f"{detail}，高于上限 {show_fmt.format(high * factor)}"
        )
    return AuditFinding(check_id, "PASS", f"{detail}（阈值 {' 且 '.join(bounds)}）")


def audit_figure(
    image: str | Path,
    *,
    width_mm: float | None = None,
    pdf: str | Path | None = None,
    min_pt: float = 5.0,
) -> AuditReport:
    """对导出的成图做像素级验收（V-01…V-10，V-11/V-12 交人工）。

    Args:
        image: PNG/JPG/TIFF 成图路径。
        width_mm: 成图的物理宽度；None 时按双栏 183 mm 假设并在结论里提示。
        pdf: 同源 PDF；给了才做 V-10 实测字号，否则该项标 MANUAL。
        min_pt: 字号下限。

    Returns:
        ``AuditReport``；``ready()`` 为 True 才能进视觉复核。

    Examples:
        >>> report = audit_figure("figures/fig1.png", width_mm=183)
        >>> report.counts["FAIL"]
        0
    """
    path = Path(image)
    if not path.exists():
        raise FileNotFoundError(f"找不到成图：{path}")

    arr, gray, (width_px, height_px) = _load(path)
    width_assumed = width_mm is None
    width_mm = 183.0 if width_mm is None else float(width_mm)
    if width_mm <= 0:
        raise ValueError(f"width_mm 必须为正数，收到 {width_mm}")
    mm_per_px = width_mm / width_px

    findings: list[AuditFinding] = []

    # ---- V-01/02/03：只统计「彩色且不暗」的像素 ----
    vmax, vmin = arr.max(axis=1), arr.min(axis=1)
    sat = np.where(vmax > 0, (vmax - vmin) / np.maximum(vmax, 1e-6), 0.0)
    chroma = (sat > CHROMA_SAT_MIN) & (vmax > CHROMA_VAL_MIN)
    enough = int(chroma.sum()) >= 500

    if enough:
        sat_chroma = sat[chroma]
        findings.append(_range_finding("V-01", float(np.median(sat_chroma))))
        findings.append(_range_finding("V-02", float(np.percentile(sat_chroma, 90))))
        findings.append(_range_finding("V-03", float(np.median(vmax[chroma]))))
    else:
        manual = "彩色像素过少，无法评估配色（线稿或黑白图？）"
        findings.extend(AuditFinding(cid, "MANUAL", manual) for cid in ("V-01", "V-02", "V-03"))

    # ---- V-04：主要色族（占比 >4%） ----
    if enough:
        r, g, b = arr[:, 0], arr[:, 1], arr[:, 2]
        delta = np.maximum(vmax - vmin, 1e-6)
        hue = np.where(
            vmax == r,
            (60.0 * ((g - b) / delta) % 360.0),
            np.where(vmax == g, 60.0 * ((b - r) / delta + 2.0), 60.0 * ((r - g) / delta + 4.0)),
        )
        families = Counter(_hue_family(float(h)) for h in hue[chroma])
        total = sum(families.values())
        major = {k: round(100 * v / total, 1) for k, v in families.items() if v / total > 0.04}
    else:
        major = {}

    if major:
        limit = THRESHOLDS["V-04"]["max"]
        if len(major) > limit:
            findings.append(
                AuditFinding(
                    "V-04",
                    THRESHOLDS["V-04"]["level"],
                    f"主要色族 {len(major)} 个，超过上限 {limit}：{major}",
                    list(major),
                )
            )
        else:
            dominant = max(major, key=major.get)
            findings.append(
                AuditFinding(
                    "V-04",
                    "PASS",
                    f"主要色族 {len(major)} 个（≤{limit}）：{major}，主导 {dominant}",
                )
            )
    else:
        findings.append(AuditFinding("V-04", "MANUAL", "无明显彩色族，跳过"))

    # ---- V-05：填充色数 ----
    fills = _fill_colors(arr)
    fill_limit = THRESHOLDS["V-05"]["max"]
    if len(fills) > fill_limit:
        findings.append(
            AuditFinding(
                "V-05",
                THRESHOLDS["V-05"]["level"],
                f"填充色 {len(fills)} 个，超过上限 {fill_limit}",
                [f"{h} ({p}%)" for h, p in fills[:10]],
            )
        )
    else:
        findings.append(
            AuditFinding(
                "V-05",
                "PASS",
                f"填充色 {len(fills)} 个（≤{fill_limit}）",
                [f"{h} ({p}%)" for h, p in fills],
            )
        )

    # ---- V-06：纯白占比 ----
    findings.append(
        _range_finding(
            "V-06", float(np.all(arr > 0.965, axis=1).mean()), label="纯白占比", as_percent=True
        )
    )

    # ---- V-07：四边白边（mm） ----
    edges_mm = {
        side: round(_edge_white_px(gray, side) * mm_per_px, 1)
        for side in ("top", "bottom", "left", "right")
    }
    narrowest = min(edges_mm, key=edges_mm.get)
    finding = _range_finding(
        "V-07",
        float(edges_mm[narrowest]),
        unit=" mm",
        fmt="{:.1f}",
        label=f"最窄白边（{narrowest}）",
    )
    finding.evidence = [f"{k} {v} mm" for k, v in edges_mm.items()]
    if width_assumed:
        finding.message += "；宽度按 183 mm 假设，建议显式传 width_mm"
    findings.append(finding)

    # ---- V-08/09：墨色与纯黑 ----
    # 墨色取「墨点簇的下分位」而不是全图 p1：p1 会被文字密度带偏
    # （同一墨色 #262626，文字少的图 p1 可到 0.216，文字多的图 0.149）
    ink_pixels = gray[gray < 0.35 * 255]
    ink_level = (
        float(np.percentile(ink_pixels, 10) / 255.0) if ink_pixels.size >= 200
        else float(gray.min() / 255.0)
    )
    findings.append(_range_finding("V-08", ink_level, label="墨色（墨点簇 p10）"))
    findings.append(
        _range_finding(
            "V-09", float(np.all(arr < 0.10, axis=1).mean()), label="纯黑像素占比", as_percent=True
        )
    )

    # ---- V-10：PDF 实测字号 ----
    if pdf is None:
        findings.append(
            AuditFinding("V-10", "MANUAL", "未提供 PDF，无法实测字号；加 --pdf 后才判该项")
        )
    else:
        from .pdf_audit import audit_pdf  # noqa: PLC0415

        result = audit_pdf(Path(pdf).read_bytes(), minimum_pt=min_pt)
        minimum = result.get("minimum_found_pt")
        if minimum is None:
            findings.append(AuditFinding("V-10", "MANUAL", "PDF 内未解析到文本，无法判字号"))
        else:
            level = "PASS" if float(minimum) >= min_pt - 1e-6 else "FAIL"
            findings.append(
                AuditFinding(
                    "V-10",
                    level,
                    f"PDF 实测最小字号 {float(minimum):g} pt（下限 {min_pt:g} pt），"
                    f"{result.get('text_run_count', 0)} 个文字段",
                )
            )

    # ---- V-11/12：语义项，像素端判不了 ----
    findings.append(
        AuditFinding("V-11", "MANUAL", "缩写/符号覆盖率需人工核：图内每个缩写都要在符号表里定义")
    )
    findings.append(
        AuditFinding(
            "V-12",
            "MANUAL",
            "面板标号唯一性由 panel_label 的锚点注册表在绘制期保证；导出后请目视确认未被标题压住",
        )
    )

    return AuditReport(str(path), (width_px, height_px), 25.4 / mm_per_px, findings)


def render_text(report: AuditReport, strict: bool = False) -> str:
    """把验收结果渲染成可读文本。"""
    counts = report.counts
    width_px, height_px = report.size
    lines = [
        "fig4sci 成图验收（audit-figure）",
        f"image: {report.path}",
        f"size: {width_px}×{height_px} px · {report.dpi:.0f} dpi",
        "",
    ]
    for item in report.findings:
        lines.append(f"[{item.level}] {item.check_id}: {item.message}")
        for evidence in item.evidence:
            lines.append(f"  - {evidence}")
    lines.extend(
        [
            "",
            f"summary: {counts['PASS']} pass, {counts['WARN']} warn, "
            f"{counts['FAIL']} fail, {counts['MANUAL']} manual",
            f"verdict: {'READY FOR VISUAL QA' if report.ready(strict) else 'FIX BEFORE DELIVERY'}",
        ]
    )
    if counts["MANUAL"]:
        lines.append(f"pending: {counts['MANUAL']} 项需人工核对（V-11 缩写覆盖 / V-12 标号唯一性）")
    lines.append("note: 像素指标不替代统计正确性核查")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fig4sci audit-figure",
        description="成图像素级验收：饱和度/色族/填充色/留白/墨色/白边/字号",
    )
    parser.add_argument("image", help="成图路径（PNG/JPG/TIFF）")
    parser.add_argument("--pdf", default=None, help="同源 PDF，用于实测字号（V-10）")
    parser.add_argument("--width-mm", type=float, default=None, help="成图物理宽度，默认 183")
    parser.add_argument("--min-pt", type=float, default=5.0, help="字号下限，默认 5")
    parser.add_argument("--strict", action="store_true", help="WARN/MANUAL 也算未通过")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    """``fig4sci audit-figure`` 的入口。"""
    args = build_parser().parse_args(argv)
    if args.min_pt <= 0:
        print("error: --min-pt 必须为正数", file=sys.stderr)
        return 2
    try:
        report = audit_figure(args.image, width_mm=args.width_mm, pdf=args.pdf, min_pt=args.min_pt)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        payload = report.to_dict()
        payload["strict"] = args.strict
        print(json.dumps(payload, ensure_ascii=False, indent=1))
    else:
        print(render_text(report, args.strict))
    return 0 if report.ready(args.strict) else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
