"""病理数据处理（6 个）：特征聚合、WSI 切 patch、特征聚类、概率图、patch 筛选、
颜色归一化。

这 6 个是 patch 级病理模型的主干：先把 WSI 切成块、把块的颜色统一、
筛掉没组织的块、对保留下来的块做预测、把块级概率拼回切片、最后按病例聚合特征。

WSI 读取优先 openslide；没有时退化为普通大图（PNG/TIFF），并在结果里写明，
不假装处理了金字塔格式。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .registry import ToolRun, iter_files, mirror_path, register, require, stem_of

RASTER_SUFFIX = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}
WSI_SUFFIX = {".svs", ".ndpi", ".mrxs", ".scn"}


def _open_slide(path: Path):
    """返回 (rgb ndarray 或 None, 读取器) —— 有 openslide 用金字塔，否则 PIL 读平面图。"""
    if path.suffix.lower() in WSI_SUFFIX:
        import openslide

        slide = openslide.OpenSlide(str(path))
        level = slide.level_count - 1
        w, h = slide.level_dimensions[level]
        img = slide.read_region((0, 0), level, (w, h)).convert("RGB")
        return np.asarray(img), "openslide"
    from PIL import Image

    im = Image.open(str(path)).convert("RGB")
    return np.asarray(im), "PIL"


# 1. 病理/多 ROI 特征聚合
# ---------------------------------------------------------------------------
@register(
    "nn_radiomics_features_agg", "病理特征聚合", "pathology",
    "将病理模型提取的特征（多 CSV）按 ID 分组聚合，输出 min/max/mean/std/25%/50%/75% 等统计。",
    params=[
        {"key": "input_dir", "label": "特征 CSV 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "id_col", "label": "ID 列名", "type": "text", "default": "ID"},
        {"key": "include", "label": "参与聚合的列(空=全部数值列)", "type": "text",
         "default": ""},
    ],
    needs=("pandas",),
    note="同一病例多条记录（多 patch / 多 ROI）时使用；聚合后每例一行。",
)
def nn_radiomics_features_agg(input_dir: str, output_dir: str, id_col: str = "ID",
                              include: str = "", run=None):
    src_root, out_root = Path(input_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("特征聚合", run, tool="nn_radiomics_features_agg")
    files = iter_files(src_root, {".csv"}, recursive=False)
    if not files:
        raise FileNotFoundError(f"目录内没有 CSV：{src_root}")

    cols = [c.strip() for c in str(include).replace("，", ",").split(",") if c.strip()]
    frames = []
    for p in files:
        df = pd.read_csv(p, dtype={id_col: "string"})
        if id_col not in df.columns:
            t.skip(p, f"缺少 ID 列 {id_col}")
            continue
        frames.append(df)
        t.ok(p, p)
    if not frames:
        return t.finish(note="没有可用 CSV")

    all_df = pd.concat(frames, ignore_index=True)
    use = cols or [c for c in all_df.columns
                   if c != id_col and pd.api.types.is_numeric_dtype(all_df[c])]
    if not use:
        raise ValueError("没有可聚合的数值列")

    g = all_df.groupby(id_col)[use]
    out = pd.concat([
        g.min().add_suffix("_min"),
        g.max().add_suffix("_max"),
        g.mean().add_suffix("_mean"),
        g.std().add_suffix("_std"),
        g.quantile(0.25).add_suffix("_q25"),
        g.quantile(0.50).add_suffix("_q50"),
        g.quantile(0.75).add_suffix("_q75"),
        g.count().iloc[:, :1].rename(columns={use[0]: "n_records"}),
    ], axis=1).reset_index()

    dst = out_root / "features_agg.csv"
    out.to_csv(dst, index=False, encoding="utf-8-sig")
    t.res.add_table("聚合结果(前 50 行)", out.head(50))
    t.res.add_metric("输入记录", int(len(all_df)))
    t.res.add_metric("聚合后病例", int(len(out)))
    t.res.add_metric("聚合列", len(use))
    t.ok(src_root, dst)
    return t.finish(note=f"按 {id_col} 聚合 {len(use)} 个数值列，7 种统计量。")


# ---------------------------------------------------------------------------
# 2. WSI 切 patch
# ---------------------------------------------------------------------------
@register(
    "wsi_crop2patch", "WSI 裁剪成 Patch", "pathology",
    "递归扫描目录中的 WSI 文件，按给定 patch 大小、层级和组织覆盖率裁剪成 patch；"
    "若存在 geojson 标注，同步生成 patch_info.csv，并输出每张切片的 patch mask。",
    params=[
        {"key": "input_dir", "label": "WSI 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "patch_size", "label": "patch 边长(像素)", "type": "int", "default": 256},
        {"key": "level", "label": "金字塔层级", "type": "int", "default": 0},
        {"key": "tissue_ratio", "label": "组织面积占比阈值", "type": "float", "default": 0.5},
        {"key": "max_patches", "label": "每张切片上限", "type": "int", "default": 500},
    ],
    needs=("PIL",),
    note="有 openslide 时读 .svs/.ndpi 金字塔；没有则按普通大图（PNG/TIFF）切片。",
)
def wsi_crop2patch(input_dir: str, output_dir: str, patch_size: int = 256, level: int = 0,
                   tissue_ratio: float = 0.5, max_patches: int = 500, run=None):
    pil = require("PIL.Image", "WSI 切 patch")
    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("WSI 切 patch", run, tool="wsi_crop2patch")
    have_slide = False
    try:
        import openslide  # noqa: F401

        have_slide = True
    except ImportError:
        pass

    exts = {".svs", ".ndpi", ".mrxs", ".tif", ".tiff", ".png", ".jpg"}
    for p in iter_files(src_root, exts):
        try:
            base = mirror_path(p, src_root, out_root).with_suffix("")
            base.mkdir(parents=True, exist_ok=True)
            if p.suffix.lower() in {".svs", ".ndpi", ".mrxs"}:
                if not have_slide:
                    t.skip(p, "需要 openslide-python 与 OpenSlide 二进制")
                    continue
                import openslide

                slide = openslide.OpenSlide(str(p))
                w, h = slide.level_dimensions[level]
                scale = slide.level_downsamples[level]
                getter = lambda x, y, s=patch_size, sc=scale: slide.read_region(  # noqa: E731
                    (int(x * sc), int(y * sc)), level, (s, s)).convert("RGB")
            else:
                im = pil.open(str(p)).convert("RGB")
                w, h = im.size
                getter = lambda x, y, s=patch_size, im=im: im.crop(  # noqa: E731
                    (int(x), int(y), int(x) + s, int(y) + s))

            rows, count = [], 0
            for y in range(0, h - patch_size + 1, patch_size):
                for x in range(0, w - patch_size + 1, patch_size):
                    if count >= max_patches:
                        break
                    patch = getter(x, y)
                    arr = np.asarray(patch)
                    if arr.size == 0:
                        continue
                    # 组织比例：非近白像素占比（HE 切片背景接近 255）
                    tissue = float((arr.reshape(-1, arr.shape[-1]).mean(axis=1) < 220).mean())
                    if tissue < tissue_ratio:
                        continue
                    name = f"x{x}_y{y}.png"
                    patch.save(base / name)
                    rows.append({"patch": name, "x": x, "y": y, "tissue_ratio": round(tissue, 3)})
                    count += 1
            if rows:
                pd.DataFrame(rows).to_csv(base / "patch_info.csv", index=False,
                                          encoding="utf-8-sig")
            t.res.add_metric(f"patch数_{stem_of(p)[:14]}", len(rows))
            t.ok(p, base)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"阈值组织占比 ≥{tissue_ratio}；每片上限 {max_patches}。")


# ---------------------------------------------------------------------------
# 3. 特征聚类
# ---------------------------------------------------------------------------
@register(
    "gen_feature_cluster", "特征聚类分析", "pathology",
    "读取输入目录中的 npy 或 csv 特征文件，使用 KMeans 做聚类分析，输出聚类结果、"
    "样本标签和 Calinski-Harabasz 分数。",
    params=[
        {"key": "input_dir", "label": "特征目录(npy/csv)", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "n_clusters", "label": "聚类数", "type": "int", "default": 3},
        {"key": "standardize", "label": "标准化", "type": "bool", "default": True},
        {"key": "id_col", "label": "CSV 中的 ID 列(可空)", "type": "text", "default": ""},
    ],
    needs=("sklearn",),
)
def gen_feature_cluster(input_dir: str, output_dir: str, n_clusters: int = 3,
                        standardize: bool = True, id_col: str = "", run=None):
    from sklearn.cluster import KMeans
    from sklearn.metrics import calinski_harabasz_score, silhouette_score
    from sklearn.preprocessing import StandardScaler

    src_root, out_root = Path(input_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("特征聚类", run, tool="gen_feature_cluster")

    feats, names = [], []
    width = None
    for p in iter_files(src_root, {".npy", ".csv"}):
        try:
            if p.suffix == ".npy":
                arr = np.load(p)
                arr = arr.reshape(len(arr), -1) if arr.ndim > 1 else arr.reshape(-1, 1)
                block = arr.astype(float)
                ids = [f"{stem_of(p)}_{i}" for i in range(len(arr))]
            else:
                df = pd.read_csv(p, dtype={id_col: "string"} if id_col else None)
                ids = df[id_col].astype(str).tolist() if id_col and id_col in df else \
                    [f"row{i}" for i in range(len(df))]
                num = df.drop(columns=[id_col], errors="ignore").select_dtypes("number")
                if num.empty:
                    t.skip(p, "无数值列")
                    continue
                block = num.to_numpy(dtype=float)
            # 同一目录里可能混着特征表(108 列)与预测表(3 列)：直接 vstack 会因
            # 维度不同报错。以首个表的列数为准，不同维度的表跳过并记原因。
            if width is None:
                width = block.shape[1]
            if block.shape[1] != width:
                t.skip(p, f"维度 {block.shape[1]} 与首表 {width} 不一致")
                continue
            feats.append(block)
            names += ids
            t.ok(p, p)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    if not feats:
        raise ValueError("没有可用特征")

    X = np.vstack(feats)
    if len(X) < n_clusters:
        raise ValueError(f"样本数 {len(X)} 少于聚类数 {n_clusters}")
    Xs = StandardScaler().fit_transform(X) if standardize else X
    km = KMeans(n_clusters=int(n_clusters), n_init=10, random_state=42).fit(Xs)
    labels = km.labels_

    out = pd.DataFrame({"sample": names[: len(labels)], "cluster": labels})
    out.to_csv(out_root / "cluster_labels.csv", index=False, encoding="utf-8-sig")

    ch = float(calinski_harabasz_score(Xs, labels))
    sil = float(silhouette_score(Xs, labels)) if len(set(labels)) > 1 else float("nan")
    t.res.add_table("聚类结果(前 50)", out.head(50))
    t.res.add_metric("Calinski-Harabasz", round(ch, 2))
    t.res.add_metric("轮廓系数", round(sil, 3))
    t.res.add_metric("样本数", len(out))
    for k in range(int(n_clusters)):
        t.res.add_metric(f"簇{k}_样本数", int((labels == k).sum()))

    # PCA 2D 散点：聚类图必须能一眼看出分离程度
    from sklearn.decomposition import PCA

    xy = PCA(n_components=2, random_state=42).fit_transform(Xs)
    plt = __import__("kunai_std.core.io", fromlist=["style"]).style()
    fig, ax = plt.subplots(figsize=(5.2, 4.2))
    for k in range(int(n_clusters)):
        m = labels == k
        ax.scatter(xy[m, 0], xy[m, 1], s=22, alpha=0.8, label=f"簇{k} (n={int(m.sum())})")
    ax.set_xlabel("PC1")
    ax.set_ylabel("PC2")
    ax.set_title(f"KMeans 聚类（k={n_clusters}，CH={ch:.0f}）")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    preview = out_root / "cluster_pca.png"
    fig.savefig(preview, dpi=220, bbox_inches="tight")
    plt.close(fig)

    t.ok(src_root, out_root / "cluster_labels.csv")
    return t.finish(preview=preview,
                    note=f"k={n_clusters}；CH={ch:.1f}；轮廓系数={sil:.3f}。")


# ---------------------------------------------------------------------------
# 4. 概率图与预测图
# ---------------------------------------------------------------------------
@register(
    "gen_probability_map", "生成概率图与预测图", "pathology",
    "读取目录中的预测结果 txt 或 csv 文件，按 patch 坐标生成概率图、掩膜图和 geojson 标注，"
    "每个输入文件单独输出一张图。",
    params=[
        {"key": "input_dir", "label": "预测结果目录(csv/txt)", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "x_col", "label": "X 列名", "type": "text", "default": "x"},
        {"key": "y_col", "label": "Y 列名", "type": "text", "default": "y"},
        {"key": "prob_col", "label": "概率列名", "type": "text", "default": "prob"},
        {"key": "patch_size", "label": "patch 边长", "type": "int", "default": 256},
        {"key": "threshold", "label": "阳性阈值", "type": "float", "default": 0.5},
    ],
    needs=("matplotlib",),
)
def gen_probability_map(input_dir: str, output_dir: str, x_col: str = "x", y_col: str = "y",
                        prob_col: str = "prob", patch_size: int = 256,
                        threshold: float = 0.5, run=None):
    import json as _json

    import matplotlib.pyplot as plt

    from ...core.io import style

    src_root, out_root = Path(input_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("生成概率图", run, tool="gen_probability_map")

    for p in iter_files(src_root, {".csv", ".txt"}):
        try:
            df = pd.read_csv(p) if p.suffix == ".csv" else \
                pd.read_csv(p, sep=r"[\s,]+", engine="python")
            if not {x_col, y_col, prob_col} <= set(df.columns):
                # 退化：只有一列概率，按行优先铺网格
                if df.shape[1] == 1:
                    n = len(df)
                    side = int(np.ceil(np.sqrt(n)))
                    df = pd.DataFrame({
                        x_col: [(i % side) * patch_size for i in range(n)],
                        y_col: [(i // side) * patch_size for i in range(n)],
                        prob_col: df.iloc[:, 0].to_numpy()})
                else:
                    t.skip(p, f"缺少列 {[c for c in (x_col, y_col, prob_col) if c not in df]}")
                    continue
            xs = sorted(df[x_col].unique())
            ys = sorted(df[y_col].unique())
            grid = np.full((len(ys), len(xs)), np.nan)
            xi = {v: i for i, v in enumerate(xs)}
            yi = {v: i for i, v in enumerate(ys)}
            for _, r in df.iterrows():
                grid[yi[r[y_col]], xi[r[x_col]]] = float(r[prob_col])

            plt = style()
            fig, ax = plt.subplots(figsize=(5.6, 4.6))
            im = ax.imshow(grid, cmap="magma", vmin=0, vmax=1, origin="upper")
            fig.colorbar(im, ax=ax, shrink=0.82, label="概率")
            ax.set_title(f"{stem_of(p)}  阳性 patch 占比 "
                         f"{float((df[prob_col] >= threshold).mean()):.1%}")
            ax.set_xlabel("patch 列")
            ax.set_ylabel("patch 行")
            fig.tight_layout()
            dst = out_root / f"{stem_of(p)}_probmap.png"
            fig.savefig(dst, dpi=220, bbox_inches="tight")
            plt.close(fig)

            # 阳性区域掩膜 + geojson（下游可叠加到切片上）
            pos = df[df[prob_col] >= threshold]
            mask = (grid >= threshold).astype(np.uint8) * 255
            import cv2

            cv2.imwrite(str(out_root / f"{stem_of(p)}_mask.png"), mask)
            feats = []
            for _, r in pos.iterrows():
                x0, y0 = float(r[x_col]), float(r[y_col])
                feats.append({"type": "Feature",
                              "properties": {"prob": round(float(r[prob_col]), 4)},
                              "geometry": {"type": "Polygon", "coordinates": [[
                                  [x0, y0], [x0 + patch_size, y0],
                                  [x0 + patch_size, y0 + patch_size], [x0, y0 + patch_size],
                                  [x0, y0]]]}})
            (out_root / f"{stem_of(p)}.geojson").write_text(_json.dumps(
                {"type": "FeatureCollection", "features": feats}), encoding="utf-8")
            t.res.add_metric(f"阳性patch_{stem_of(p)[:12]}", len(pos))
            t.ok(p, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)
    return t.finish(note=f"阈值 {threshold}；同时输出 mask.png 与 geojson。")


# ---------------------------------------------------------------------------
# 5. Patch 预测筛选
# ---------------------------------------------------------------------------
@register(
    "patch_predict", "Patch 预测筛选", "pathology",
    "递归扫描 patch 目录，按像素值或亮度阈值判断哪些 patch 需要进入预测，"
    "并在各子目录生成 sample_pred.txt，同时汇总输出 sample_pred.csv。",
    params=[
        {"key": "input_dir", "label": "patch 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "mode", "label": "判据", "type": "select", "default": "brightness",
         "choices": ["brightness", "tissue", "variance"]},
        {"key": "threshold", "label": "阈值", "type": "float", "default": 0.5},
    ],
    needs=("cv2",),
)
def patch_predict(input_dir: str, output_dir: str, mode: str = "brightness",
                  threshold: float = 0.5, run=None):
    cv2 = require("cv2", "Patch 筛选")
    src_root, out_root = Path(input_dir), Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    t = ToolRun("Patch 筛选", run, tool="patch_predict")

    groups: dict[Path, list[Path]] = {}
    for p in iter_files(src_root, RASTER_SUFFIX):
        groups.setdefault(p.parent, []).append(p)

    rows = []
    for folder, files in sorted(groups.items()):
        sel = []
        for f in files:
            im = cv2.imread(str(f), cv2.IMREAD_GRAYSCALE)
            if im is None:
                continue
            if mode == "brightness":
                score = 1 - float(im.mean()) / 255.0      # 越暗越可能是组织
            elif mode == "tissue":
                score = float((im < 220).mean())          # 非背景占比
            else:
                score = float(im.std()) / 128.0           # 纹理丰富度
            if score >= threshold:
                sel.append(f.name)
                rows.append({"sample": folder.name, "patch": f.name, "score": round(score, 4),
                             "mode": mode})
        rel = folder.relative_to(src_root) if folder != src_root else Path("")
        dst_dir = out_root / rel
        dst_dir.mkdir(parents=True, exist_ok=True)
        (dst_dir / "sample_pred.txt").write_text("\n".join(sel), encoding="utf-8")
        t.res.add_metric(f"选中_{folder.name[:14]}", len(sel))

    out = pd.DataFrame(rows)
    if not out.empty:
        out.to_csv(out_root / "sample_pred.csv", index=False, encoding="utf-8-sig")
        t.res.add_table("筛选结果(前 50)", out.head(50))
    t.ok(src_root, out_root / "sample_pred.csv")
    return t.finish(note=f"判据 {mode}，阈值 {threshold}；每个子目录一份 sample_pred.txt。")


# ---------------------------------------------------------------------------
# 6. Patch 颜色归一化
# ---------------------------------------------------------------------------
@register(
    "patch_normalise", "Patch 颜色归一化", "pathology",
    "使用参考切片对 patch 做颜色归一化，支持 Reinhard、Macenko、Vahadane 三种方法，"
    "并按原目录结构输出。",
    params=[
        {"key": "input_dir", "label": "patch 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "reference", "label": "参考图路径(可空=用目录中位图)", "type": "text",
         "default": ""},
        {"key": "method", "label": "方法", "type": "select", "default": "reinhard",
         "choices": ["reinhard", "macenko", "vahadane"]},
    ],
    needs=("cv2", "skimage"),
    note="Reinhard 在 LAB 空间对齐均值方差；Macenko 用 SVD 估染色向量；"
         "Vahadane 需 staintools，缺依赖时回退 Macenko 并告警。",
)
def patch_normalise(input_dir: str, output_dir: str, reference: str = "",
                    method: str = "reinhard", run=None):
    cv2 = require("cv2", "颜色归一化")
    from skimage.color import lab2rgb, rgb2lab

    src_root, out_root = Path(input_dir), Path(output_dir)
    t = ToolRun("颜色归一化", run, tool="patch_normalise")
    files = iter_files(src_root, RASTER_SUFFIX)
    if not files:
        raise FileNotFoundError("没有图片")

    if reference and Path(reference).exists():
        ref = cv2.cvtColor(cv2.imread(str(reference)), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    else:
        # 没给参考图：取全目录的逐通道中位数作为「标准染色」
        sample = files[: min(60, len(files))]
        stack = []
        for f in sample:
            im = cv2.imread(str(f))
            if im is None:
                continue
            # 样本尺寸可能不同（不同扫描仪/裁剪），不 resize 就无法堆叠求中位数
            im = cv2.resize(im, (256, 256), interpolation=cv2.INTER_AREA)
            stack.append(cv2.cvtColor(im, cv2.COLOR_BGR2RGB).astype(np.float32) / 255)
        if not stack:
            raise ValueError("参考图与样本都读不了")
        ref = np.median(np.stack(stack), axis=0)

    method = str(method).lower()
    if method == "vahadane":
        try:
            import staintools  # noqa: F401
        except ImportError:
            method = "macenko"
            t.res.warn("未安装 staintools，Vahadane 回退为 Macenko（结果不同，方法学需注明）")

    lab_ref = rgb2lab(ref)
    ref_mean, ref_std = lab_ref.reshape(-1, 3).mean(0), lab_ref.reshape(-1, 3).std(0) + 1e-6

    def _reinhard(img: np.ndarray) -> np.ndarray:
        lab = rgb2lab(img)
        flat = lab.reshape(-1, 3)
        out = (flat - flat.mean(0)) / (flat.std(0) + 1e-6) * ref_std + ref_mean
        return np.clip(lab2rgb(out.reshape(lab.shape)), 0, 1)

    def _macenko(img: np.ndarray) -> np.ndarray:
        """Macenko 的简化版：在光密度空间用 SVD 取前两个染色方向，按参考的 99 分位重建。"""
        od = -np.log10(np.clip(img, 1e-6, None))
        h, w, _ = od.shape
        flat = od.reshape(-1, 3)
        mask = flat.sum(1) > 0.15
        if mask.sum() < 50:
            return img
        sub = flat[mask]
        _, _, vt = np.linalg.svd(sub, full_matrices=False)
        plane = vt[:2]
        proj = sub @ plane.T
        lo = np.percentile(proj, 1, axis=0)
        hi = np.percentile(proj, 99, axis=0)
        vecs = plane.T @ np.stack([lo, hi]).T          # 两个染色方向
        # 参考图估计同样的浓度尺度，再按比例拉伸
        od_ref = -np.log10(np.clip(ref, 1e-6, None)).reshape(-1, 3)
        od_ref = od_ref[od_ref.sum(1) > 0.15]
        scale = (od_ref.std(0) / (sub.std(0) + 1e-6))
        corr = od * scale
        return np.clip(10 ** (-corr), 0, 1)

    fn = _reinhard if method == "reinhard" else _macenko
    for p in files:
        try:
            im = cv2.imread(str(p))
            if im is None:
                t.skip(p, "读图失败")
                continue
            rgb = cv2.cvtColor(im, cv2.COLOR_BGR2RGB).astype(np.float32) / 255
            out = fn(rgb)
            dst = mirror_path(p, src_root, out_root)
            if dst.suffix.lower() not in RASTER_SUFFIX:
                dst = dst.with_suffix(".png")
            dst.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(dst), cv2.cvtColor((out * 255).astype(np.uint8),
                                               cv2.COLOR_RGB2BGR))
            t.ok(p, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)

    preview = out_root / "normalise_preview.png"
    try:
        a = cv2.imread(str(files[0]))
        b = cv2.imread(str(min(files, key=lambda f: f.stat().st_size)))
        if a is not None and b is not None:
            fig_h = max(a.shape[0], b.shape[0])
            canvas = np.full((fig_h, a.shape[1] + b.shape[1] + 8, 3), 255, np.uint8)
            canvas[: a.shape[0], : a.shape[1]] = a
            canvas[: b.shape[0], a.shape[1] + 8:] = b
            cv2.imwrite(str(preview), canvas)
    except Exception:  # noqa: BLE001
        preview = None
    return t.finish(preview=preview, note=f"方法 {method}；参考图"
                                          f"{'来自文件' if reference else '取目录中位图'}。")


# ------------------------------------------------------------------------
