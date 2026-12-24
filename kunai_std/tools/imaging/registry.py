"""工具箱的公共层：注册表、依赖检查、目录遍历、产物记录。

为什么单独一层
--------------
40 个工具的「业务」差别很大，但「找一个目录下所有 nii.gz、照着原结构建输出目录、
记下哪些文件失败」这三件事完全一样。抽出来以后，每个工具只剩核心算法十几行，
既好审也好改。
"""
from __future__ import annotations

import importlib
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from ...core.result import Result

# ---------------------------------------------------------------------------
# 依赖
# ---------------------------------------------------------------------------
#: 模块名 → 安装提示（缺了就抛这句，不让用户去猜）
INSTALL_HINT = {
    "SimpleITK": "pip install SimpleITK",
    "pydicom": "pip install pydicom",
    "nibabel": "pip install nibabel",
    "cv2": "pip install opencv-python-headless",
    "skimage": "pip install scikit-image",
    "shapely": "pip install shapely",
    "openslide": "pip install openslide-python  # Windows 还需 OpenSlide 二进制",
    "dcmrtstruct2nii": "pip install dcmrtstruct2nii",
}


def require(module: str, tool: str) -> Any:
    """导入依赖；缺失时给出与工具绑定的安装提示。"""
    try:
        return importlib.import_module(module)
    except ImportError as exc:  # noqa: BLE001
        hint = INSTALL_HINT.get(module, f"pip install {module}")
        raise ImportError(f"{tool} 需要 {module}：{hint}") from exc


def has(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None


# ---------------------------------------------------------------------------
# 目录
# ---------------------------------------------------------------------------
IMAGE_EXT = {".nii", ".nii.gz", ".nrrd", ".mha", ".mhd", ".dcm", ".jpg", ".jpeg",
             ".png", ".bmp", ".tif", ".tiff", ".svs", ".ndpi", ".mrxs"}
DICOM_EXT = {".dcm"}


def iter_files(root: str | Path, suffixes: set[str] | None = None,
               recursive: bool = True) -> list[Path]:
    """列出目录下符合条件的文件（`.nii.gz` 按双后缀处理）。"""
    root = Path(root)
    if root.is_file():
        return [root]
    if not root.exists():
        raise FileNotFoundError(f"输入目录不存在：{root}")
    pat = "**/*" if recursive else "*"
    out: list[Path] = []
    for p in root.glob(pat):
        if not p.is_file():
            continue
        if suffixes is None:
            out.append(p)
            continue
        low = p.name.lower()
        # .nii.gz 用 endswith 判断，Path.suffix 只看最后一段
        if any(low.endswith(s) for s in suffixes):
            out.append(p)
    return sorted(out)


def mirror_path(src: Path, root: Path, out_root: Path) -> Path:
    """按输入目录结构拼输出路径（保持子目录，避免同名覆盖）。"""
    try:
        rel = src.relative_to(root)
    except ValueError:
        rel = Path(src.name)
    dst = out_root / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    return dst


def stem_of(p: Path) -> str:
    """去扩展名；`.nii.gz` 去掉整段。"""
    name = p.name
    for suf in (".nii.gz", ".nii", ".nrrd", ".mha", ".mhd"):
        if name.lower().endswith(suf):
            return name[: -len(suf)]
    return p.stem


# ---------------------------------------------------------------------------
# 结果
# ---------------------------------------------------------------------------
class ToolRun:
    """一次工具执行的记账对象：处理数、跳过数、失败清单、产物清单。

    最后转成 ``Result``：metrics 进指标卡，tables 进表格页，figures 进图页，
    与统计命令共用同一套渲染，网页端不必写第二套。
    """

    def __init__(self, name: str, run=None, **meta):
        self.res = Result.create(name, run, **meta)
        self.n_ok = 0
        self.n_skip = 0
        self.skipped: list[dict] = []
        self.failed: list[dict] = []
        self.outputs: list[str] = []
        self.t0 = time.time()

    def ok(self, src: Path, dst: Path) -> None:
        self.n_ok += 1
        self.outputs.append(str(dst))
        try:
            from ...core.gaputil import progress

            if self.n_ok % 20 == 0:
                progress(f"已处理 {self.n_ok} 个文件", done=self.n_ok)
        except Exception:  # noqa: BLE001
            pass

    def skip(self, src: Path, reason: str) -> None:
        self.n_skip += 1
        if len(self.skipped) < 300:
            self.skipped.append({"file": str(src), "reason": reason})

    def fail(self, src: Path, exc: BaseException) -> None:
        if len(self.failed) < 300:
            self.failed.append({"file": str(src), "error": f"{type(exc).__name__}: {exc}"})

    def finish(self, preview: Path | None = None, note: str = "") -> Result:
        res = self.res
        res.add_metric("处理成功", self.n_ok)
        res.add_metric("跳过", self.n_skip)
        res.add_metric("失败", len(self.failed))
        res.add_metric("耗时秒", round(time.time() - self.t0, 1))
        if self.skipped:
            res.add_table("跳过清单", pd.DataFrame(self.skipped))
            res.warn(f"{self.n_skip} 个文件被跳过（原因见「跳过清单」）")
        if self.failed:
            res.add_table("失败清单", pd.DataFrame(self.failed))
            res.warn(f"{len(self.failed)} 个文件处理失败（前 10 条见「失败清单」）")
        if self.outputs:
            res.add_table("产物清单",
                          pd.DataFrame({"输出文件": self.outputs[:2000]}))
        if preview is not None and Path(preview).exists():
            res.figures.append(Path(preview))
        if note:
            res.add_text(note)
        res.save()
        return res


# ---------------------------------------------------------------------------
# 注册表
# ---------------------------------------------------------------------------
BITMAPS = {".jpg", ".jpeg", ".png", ".bmp"}
VOLUMES = {".nii", ".nii.gz"}
ROI_FEATURE_TOOLS = {"gen_roi_rad_features", "gen_roi_rad_features_mt"}
ROI_PAIR_TOOLS = ROI_FEATURE_TOOLS | {"crop_max_roi"}
AGENT_INPUTS = {
    **{key: VOLUMES for key in ROI_PAIR_TOOLS},
    "anon_dicom_headers": {".dcm"},
    "convert2jpg": BITMAPS | {".dcm"},
    "convert2nii": {".dcm"},
    "convert_series2nii": {".dcm"},
    "convert_nii2jpg": VOLUMES,
    "convert_each_channel_nii": VOLUMES,
    "standardize": VOLUMES | {".nrrd"},
    "resample": VOLUMES,
    "mask_padding": VOLUMES,
    "mask_super_resolution": VOLUMES,
    "split_roi_into_isolate": VOLUMES,
    "wsi_crop2patch": {".svs", ".tif", ".tiff", ".png", ".jpg"},
    "nn_radiomics_features_agg": {".csv"},
    "gen_feature_cluster": {".csv"},
    "gen_probability_map": {".csv"},
    "nn_bias_field_correction": VOLUMES,
    "patch_normalise": BITMAPS,
    "patch_predict": BITMAPS,
    "crop_jpg2patch": BITMAPS,
    "convert_labelme2coco": {".json"},
}

AGENT_OPTIONS = {
    "crop_max_roi": {"margin": 10, "min_voxels": 10},
    "gen_roi_rad_features": {"plot": False},
    "gen_roi_rad_features_mt": {"workers": 2},
    "nn_bias_field_correction": {"shrink": 2, "iterations": "50,50,50", "mask_mode": "otsu"},
    "patch_predict": {"mode": "tissue", "threshold": 0.05},
    "crop_jpg2patch": {"patch_size": 256, "stride": 128, "min_tissue": 0.1, "drop_edge": False},
    "resample": {"spacing": "1,1,1", "interpolator": "linear", "is_mask": False},
    "mask_padding": {"label": 1, "radius": 2},
    "mask_super_resolution": {"factor": 2.0},
    "split_roi_into_isolate": {"unify_label": 0, "min_voxels": 1},
    "wsi_crop2patch": {"patch_size": 256, "level": 0, "tissue_ratio": 0.05, "max_patches": 500},
    "nn_radiomics_features_agg": {"id_col": "ID"},
    "gen_feature_cluster": {"n_clusters": 2, "standardize": True, "id_col": "ID"},
    "gen_probability_map": {"x_col": "x", "y_col": "y", "prob_col": "prob", "patch_size": 256, "threshold": 0.5},
}

CATEGORIES = {
    "convert": "影像数据格式转化",
    "preprocess": "影像数据处理",
    "generate": "数据生成",
    "pathology": "病理数据处理",
    "privacy": "隐私与脱敏",
    "misc": "其他工具",
}


@dataclass
class ToolSpec:
    id: str
    title: str
    category: str
    desc: str
    fn: Callable[..., Result]
    params: list[dict] = field(default_factory=list)
    needs: tuple[str, ...] = ()
    note: str = ""

    def public(self) -> dict:
        missing = [m for m in self.needs if not has(m)]
        return {
            "id": self.id, "title": self.title, "category": self.category,
            "category_cn": CATEGORIES.get(self.category, self.category),
            "desc": self.desc, "params": self.params,
            "needs": list(self.needs), "missing": missing,
            "ready": not missing, "note": self.note,
            "agent": self.id in AGENT_INPUTS or self.id == "structure_data",
            "agent_formats": sorted(AGENT_INPUTS.get(self.id, ())),
            "agent_options": AGENT_OPTIONS.get(self.id, {}),
        }


TOOLS: dict[str, ToolSpec] = {}


def register(tool_id: str, title: str, category: str, desc: str,
             params: list[dict] | None = None, needs: tuple[str, ...] = (),
             note: str = ""):
    """装饰器：把函数登记成工具。``params`` 是前端表单 schema。"""

    def deco(fn: Callable[..., Result]) -> Callable[..., Result]:
        TOOLS[tool_id] = ToolSpec(tool_id, title, category, desc, fn,
                                  params or [], needs, note)
        return fn

    return deco


def list_tools(category: str | None = None) -> list[dict]:
    items = [t.public() for t in TOOLS.values()]
    if category:
        items = [t for t in items if t["category"] == category]
    order = {k: i for i, k in enumerate(CATEGORIES)}
    items.sort(key=lambda t: (order.get(t["category"], 9), t["title"]))
    return items


def run_tool(tool_id: str, params: dict | None = None, run=None) -> Result:
    """按 id 执行工具；参数做类型纠正，多余参数忽略。"""
    spec = TOOLS.get(tool_id)
    if spec is None:
        raise KeyError(f"未知工具 {tool_id}，可用：{sorted(TOOLS)[:8]}…")
    raw = dict(params or {})
    kwargs: dict[str, Any] = {}
    for p in spec.params:
        key = p["key"]
        if key not in raw:
            continue
        v = raw[key]
        if v is None or v == "":
            continue
        typ = p.get("type", "text")
        try:
            if typ == "int":
                v = int(float(v))
            elif typ == "float":
                v = float(v)
            elif typ == "bool":
                v = bool(v) if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes")
            elif typ == "list":
                v = v if isinstance(v, (list, tuple)) else \
                    [s.strip() for s in str(v).replace("，", ",").split(",") if s.strip()]
        except (TypeError, ValueError):
            raise ValueError(f"参数 {p.get('label', key)} 的值 {v!r} 无法转成 {typ}")
        kwargs[key] = v
    return spec.fn(**kwargs)
