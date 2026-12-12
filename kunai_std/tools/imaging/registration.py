"""多模态影像配准（2 个）：单对精配、批量配准。

为什么值得单独做
----------------
同一患者常有 CT/MRI/PET 多套影像，层厚、体位、呼吸相位都不同。不做配准就提取
影像组学特征，等于把「同一病灶在不同机器上的坐标」当成不同对象；做配准但用错
相似度度量，则会把解剖对齐到「看起来灰度分布最像」的位置 —— 这两种错误都不会
报错，只会在结果里悄悄降低判别力。

这里的取舍：
* **相似度**默认 Mattes 互信息，因为 CT/MRI 的灰度关系不是线性的（不是「MRI 更亮
  一点」），任何基于灰度差的度量都会把骨头对到脂肪上；
* **两级**：rigid 消体位差，affine 补不同机器的缩放/剪切（同型号机器其实 rigid
  就够，但跨中心数据几乎总需要 affine）；
* **前景掩膜**：背景空气占了大半视野，不遮掉时互信息会被「空气对空气」主导，
  优化器容易停在「什么都没对齐但背景很像」的局部极小；
* **QC 不通过也要输出**：配准质量差的时候，医生需要看到图判断问题，而不是被
  一个静默的失败挡住。所以 QC 结果写成表 + 明确警告，产物照常落盘。
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .registry import ToolRun, iter_files, register, require, stem_of

NII_SUFFIX = {".nii", ".nii.gz", ".nrrd", ".mha", ".mhd"}

METRICS = ["mattes", "correlation", "meansquares"]
TRANSFORMS = ["rigid", "affine"]


# ---------------------------------------------------------------------------
# 读写与预处理
# ---------------------------------------------------------------------------
def _load(path: Path, sitk):
    """读单文件或 DICOM 目录（目录按 ImageSeriesReader 排序读入）。"""
    path = Path(path)
    if path.is_dir():
        names = sitk.ImageSeriesReader.GetGDCMSeriesFileNames(str(path))
        if not names:
            raise FileNotFoundError(f"{path} 下没有可读的 DICOM 序列")
        reader = sitk.ImageSeriesReader()
        reader.SetFileNames(names)
        return reader.Execute()
    if not path.exists():
        raise FileNotFoundError(f"影像不存在：{path}")
    return sitk.ReadImage(str(path))


def _reject_non_image(img, label: str) -> None:
    """拒绝标签图/常数图：它们没有可比的灰度结构，配出来的矩阵是随机的。"""
    arr = _arr(img)
    if arr.size == 0:
        raise ValueError(f"{label} 是空图像")
    if float(arr.std()) < 1e-8:
        raise ValueError(f"{label} 是常数图像（全同灰度），无法配准")
    uniq = np.unique(arr)
    if uniq.size <= 8 and np.allclose(uniq, np.round(uniq)):
        raise ValueError(
            f"{label} 看起来是分割标签/掩膜（只有 {uniq.size} 个整数值）。"
            "请用原始影像配准，再把变换应用到掩膜上。")


def _arr(img) -> np.ndarray:
    sitk = require("SimpleITK", "影像配准")
    return sitk.GetArrayFromImage(img)


def _robust_normalize(img):
    """1%–99% 分位裁剪后 z-score。

    不做这一步时，MRI 的少数高亮（脂肪/血管）会把互信息的直方图动态范围吃掉，
    等于只用最亮的那 1% 体素做配准。
    """
    sitk = require("SimpleITK", "影像配准")
    arr = sitk.GetArrayFromImage(img).astype(np.float32)
    lo, hi = np.percentile(arr, [1.0, 99.0])
    if hi - lo < 1e-8:
        lo, hi = float(arr.min()), float(arr.max())
    arr = np.clip(arr, lo, hi)
    mean = float(arr.mean())
    std = float(arr.std()) or 1.0
    arr = (arr - mean) / std
    out = sitk.GetImageFromArray(arr)
    out.CopyInformation(img)
    return out


def _foreground_mask(norm):
    """Otsu + 形态学闭 + 填洞，得到「有解剖结构」的区域。

    不要在这里取最大连通域：三个分离的病灶/器官会被砍成一个，掩膜缩到 3% 体素后
    互信息的采样点太少，优化器会在第 3 步就因为「梯度=0」停下（实测过）。
    """
    sitk = require("SimpleITK", "影像配准")
    scaled = sitk.RescaleIntensity(norm, 0, 255)
    mask = sitk.OtsuThreshold(scaled, 0, 1, 128)
    mask = sitk.BinaryMorphologicalClosing(mask, [3] * norm.GetDimension())
    mask = sitk.BinaryFillhole(mask)
    frac = float(np.mean(_arr(mask) > 0))
    # 掩膜太小（只圈到一个小亮斑）或几乎覆盖全图（Otsu 失效）时，退回全图
    if frac < 0.02 or frac > 0.95:
        full = sitk.Image(norm.GetSize(), sitk.sitkUInt8)
        full.CopyInformation(norm)
        full += 1
        return full
    return sitk.Cast(mask, sitk.sitkUInt8)


def _pyramid(size, user_shrink: int | None):
    """按最小边决定金字塔层数：小视野图硬套 4 倍降采样会只剩几十个像素。"""
    if user_shrink and user_shrink > 1:
        return [int(user_shrink), 1], [1.0, 0.0]
    smallest = min(size)
    if smallest >= 128:
        return [4, 2, 1], [2.0, 1.0, 0.0]
    if smallest >= 64:
        return [2, 1], [1.0, 0.0]
    return [1], [0.0]


def _configure(method, metric_kind: str, sampling: float, bins: int, seed: int):
    """装相似度 + 采样 + 优化器。

    v3 的 ``ImageRegistrationMethod`` 用 ``SetMetricAs*`` 一套便捷接口，别去手搓
    ``*ImageToImageMetricv4``：那套是 v4 API，混用会在 Execute 里报类型错。
    """
    if metric_kind == "mattes":
        method.SetMetricAsMattesMutualInformation(int(bins))
    elif metric_kind == "correlation":
        method.SetMetricAsCorrelation()
    else:
        method.SetMetricAsMeanSquares()
    method.SetMetricSamplingStrategy(method.RANDOM)
    method.SetMetricSamplingPercentage(float(sampling), int(seed))
    # 位置参数而非关键字：不同版本的关键字名有出入，位置参数一直稳定。
    # learningRate 用 1.0 而不是 2.0：2.0 在毫米级平移上会跨过最优解来回跳。
    method.SetOptimizerAsRegularStepGradientDescent(1.0, 1e-4, 300, 0.6)
    method.SetOptimizerScalesFromPhysicalShift()
    return method


def _initial_transform(sitk, kind: str, fixed, moving):
    return sitk.CenteredTransformInitializer(
        fixed, moving,
        sitk.Euler3DTransform() if kind == "rigid" else sitk.AffineTransform(3),
        sitk.CenteredTransformInitializerFilter.GEOMETRY)


def _affine_from_rigid(sitk, rigid):
    """用 rigid 的结果初始化 affine：只放开缩放/剪切，不重头再来一遍。"""
    aff = sitk.AffineTransform(3)
    aff.SetCenter(rigid.GetCenter())
    aff.SetTranslation(rigid.GetTranslation())
    aff.SetParameters(list(rigid.GetMatrix()) + [0.0, 0.0, 0.0])
    return aff


def _run_registration(sitk, fixed, moving, fixed_mask, moving_mask,
                      kind: str, metric_kind: str, shrink, smooth,
                      sampling: float, bins: int, seed: int, progress_cb=None):
    """执行 rigid（+affine）；返回 (具体类型的变换, 每阶段记录)。

    注意用 ``inPlace=True``：否则 Execute 返回 CompositeTransform，取矩阵要再拆一层，
    而调用方（QC、4×4 导出）需要的是 Euler3D/Affine 本身。
    """
    if kind not in TRANSFORMS:
        raise ValueError(f"transform 只能是 {TRANSFORMS}，收到 {kind!r}")

    stages = ["rigid"] if kind == "rigid" else ["rigid", "affine"]
    final = None
    log = []
    for stage in stages:
        method = sitk.ImageRegistrationMethod()
        _configure(method, metric_kind, sampling, bins, seed)
        method.SetInterpolator(sitk.sitkLinear)
        method.SetShrinkFactorsPerLevel(shrink)
        method.SetSmoothingSigmasPerLevel(smooth)
        method.SmoothingSigmasAreSpecifiedInPhysicalUnitsOn()
        init = (_initial_transform(sitk, "rigid", fixed, moving) if stage == "rigid"
                else _affine_from_rigid(sitk, final))
        method.SetInitialTransform(init, inPlace=True)
        if fixed_mask is not None:
            method.SetMetricFixedMask(fixed_mask)
        if moving_mask is not None:
            method.SetMetricMovingMask(moving_mask)
        final = method.Execute(fixed, moving)
        log.append({
            "阶段": stage,
            "迭代": int(method.GetOptimizerIteration()),
            "停止条件": method.GetOptimizerStopConditionDescription(),
            "最终度量值": round(float(method.GetMetricValue()), 6),
        })
        if progress_cb:
            progress_cb(f"{stage} 完成，度量值 {method.GetMetricValue():.4f}")
    return final, log


# ---------------------------------------------------------------------------
# 质量评价
# ---------------------------------------------------------------------------
def _nmi(a: np.ndarray, b: np.ndarray, mask: np.ndarray | None, bins: int = 24) -> float:
    """归一化互信息，1.0 = 完全独立。CT/MRI 配准好后典型 1.1–1.5。

    默认按**全图**统计：只用前景掩膜时样本太少，32 箱直方图过稀，会把「已对齐」
    的图算成 1.006（实测），反而让 QC 误判。掩膜留给优化器用。
    """
    x = a.ravel()
    y = b.ravel()
    if mask is not None:
        m = mask.ravel().astype(bool)
        x, y = x[m], y[m]
    if x.size < 100:
        return float("nan")
    hist, _, _ = np.histogram2d(x, y, bins=bins)
    total = hist.sum()
    if total <= 0:
        return float("nan")
    pxy = hist / total
    px = pxy.sum(axis=1)
    py = pxy.sum(axis=0)
    nz = pxy > 0
    mi = float(np.sum(pxy[nz] * np.log(pxy[nz] / (px[:, None] @ py[None, :])[nz])))
    hx = -float(np.sum(px[px > 0] * np.log(px[px > 0])))
    hy = -float(np.sum(py[py > 0] * np.log(py[py > 0])))
    denom = np.sqrt(max(hx, 1e-12) * max(hy, 1e-12))
    return float(1.0 + mi / denom)


def _transform_stats(sitk, tf, fixed) -> dict:
    """位移 / 旋转 / 缩放（|det J|）—— 医生判断「这个矩阵是否合理」的三个数。

    v3 的 AffineTransform/Euler3DTransform 没有 ``GetJacobian``（那是 v4 接口），
    但它们都有 ``GetMatrix()``，对仿射变换来说那 3×3 就是雅可比矩阵本身。
    """
    dim = 3
    jac = np.array(tf.GetMatrix(), dtype=float).reshape(dim, dim)
    det = float(np.linalg.det(jac))
    trans = np.array(tf.GetTranslation(), dtype=float)
    if isinstance(tf, sitk.Euler3DTransform):
        rot = float(np.linalg.norm(np.degrees(np.array(tf.GetParameters())[:3])))
    else:
        m = jac / (np.cbrt(abs(det)) or 1.0)   # 去掉缩放后再估旋转角
        trace = float(np.clip((np.trace(m) - 1.0) / 2.0, -1.0, 1.0))
        rot = float(np.degrees(np.arccos(trace)))
    diag = float(np.linalg.norm(np.array(fixed.GetSize()) * np.array(fixed.GetSpacing())))
    return {
        "平移mm": round(float(np.linalg.norm(trans)), 2),
        "旋转度": round(rot, 2),
        "雅可比行列式": round(det, 4),
        "体对角线mm": round(diag, 1),
        "位移占对角线%": round(float(np.linalg.norm(trans)) / max(diag, 1e-6) * 100, 2),
    }


def _qc_rows(before: float, after: float, stats: dict) -> list[dict]:
    """把 QC 写成「项目 / 值 / 参考 / 判定」，判定只有 通过 / 需复核。"""
    rows = []

    def add(name, value, ref, ok):
        rows.append({"项目": name, "值": value, "参考": ref, "判定": "通过" if ok else "需复核"})

    add("配准前 NMI", f"{before:.3f}", "—", True)
    add("配准后 NMI", f"{after:.3f}", "≥1.10 较好；1.0=完全独立",
        bool(np.isfinite(after) and after >= 1.10))
    gain = after - before if np.isfinite(before) and np.isfinite(after) else float("nan")
    add("NMI 提升", f"{gain:+.3f}", ">0 表示对齐变好",
        bool(np.isfinite(gain) and gain > -0.005))
    det = stats["雅可比行列式"]
    add("|det J|", f"{det:.3f}", "0.2–5（越接近 1 越好）", bool(0.2 <= det <= 5.0))
    add("平移", f"{stats['平移mm']} mm", "≤ 半个视野", bool(stats["位移占对角线%"] <= 50))
    add("旋转", f"{stats['旋转度']}°", "≤ 45°（超了多为体位/部位不同）",
        bool(stats["旋转度"] <= 45))
    return rows


def _qc_figure(fixed_arr, moving_arr, moved_arr, mask_arr, title: str):
    """三正交切片对比：fixed / moving(原) / moved / 棋盘格叠加。"""
    import matplotlib.pyplot as plt

    from ...core.fonts import set_font

    set_font("zh")
    # 取固定图前景重心所在层面：正中层面常常落在体外或病灶之外
    if mask_arr is not None and mask_arr.any():
        zz, yy, xx = np.nonzero(mask_arr)
        zi = int(np.median(zz)); yi = int(np.median(yy)); xi = int(np.median(xx))
    else:
        zi, yi, xi = [int(s // 2) for s in fixed_arr.shape]

    def norm01(a):
        lo, hi = np.percentile(a, [1, 99])
        return np.clip((a - lo) / max(hi - lo, 1e-6), 0, 1)

    views = [
        ("轴位", lambda v: v[zi, :, :]),
        ("冠位", lambda v: v[:, yi, :]),
        ("矢位", lambda v: v[:, :, xi]),
    ]
    fig, axes = plt.subplots(3, 4, figsize=(10.4, 7.8))
    for r, (name, cut) in enumerate(views):
        f = norm01(cut(fixed_arr).astype(np.float32))
        m0 = norm01(cut(moving_arr).astype(np.float32))
        m1 = norm01(cut(moved_arr).astype(np.float32))
        # 棋盘格：偶数块取 fixed、奇数块取 moved；错位会表现为方格边缘断裂
        blk = max(8, min(f.shape) // 10)
        rr, cc = np.indices(f.shape)
        checker = np.where(((rr // blk + cc // blk) % 2) == 0, f, m1)
        for c, (img, tag) in enumerate([(f, "固定图"), (m0, "浮动图(原)"),
                                        (m1, "浮动图(配准后)"), (checker, "棋盘叠加")]):
            ax = axes[r][c]
            ax.imshow(img, cmap="gray")
            ax.axis("off")
            if r == 0:
                ax.set_title(tag, fontsize=9)
            if c == 0:
                # axis("off") 会连 ylabel 一起藏起来，所以用 text 画方位名
                ax.text(-0.08, 0.5, name, transform=ax.transAxes, rotation=90,
                        va="center", ha="center", fontsize=9)
    fig.suptitle(title, fontsize=10)
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# 单对配准
# ---------------------------------------------------------------------------
@register(
    "register_pair", "多模态配准", "preprocess",
    "把一套浮动影像（MRI/PET/复查CT）对齐到固定影像（CT/MRI），"
    "刚体或仿射，Mattes 互信息驱动，输出重采样影像、变换矩阵与质量评估。",
    params=[
        {"key": "fixed", "label": "固定影像(参考)", "type": "text", "required": True,
         "help": "文件路径或 DICOM 序列目录"},
        {"key": "moving", "label": "浮动影像(待对齐)", "type": "text", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "transform", "label": "变换类型", "type": "select", "default": "affine",
         "choices": TRANSFORMS, "help": "同机同部位 rigid 够；跨中心/不同层厚用 affine"},
        {"key": "metric", "label": "相似度", "type": "select", "default": "mattes",
         "choices": METRICS, "help": "不同模态（CT↔MRI）必须用 mattes 互信息"},
        {"key": "sampling", "label": "采样比例", "type": "float", "default": 0.3,
         "help": "0.05–1；越大越稳也越慢。掩膜小时必须提高，否则优化器 3 步就停"},
        {"key": "bins", "label": "互信息直方图箱数", "type": "int", "default": 50},
        {"key": "shrink", "label": "首层降采样", "type": "int", "default": 0,
         "help": "0=按视野自动（128 体素以上用 4 倍）"},
        {"key": "seed", "label": "随机种子", "type": "int", "default": 20240},
    ],
    needs=("SimpleITK",),
    note="QC 不通过仍会输出产物并标「需复核」——是否采用由医生看对比图决定。",
)
def register_pair(fixed: str, moving: str, output_dir: str, transform: str = "affine",
                  metric: str = "mattes", sampling: float = 0.3, bins: int = 50,
                  shrink: int = 0, seed: int = 20240, run=None):
    sitk = require("SimpleITK", "影像配准")
    metric = str(metric or "mattes").lower()
    if metric not in METRICS:
        raise ValueError(f"metric 只能是 {METRICS}，收到 {metric!r}")
    sampling = float(sampling)
    if not 0.001 <= sampling <= 1.0:
        raise ValueError(f"采样比例要在 0.001–1，收到 {sampling}")

    t = ToolRun("多模态配准", run, tool="register_pair")
    out_root = Path(output_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    stage, log = _register_core(sitk, Path(fixed), Path(moving), out_root, transform,
                                metric, sampling, int(bins), int(shrink), int(seed),
                                t, prefix=stem_of(Path(moving)))
    t.res.add_table("优化过程", pd.DataFrame(log))
    t.res.add_metric("NMI 提升", round(stage["after"] - stage["before"], 3))
    for k in ("平移mm", "旋转度", "雅可比行列式"):
        t.res.add_metric(k, stage["stats"][k])
    t.res.add_table("质量评估", pd.DataFrame(stage["qc"]))
    bad = [r for r in stage["qc"] if r["判定"] != "通过"]
    if bad:
        t.res.warn("配准质量需复核：" + "；".join(r["项目"] for r in bad)
                   + "。请看「配准对比」图确认解剖是否对位。")
    t.ok(Path(moving), out_root / stage["moved"])
    return t.finish(
        note=f"变换矩阵已存 {stage['tfm']}；把同一矩阵应用到同序列的分割/剂量图时，"
             "用 sitk.Resample 且保持最近邻插值。")


def _register_core(sitk, fixed_path, moving_path, out_root, transform, metric,
                   sampling, bins, shrink, seed, t: ToolRun, prefix: str) -> tuple[dict, list]:
    """读图 → 校验 → 归一化 → 优化 → 重采样 → 评价 → 落盘。返回 (结果, 优化日志)。"""
    from ...core.gaputil import progress

    fixed_img = _load(fixed_path, sitk)
    moving_img = _load(moving_path, sitk)
    if fixed_img.GetDimension() != 3 or moving_img.GetDimension() != 3:
        raise ValueError(
            f"只支持 3D 影像（固定 {fixed_img.GetDimension()}D / "
            f"浮动 {moving_img.GetDimension()}D）。2D 请先做通道堆叠。")
    _reject_non_image(fixed_img, "固定影像")
    _reject_non_image(moving_img, "浮动影像")
    progress("读取完成，准备归一化")

    fixed_n = _robust_normalize(fixed_img)
    moving_n = _robust_normalize(moving_img)
    fixed_mask = _foreground_mask(fixed_n)
    moving_mask = _foreground_mask(moving_n)
    progress("前景掩膜已生成")

    shrink_f, smooth = _pyramid(fixed_img.GetSize(), shrink or None)
    tf, log = _run_registration(sitk, fixed_n, moving_n, fixed_mask, moving_mask,
                                transform, metric, shrink_f, smooth, sampling, bins,
                                seed, progress_cb=progress)

    moved = sitk.Resample(moving_img, fixed_img, tf, sitk.sitkLinear, 0.0,
                          sitk.sitkFloat32)
    moved_arr = sitk.GetArrayFromImage(moved)
    fixed_arr = sitk.GetArrayFromImage(fixed_img)
    mask_arr = sitk.GetArrayFromImage(fixed_mask) > 0
    ident = sitk.Resample(moving_img, fixed_img, sitk.Transform(3, sitk.sitkIdentity),
                          sitk.sitkLinear, 0.0, sitk.sitkFloat32)
    before = _nmi(fixed_arr, sitk.GetArrayFromImage(ident), None)
    after = _nmi(fixed_arr, moved_arr, None)
    stats = _transform_stats(sitk, tf, fixed_img)
    qc = _qc_rows(before, after, stats)

    out_root.mkdir(parents=True, exist_ok=True)
    moved_path = out_root / f"{prefix}_moved.nii.gz"
    sitk.WriteImage(moved, str(moved_path), True)
    tfm_path = out_root / f"{prefix}_transform.tfm"
    sitk.WriteTransform(tf, str(tfm_path))
    mat = np.array(tf.GetMatrix()).reshape(3, 3)
    trans = np.array(tf.GetTranslation())
    center = np.array(tf.GetCenter())
    # 4×4 齐次矩阵（SimpleITK 的约定：y = A(x - c) + t + c）
    homo = np.eye(4)
    homo[:3, :3] = mat
    homo[:3, 3] = trans + center - mat @ center
    mat_path = out_root / f"{prefix}_matrix4x4.txt"
    np.savetxt(str(mat_path), homo, fmt="%.8f",
               header="4x4 homogeneous matrix, row-major: y = M @ [x,1]")

    fig_path = out_root / f"{prefix}_registration_qc.png"
    fig = _qc_figure(fixed_arr, sitk.GetArrayFromImage(moving_img), moved_arr,
                     mask_arr, f"{Path(prefix).name} → 固定影像（{transform}, {metric}）")
    fig.savefig(fig_path, dpi=200, bbox_inches="tight")
    import matplotlib.pyplot as plt

    plt.close(fig)
    progress("产物已写出")
    return {
        "before": before, "after": after, "stats": stats, "qc": qc,
        "moved": moved_path.name, "tfm": str(tfm_path),
    }, log


# ---------------------------------------------------------------------------
# 批量配准
# ---------------------------------------------------------------------------
@register(
    "register_batch", "批量配准", "preprocess",
    "以一套影像为参考，把目录下所有个案（另一模态/另一时间点）逐个配准，"
    "每例一个子目录，输出重采样影像、变换矩阵、QC 表与对比图。",
    params=[
        {"key": "fixed", "label": "固定影像(参考)", "type": "text", "required": True},
        {"key": "moving_dir", "label": "浮动影像目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "输出目录", "type": "dir", "required": True},
        {"key": "pattern", "label": "文件名匹配", "type": "text", "default": "*.nii.gz",
         "help": "例如 *_T2.nii.gz；留空=全部影像"},
        {"key": "transform", "label": "变换类型", "type": "select", "default": "affine",
         "choices": TRANSFORMS},
        {"key": "metric", "label": "相似度", "type": "select", "default": "mattes",
         "choices": METRICS},
        {"key": "sampling", "label": "采样比例", "type": "float", "default": 0.3},
        {"key": "bins", "label": "直方图箱数", "type": "int", "default": 50},
        {"key": "shrink", "label": "首层降采样", "type": "int", "default": 0},
        {"key": "seed", "label": "随机种子", "type": "int", "default": 20240},
    ],
    needs=("SimpleITK",),
    note="参考图固定为一例：跨中心研究里参考图本身选错（如层厚过大）会拉低所有配准。",
)
def register_batch(fixed: str, moving_dir: str, output_dir: str, pattern: str = "*.nii.gz",
                   transform: str = "affine", metric: str = "mattes",
                   sampling: float = 0.3, bins: int = 50, shrink: int = 0,
                   seed: int = 20240, run=None):
    sitk = require("SimpleITK", "影像配准")
    src = Path(moving_dir)
    if not src.exists():
        raise FileNotFoundError(f"浮动影像目录不存在：{src}")
    pat = (pattern or "").strip() or "*"
    files = sorted(p for p in src.glob(pat) if p.is_file() and
                   p.name.lower().endswith(tuple(NII_SUFFIX)))
    if not files:
        files = iter_files(src, NII_SUFFIX)
    if not files:
        raise FileNotFoundError(f"{src} 下没有匹配 {pat} 的影像")

    t = ToolRun("批量配准", run, tool="register_batch")
    out_root = Path(output_dir)
    rows: list[dict] = []
    n_bad = 0
    for p in files:
        try:
            sub = out_root / stem_of(p)
            stage, _log = _register_core(sitk, Path(fixed), p, sub, transform, metric,
                                         float(sampling), int(bins), int(shrink),
                                         int(seed), t, prefix=stem_of(p))
            bad = [r["项目"] for r in stage["qc"] if r["判定"] != "通过"]
            n_bad += 1 if bad else 0
            rows.append({
                "个案": stem_of(p), "配准前NMI": round(stage["before"], 3),
                "配准后NMI": round(stage["after"], 3),
                "平移mm": stage["stats"]["平移mm"],
                "旋转度": stage["stats"]["旋转度"],
                "detJ": stage["stats"]["雅可比行列式"],
                "判定": "需复核" if bad else "通过",
                "说明": "；".join(bad) or "",
                "输出目录": str(sub),
            })
            t.ok(p, sub)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)

    if rows:
        df = pd.DataFrame(rows)
        t.res.add_table("配准汇总", df)
        t.res.add_metric("配准例数", len(rows))
        t.res.add_metric("需复核例数", n_bad)
        t.res.add_metric("平均配准后NMI", round(float(df["配准后NMI"].mean()), 3))
        if n_bad:
            t.res.warn(f"{n_bad} 例 QC 未通过（判定列标「需复核」）：先看这些例子的对比图，"
                       "常见原因是不同部位、不同扫描范围或金属伪影。")
    return t.finish(note="每例产物：moved 影像、transform.tfm、4×4 矩阵、QC 表与对比图。")
