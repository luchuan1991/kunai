from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
from copy import deepcopy
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from .presets import DEFAULT_PROFILE, build_style_manifest, palette_by_id, style_by_id


# Morandi bright palette: soft, luminous, low-glare tones that read well on white.
DEFAULT_COLORS = ["#8AAAC4", "#E5AB8E", "#A6C4A6", "#E4CB92", "#C3A6BE"]


def read_json(path: Path) -> Dict[str, object]:
    if not path.exists():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def write_json(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def normalize_theme(manifest: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    source = manifest or {}
    style_id = str(source.get("styleId", "radiology_series") or "radiology_series")
    style = style_by_id(style_id)
    palette = palette_by_id(style_id, str(source.get("paletteId", "") or ""))
    profile = deepcopy(DEFAULT_PROFILE)
    profile.update(style.get("profile", {}))
    if isinstance(source.get("profile"), dict):
        profile.update(source.get("profile", {}))
    colors = source.get("colors") if isinstance(source.get("colors"), list) else palette.get("colors", DEFAULT_COLORS)
    colors = [str(item) for item in colors if str(item).strip()]
    while len(colors) < 5:
        colors.append(DEFAULT_COLORS[len(colors) % len(DEFAULT_COLORS)])
    return {
        **source,
        "styleId": style["id"],
        "styleLabel": source.get("styleLabel", style["label"]),
        "styleCode": source.get("styleCode", style["code"]),
        "paletteId": palette["id"],
        "paletteLabel": source.get("paletteLabel", palette["label"]),
        "paletteCode": source.get("paletteCode", palette["code"]),
        "colors": colors,
        "profile": profile,
    }


def load_theme(output_dir: Optional[object] = None, manifest: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    if manifest is not None:
        return normalize_theme(manifest)
    if output_dir:
        stored = read_json(Path(str(output_dir)) / "figure_style.json")
        if stored:
            return normalize_theme(stored)
    default = build_style_manifest("", "", "", "radiology_series", "rad_morandi_vivid")
    return normalize_theme(default)


def colors_for_output(output_dir: object) -> List[str]:
    return list(load_theme(output_dir).get("colors", DEFAULT_COLORS))


def _font_stack(profile: Dict[str, object]) -> List[str]:
    primary = str(profile.get("fontFamily", "Arial") or "Arial")
    fallbacks = profile.get("fallbackFonts", ["Microsoft YaHei", "DejaVu Sans"])
    names = [primary]
    if isinstance(fallbacks, list):
        names.extend(str(item) for item in fallbacks)
    for name in ["Microsoft YaHei", "Arial", "SimHei", "DejaVu Sans"]:
        if name not in names:
            names.append(name)
    return names


def configure_matplotlib(output_dir: Optional[object] = None, theme: Optional[Dict[str, object]] = None):
    resolved = load_theme(output_dir, theme)
    profile = resolved["profile"]
    try:
        import matplotlib

        matplotlib.use("Agg")
        logging.getLogger("fontTools.subset").setLevel(logging.ERROR)
        logging.getLogger("fontTools.ttLib").setLevel(logging.ERROR)
        from matplotlib import font_manager

        for font_path in [
            Path(r"C:\Windows\Fonts\arial.ttf"),
            Path(r"C:\Windows\Fonts\msyh.ttc"),
            Path(r"C:\Windows\Fonts\simhei.ttf"),
        ]:
            if not font_path.exists():
                continue
            try:
                font_manager.fontManager.addfont(str(font_path))
            except Exception:
                pass
        settings = {
            "font.family": "sans-serif",
            "font.sans-serif": _font_stack(profile),
            "font.size": float(profile.get("baseFontSize", 10.5)),
            "axes.titlesize": float(profile.get("titleSize", 13.0)),
            "axes.labelsize": float(profile.get("labelSize", 13.0)),
            "axes.titleweight": "bold",
            "axes.labelweight": str(profile.get("labelWeight", "bold")),
            "axes.edgecolor": str(profile.get("spineColor", "#9EA6A3")),
            "axes.labelcolor": str(profile.get("axisLabelColor", "#000000")),
            "axes.facecolor": str(profile.get("axesBackground", "#FFFFFF")),
            "figure.facecolor": str(profile.get("background", "#FFFFFF")),
            "figure.dpi": 120,
            "savefig.dpi": int(profile.get("dpi", 300)),
            "savefig.facecolor": str(profile.get("background", "#FFFFFF")),
            "savefig.transparent": False,
            "xtick.color": str(profile.get("tickColor", "#000000")),
            "ytick.color": str(profile.get("tickColor", "#000000")),
            "xtick.labelsize": float(profile.get("tickLabelSize", 11.5)),
            "ytick.labelsize": float(profile.get("tickLabelSize", 11.5)),
            "legend.fontsize": float(profile.get("legendSize", 8.0)),
            "legend.frameon": bool(profile.get("legendFrame", False)),
            "lines.linewidth": float(profile.get("lineWidth", 1.9)),
            "lines.markersize": float(profile.get("markerSize", 5.5)),
            "axes.unicode_minus": False,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "svg.fonttype": "none",
        }
        for key, value in settings.items():
            if key in matplotlib.rcParams:
                matplotlib.rcParams[key] = value
        import matplotlib.pyplot as plt
    except Exception as exc:
        raise RuntimeError("结果图引擎初始化失败：%s" % exc)
    return plt, resolved


def style_axes(ax, theme: Dict[str, object], grid_axis: Optional[str] = None) -> None:
    profile = theme["profile"]
    for key in ["top", "right"]:
        if key in ax.spines:
            ax.spines[key].set_visible(False)
    for key in ["left", "bottom"]:
        if key in ax.spines:
            ax.spines[key].set_color(str(profile.get("spineColor", "#9EA6A3")))
            ax.spines[key].set_linewidth(0.8)
    ax.tick_params(length=3.0, width=0.8, colors=str(profile.get("tickColor", "#000000")))
    axis = grid_axis if grid_axis is not None else str(profile.get("gridAxis", "y"))
    if axis in {"x", "y", "both"}:
        ax.grid(
            True,
            axis=axis,
            color=str(profile.get("gridColor", "#D9DEDB")),
            alpha=float(profile.get("gridAlpha", 0.58)),
            linewidth=0.7,
            zorder=0,
        )
        ax.set_axisbelow(True)
    else:
        ax.grid(False)


def compact_label(value: object, limit: int = 42) -> str:
    text = str(value).strip()
    prefix_map = {
        "clinic__": "Clinical · ",
        "rad__": "Radiomics · ",
        "deep__": "Deep · ",
        "habitat__": "Habitat · ",
        "he__": "Pathology · ",
        "report__": "Report · ",
        "twin__": "Twin · ",
    }
    for source, target in prefix_map.items():
        text = text.replace(source, target)
    text = text.replace(" MRI Examination Date=", " MRI date · ")
    text = re.sub(r"\s+00:00:00(?:\.0+)?$", "", text)
    text = text.replace("__", " · ").replace("_", " ").strip()
    if len(text) <= limit:
        return text
    head = max(10, limit // 2 - 2)
    tail = max(8, limit - head - 3)
    return text[:head].rstrip() + "..." + text[-tail:].lstrip()


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def _is_reparse_point(path: Path) -> bool:
    try:
        return bool(int(getattr(path.lstat(), "st_file_attributes", 0) or 0) & 0x400)
    except OSError:
        return False


def _remove_owned_tree(path: Path, root: Path) -> None:
    """Delete a styled-output tree without traversing Windows junctions."""

    target = path.absolute()
    owner = root.absolute()
    target.relative_to(owner)
    if target == owner:
        raise ValueError("refusing to remove the figure output root")
    if target.is_symlink() or _is_reparse_point(target):
        if target.is_dir():
            os.rmdir(str(target))
        else:
            target.unlink()
        return
    if target.is_file():
        target.unlink()
        return
    if target.is_dir():
        for child in list(target.iterdir()):
            _remove_owned_tree(child, owner)
        target.rmdir()


def prepare_styled_output(output_dir: Path, theme: Dict[str, object]) -> Dict[str, Path]:
    root = output_dir / "styled_figures"
    current = root / "current"
    version = root / (str(theme.get("styleCode", "STYLE")) + "_" + str(theme.get("paletteCode", "COLOR")))
    if current.exists():
        _remove_owned_tree(current, output_dir)
    current.mkdir(parents=True, exist_ok=True)
    version.mkdir(parents=True, exist_ok=True)
    return {"root": root, "current": current, "version": version}


def _backup_original(output_dir: Path, relative_path: Path) -> str:
    original = output_dir / relative_path
    if not original.exists() or not original.is_file():
        return ""
    backup = output_dir / "figure_style_originals" / relative_path
    if not backup.exists():
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(original), str(backup))
    return str(backup)


def save_publication_figure(
    fig,
    output_dir: Path,
    relative_path: object,
    theme: Dict[str, object],
    destinations: Dict[str, Path],
    source_paths: Optional[Sequence[Path]] = None,
) -> Dict[str, object]:
    relative = Path(str(relative_path)).with_suffix(".png")
    original = output_dir / relative
    backup = _backup_original(output_dir, relative)
    original.parent.mkdir(parents=True, exist_ok=True)
    profile = theme["profile"]
    dpi = int(profile.get("dpi", 300))
    facecolor = str(profile.get("background", "#FFFFFF"))
    fig.savefig(str(original), dpi=dpi, bbox_inches="tight", facecolor=facecolor, pad_inches=0.08)
    exports = []
    formats = profile.get("exportFormats", ["png", "svg", "pdf"])
    if not isinstance(formats, list):
        formats = ["png", "svg", "pdf"]
    current_target = destinations["current"] / relative
    current_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(str(original), str(current_target))
    exports.append(str(current_target))
    for suffix in formats:
        suffix = str(suffix).lower().lstrip(".")
        if suffix not in {"png", "svg", "pdf"}:
            continue
        target = (destinations["version"] / relative).with_suffix("." + suffix)
        target.parent.mkdir(parents=True, exist_ok=True)
        if suffix == "png":
            shutil.copy2(str(original), str(target))
        else:
            fig.savefig(
                str(target),
                format=suffix,
                bbox_inches="tight",
                facecolor=facecolor,
                pad_inches=0.08,
            )
        exports.append(str(target))
    inputs = []
    for source in source_paths or []:
        if source.exists() and source.is_file():
            try:
                inputs.append({"path": str(source), "sha256": file_digest(source)})
            except OSError:
                inputs.append({"path": str(source), "sha256": ""})
    return {
        "name": relative.stem,
        "relativePath": str(relative),
        "previewPath": str(original),
        "backupPath": backup,
        "exports": exports,
        "inputs": inputs,
        "status": "rendered",
    }
