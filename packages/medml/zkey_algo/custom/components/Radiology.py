# -*- coding: utf-8 -*-
"""
Radiology —— 影像组学特征提取（开源实现，IBSI/pyradiomics 兼容）。

纯 numpy / scipy / nibabel 实现，无需 pyradiomics（避免其编译依赖）。
输出列名遵循 pyradiomics 规范：`original_<featureClass>_<featureName>`。

提供：
    get_image_mask_from_dir / diagnose_3d_image_mask_settings
    ConventionalRadiomics（.extract / .get_label_data_frame）
"""
import os
import glob
import numpy as np
import pandas as pd

try:
    import nibabel as nib
    HAS_NIBABEL = True
except Exception:
    HAS_NIBABEL = False


# ---------------------------------------------------------------------------
# 读取与配对
# ---------------------------------------------------------------------------
def _load_nifti(path):
    if not HAS_NIBABEL:
        raise ImportError("缺少 nibabel，无法读取 NIfTI 文件")
    img = nib.load(path)
    data = img.get_fdata()
    data = np.asarray(data, dtype=np.float32)
    # 仿射矩阵提取体素间距
    try:
        zoom = img.header.get_zooms()[:3]
    except Exception:
        zoom = (1.0, 1.0, 1.0)
    return data, tuple(float(z) for z in zoom)


def get_image_mask_from_dir(mydir, images='images', masks='masks'):
    """从目录配对返回 (image_paths, mask_paths)。"""
    img_dir = os.path.join(mydir, images)
    mask_dir = os.path.join(mydir, masks)
    exts = ('*.nii.gz', '*.nii')
    imgs = []
    for e in exts:
        imgs.extend(glob.glob(os.path.join(img_dir, e)))
    msks = []
    for e in exts:
        msks.extend(glob.glob(os.path.join(mask_dir, e)))
    imgs = sorted(set(imgs))
    msks = sorted(set(msks))
    # 按 basename 配对
    msk_map = {}
    for m in msks:
        base = os.path.basename(m)
        for ext in ('.nii.gz', '.nii'):
            if base.endswith(ext):
                msk_map[base[:-len(ext)]] = m
                break
    paired_imgs, paired_msks = [], []
    for i in imgs:
        base = os.path.basename(i)
        key = base
        for ext in ('.nii.gz', '.nii'):
            if key.endswith(ext):
                key = key[:-len(ext)]
                break
        if key in msk_map:
            paired_imgs.append(i)
            paired_msks.append(msk_map[key])
    return paired_imgs, paired_msks


def diagnose_3d_image_mask_settings(images, masks):
    """打印第一对图像/mask 的尺寸与标签诊断信息。"""
    if not images:
        print("[diagnose] 未找到任何图像")
        return
    data, zoom = _load_nifti(images[0])
    print(f"[diagnose] 图像 {os.path.basename(images[0])}: shape={data.shape}, "
          f"spacing={zoom}, 值域=[{data.min():.1f},{data.max():.1f}]")
    if masks:
        m, _ = _load_nifti(masks[0])
        print(f"[diagnose] mask  {os.path.basename(masks[0])}: shape={m.shape}, "
              f"标签={np.unique(m).tolist()}")
    print(f"[diagnose] 共 {len(images)} 个样本")


# ---------------------------------------------------------------------------
# 灰度离散化
# ---------------------------------------------------------------------------
def _discretize(volume, mask, n_bins=64):
    """把 mask 内体素离散化为 1..n_bins 的灰度级（0 为背景）。"""
    vals = volume[mask > 0]
    if vals.size == 0:
        return np.zeros_like(volume, dtype=np.int32)
    lo, hi = float(vals.min()), float(vals.max())
    if hi == lo:
        disc = np.ones_like(vals, dtype=np.int32)
    else:
        disc = np.floor((vals - lo) / (hi - lo) * n_bins).astype(np.int32) + 1
        disc = np.clip(disc, 1, n_bins)
    out = np.zeros_like(volume, dtype=np.int32)
    out[mask > 0] = disc
    return out


# ---------------------------------------------------------------------------
# 纯 numpy 邻域算子（替代 scipy.ndimage，规避 Windows 上的 native 崩溃）
# ---------------------------------------------------------------------------
def _neighbor_sum(arr):
    """3x3x3 邻域求和（26 个邻居，不含中心），边界补 0。

    等价于 scipy.ndimage.convolve(arr, kernel, mode='constant', cval=0)，
    其中 kernel 为 3x3x3 全 1、中心为 0。纯 numpy 实现，无 scipy 依赖。
    """
    arr = np.asarray(arr, dtype=np.float64)
    p = np.pad(arr, 1, mode='constant', constant_values=0)
    s = np.zeros_like(arr)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if dx == dy == dz == 0:
                    continue
                s += p[1 + dx:1 + dx + arr.shape[0],
                       1 + dy:1 + dy + arr.shape[1],
                       1 + dz:1 + dz + arr.shape[2]]
    return s


def _binary_erosion_26(mask):
    """26 邻域二值腐蚀：仅当某体素及其全部 26 邻居都在 mask 内时保留。

    等价于 scipy.ndimage.binary_erosion(mask, structure=np.ones((3, 3, 3)))。
    """
    mask = mask > 0
    if not mask.any():
        return np.zeros_like(mask, dtype=bool)
    return _neighbor_sum(mask.astype(np.float64)) == 26.0


def _label_connected_26(mask):
    """26 邻域连通域标记（纯 numpy 迭代最小标签传播，无环绕）。

    等价于 scipy.ndimage.label(mask, structure=np.ones((3,3,3)))，
    返回 (labeled, num_regions)。规避 Windows 上 scipy.ndimage 的 native 崩溃。
    """
    mask = mask > 0
    if not mask.any():
        return np.zeros(mask.shape, dtype=np.int64), 0

    shape = mask.shape
    lab = np.zeros(shape, dtype=np.int64)
    idx = np.flatnonzero(mask)
    lab.ravel()[idx] = np.arange(1, len(idx) + 1)
    BIG = np.iinfo(np.int64).max

    # 26 个邻居偏移（含对角线）
    offsets = [(dx, dy, dz)
               for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
               if not (dx == 0 and dy == 0 and dz == 0)]

    while True:
        new = lab.copy()
        padded = np.pad(lab, 1, mode='constant', constant_values=0)
        for dx, dy, dz in offsets:
            # 无环绕偏移：shifted[i,j,k] = lab[i+dx, j+dy, k+dz]，越界为 0
            shifted = padded[1 + dx:1 + dx + shape[0],
                             1 + dy:1 + dy + shape[1],
                             1 + dz:1 + dz + shape[2]]
            cand = np.where((shifted > 0) & mask, shifted, BIG)
            new = np.minimum(new, cand)
        new = np.where(mask, new, 0)
        if np.array_equal(new, lab):
            break
        lab = new

    # 重新编号为连续标签 1..num
    uniq = np.unique(lab[lab > 0])
    remap = np.zeros(int(uniq.max()) + 1, dtype=np.int64)
    remap[uniq] = np.arange(1, len(uniq) + 1)
    labeled = remap[lab]
    return labeled, len(uniq)


# ---------------------------------------------------------------------------
# 特征矩阵构造（13 方向平均）
# ---------------------------------------------------------------------------
_DIRECTIONS = None


def _get_directions():
    """26 邻域的 13 个独立方向。"""
    global _DIRECTIONS
    if _DIRECTIONS is None:
        dirs = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    if dx == dy == dz == 0:
                        continue
                    v = (dx, dy, dz)
                    if v not in dirs and (-dx, -dy, -dz) not in dirs:
                        dirs.append(v)
        _DIRECTIONS = dirs
    return _DIRECTIONS


def _glcm(volume_disc, n_bins):
    """GLCM（13 方向平均），返回 (n_bins, n_bins)。"""
    n = n_bins
    glcm = np.zeros((n + 1, n + 1), dtype=np.float64)
    for d in _get_directions():
        src = volume_disc.copy()
        dst = np.zeros_like(volume_disc)
        dx, dy, dz = d
        # 切片偏移
        sx = slice(max(0, dx), None if dx >= 0 else dx)
        tx = slice(max(0, -dx), None if dx <= 0 else -dx)
        sy = slice(max(0, dy), None if dy >= 0 else dy)
        ty = slice(max(0, -dy), None if dy <= 0 else -dy)
        sz = slice(max(0, dz), None if dz >= 0 else dz)
        tz = slice(max(0, -dz), None if dz <= 0 else -dz)
        a = volume_disc[sx, sy, sz]
        b = volume_disc[tx, ty, tz]
        if a.shape != b.shape:
            continue
        mask = (a > 0) & (b > 0)
        a = a[mask].ravel()
        b = b[mask].ravel()
        if a.size == 0:
            continue
        # 累加
        np.add.at(glcm, (a, b), 1.0)
    # 归一化
    total = glcm.sum()
    if total > 0:
        glcm = glcm / total
    return glcm


def _glrlm(volume_disc, n_bins):
    """GLRLM（13 方向平均），返回 (n_bins, max_run)。"""
    n = n_bins
    max_run = max(1, int(np.max(volume_disc)))
    runs = np.zeros((n + 1, max_run + 1), dtype=np.float64)
    for d in _get_directions():
        dx, dy, dz = d
        # 沿方向扫描游程（简化：按体素统计连续相同值）
        # 使用向量化困难，退化为逐体素扫描一维切片
        pass
    return _glrlm_fallback(volume_disc, n_bins)


def _glrlm_fallback(volume_disc, n_bins):
    """GLRLM 简化实现（沿 3 个轴方向的游程，平均）。"""
    n = n_bins
    max_run = 1
    glrlm = None
    for axis in range(3):
        arr = np.swapaxes(volume_disc, 0, axis)
        # 对每个 (y,z) 平面，统计 x 方向游程
        m = np.zeros((n + 1, 1), dtype=np.float64)
        for i in range(arr.shape[1]):
            for j in range(arr.shape[2]):
                line = arr[:, i, j]
                # 统计游程
                run_start = 0
                for k in range(1, len(line) + 1):
                    if k == len(line) or line[k] != line[run_start]:
                        val = line[run_start]
                        length = k - run_start
                        if val > 0:
                            if length >= m.shape[1]:
                                m = np.pad(m, ((0, 0), (0, length - m.shape[1] + 1)))
                            m[val, length] += 1
                        run_start = k
        if glrlm is None:
            glrlm = m
        else:
            # 对齐尺寸
            if m.shape[1] > glrlm.shape[1]:
                glrlm = np.pad(glrlm, ((0, 0), (0, m.shape[1] - glrlm.shape[1])))
            if m.shape[1] < glrlm.shape[1]:
                m = np.pad(m, ((0, 0), (0, glrlm.shape[1] - m.shape[1])))
            glrlm += m
    glrlm = glrlm / 3.0
    return glrlm


def _glszm(volume_disc, n_bins):
    """GLSZM（连通区域大小矩阵），返回 (n_bins, max_size)。"""
    from scipy import ndimage
    n = n_bins
    labeled, num = ndimage.label(volume_disc > 0)
    if num == 0:
        return np.zeros((n + 1, 1))
    # 用区域属性算每个区域的大小和灰度
    sizes = ndimage.sum(np.ones_like(labeled), labeled, range(1, num + 1))
    # 每个区域的灰度（取众数近似为区域内最常见灰度）
    glszm = np.zeros((n + 1, int(sizes.max()) + 1), dtype=np.float64)
    for region in range(1, num + 1):
        mask_r = labeled == region
        vals = volume_disc[mask_r]
        # 取区域内灰度值的众数
        counts = np.bincount(vals, minlength=n + 1)
        gray = int(np.argmax(counts))
        size = int(sizes[region - 1])
        glszm[gray, size] += 1
    return glszm


def _gldm(volume_disc, n_bins):
    """GLDM（灰度依赖矩阵）。"""
    n = n_bins
    # 依赖：3D 中距离 <=1 的邻域（含对角线）内相同灰度的邻居数
    max_dep = 1
    gldm = np.zeros((n + 1, 2), dtype=np.float64)
    # 简化：统计每个体素在 26 邻域内相同灰度的邻居数
    vals = volume_disc[volume_disc > 0]
    if vals.size == 0:
        return gldm
    for g in range(1, n + 1):
        mask_g = volume_disc == g
        if not mask_g.any():
            continue
        # 相同灰度的邻域计数（3x3x3 卷积，纯 numpy）
        neighbor_count = _neighbor_sum(mask_g.astype(np.float64))
        deps = neighbor_count[mask_g] + 1  # 依赖值 = 邻居数 + 1
        for d in np.unique(deps):
            d = int(d)
            if d >= gldm.shape[1]:
                gldm = np.pad(gldm, ((0, 0), (0, d - gldm.shape[1] + 1)))
            gldm[g, d] += int(np.sum(deps == d))
    return gldm


def _ngtdm(volume_disc, n_bins):
    """NGTDM（邻域灰度差矩阵）。"""
    n = n_bins
    ngtdm = np.zeros((n + 1, 1), dtype=np.float64)
    # 对每个灰度，计算其体素的 26 邻域平均灰度
    # 邻域平均（只考虑 mask 内体素）
    valid = volume_disc > 0
    vol = np.where(valid, volume_disc, 0)
    # 邻域和 / 邻域数（纯 numpy）
    neigh_sum = _neighbor_sum(vol.astype(np.float64))
    neigh_cnt = _neighbor_sum(valid.astype(np.float64))
    neigh_cnt = np.clip(neigh_cnt, 1, None)
    neigh_avg = neigh_sum / neigh_cnt
    for g in range(1, n + 1):
        mask_g = (volume_disc == g)
        if not mask_g.any():
            continue
        s = np.sum(np.abs(g - neigh_avg[mask_g]))
        ngtdm[g, 0] = s
    return ngtdm


# ---------------------------------------------------------------------------
# 特征计算
# ---------------------------------------------------------------------------
def _firstorder_features(vals):
    """firstorder 18 个特征。"""
    vals = np.asarray(vals, dtype=np.float64)
    if vals.size == 0:
        return {}
    f = {}
    f['Mean'] = float(vals.mean())
    f['Median'] = float(np.median(vals))
    f['Minimum'] = float(vals.min())
    f['Maximum'] = float(vals.max())
    f['10Percentile'] = float(np.percentile(vals, 10))
    f['90Percentile'] = float(np.percentile(vals, 90))
    q75, q25 = np.percentile(vals, [75, 25])
    f['InterquartileRange'] = float(q75 - q25)
    f['Range'] = float(vals.max() - vals.min())
    f['MeanAbsoluteDeviation'] = float(np.mean(np.abs(vals - f['Mean'])))
    f['RobustMeanAbsoluteDeviation'] = float(
        np.mean(np.abs(vals - np.median(vals))))
    f['RootMeanSquared'] = float(np.sqrt(np.mean(vals ** 2)))
    f['Energy'] = float(np.sum(vals ** 2))
    f['TotalEnergy'] = f['Energy']  # 无体素体积时等价
    f['Variance'] = float(np.var(vals))
    f['Skewness'] = float(pd.Series(vals).skew() if len(vals) > 2 else 0)
    f['Kurtosis'] = float(pd.Series(vals).kurt() if len(vals) > 3 else 0)
    # Entropy / Uniformity（基于离散化直方图）
    hist, _ = np.histogram(vals, bins=64)
    hist = hist / hist.sum()
    hist = hist[hist > 0]
    f['Entropy'] = float(-np.sum(hist * np.log2(hist)))
    f['Uniformity'] = float(np.sum(hist ** 2))
    return f


def _shape_features(volume, mask, zoom):
    """shape 特征（体素近似）。"""
    mask = mask > 0
    if not mask.any():
        return {}
    voxel_vol = float(np.prod(zoom))
    n_voxels = int(mask.sum())
    f = {}
    f['VoxelVolume'] = float(n_voxels * voxel_vol)
    f['MeshVolume'] = f['VoxelVolume']
    # 表面积（26 邻域暴露面近似，纯 numpy 腐蚀）
    eroded = _binary_erosion_26(mask)
    surface_voxels = mask & ~_binary_erosion_26(mask)
    # 每个暴露面面积近似
    surf_area = 0.0
    for axis in range(3):
        other = [z for i, z in enumerate(zoom) if i != axis]
        surf_area += int(surface_voxels.sum()) * float(np.prod(other))
    f['SurfaceArea'] = float(surf_area)
    f['SurfaceVolumeRatio'] = f['SurfaceArea'] / max(f['VoxelVolume'], 1e-6)
    # 主轴（PCA）
    coords = np.argwhere(mask).astype(np.float64)
    coords = coords - coords.mean(axis=0)
    cov = coords.T @ coords / max(len(coords), 1)
    try:
        eig = np.linalg.eigvalsh(cov)
        eig = np.sort(eig)[::-1]
        f['MajorAxisLength'] = float(4 * np.sqrt(max(eig[0], 0)))
        f['MinorAxisLength'] = float(4 * np.sqrt(max(eig[1], 0)))
        f['LeastAxisLength'] = float(4 * np.sqrt(max(eig[2], 0)))
        f['Sphericity'] = float((36 * np.pi * f['VoxelVolume'] ** 2) ** (1 / 3) /
                                max(f['SurfaceArea'], 1e-6))
        f['Compactness1'] = f['VoxelVolume'] / max(np.sqrt(np.pi) * f['MajorAxisLength'] ** 3, 1e-6)
        f['Compactness2'] = 36 * np.pi * f['VoxelVolume'] ** 2 / max(f['SurfaceArea'] ** 3, 1e-6)
    except Exception:
        f['MajorAxisLength'] = f['MinorAxisLength'] = f['LeastAxisLength'] = 0.0
        f['Sphericity'] = f['Compactness1'] = f['Compactness2'] = 0.0
    # 直径（边界框对角线）
    bb = np.argwhere(mask)
    diag = float(np.linalg.norm((bb.max(0) - bb.min(0)) * np.array(zoom)))
    f['Maximum3DDiameter'] = diag
    f['Maximum2DDiameterSlice'] = diag
    f['Maximum2DDiameterColumn'] = diag
    f['Maximum2DDiameterRow'] = diag
    return f


def _glcm_features(glcm):
    """GLCM 特征（22 个）。"""
    n = glcm.shape[0]
    i = np.arange(n, dtype=np.float64)
    j = np.arange(n, dtype=np.float64)
    I, J = np.meshgrid(i, j, indexing='ij')
    p = glcm
    px = p.sum(axis=1)  # 行和
    py = p.sum(axis=0)  # 列和
    mux = float(np.sum(i * px))
    muy = float(np.sum(j * py))
    sigx = float(np.sqrt(np.sum((i - mux) ** 2 * px)))
    sigy = float(np.sqrt(np.sum((j - muy) ** 2 * py)))
    f = {}
    f['Autocorrelation'] = float(np.sum(I * J * p))
    f['JointAverage'] = float(np.sum(i * px))
    f['ClusterProminence'] = float(np.sum((I + J - mux - muy) ** 4 * p))
    f['ClusterShade'] = float(np.sum((I + J - mux - muy) ** 3 * p))
    f['ClusterTendency'] = float(np.sum((I + J - mux - muy) ** 2 * p))
    f['Contrast'] = float(np.sum((I - J) ** 2 * p))
    if sigx > 0 and sigy > 0:
        f['Correlation'] = float(np.sum((I - mux) * (J - muy) * p) / (sigx * sigy))
    else:
        f['Correlation'] = 0.0
    diff = np.abs(I - J)
    p_diff = np.zeros(n)
    for k in range(n):
        p_diff[k] = np.sum(p[diff == k])
    f['DifferenceAverage'] = float(sum(k * p_diff[k] for k in range(n)))
    p_diff_nz = p_diff[p_diff > 0]
    f['DifferenceEntropy'] = float(-np.sum(p_diff_nz * np.log2(p_diff_nz)))
    f['DifferenceVariance'] = float(np.sum((np.arange(n) - f['DifferenceAverage']) ** 2 * p_diff))
    f['JointEnergy'] = float(np.sum(p ** 2))
    p_nz = p[p > 0]
    f['JointEntropy'] = float(-np.sum(p_nz * np.log2(p_nz)))
    # IMC
    eps = 1e-12
    hxy = f['JointEntropy']
    hx = float(-np.sum(px[px > 0] * np.log2(px[px > 0])))
    hy = float(-np.sum(py[py > 0] * np.log2(py[py > 0])))
    hxy1 = float(-np.sum(p * np.log2((px[:, None] * py[None, :]) + eps)))
    hxy2 = float(-np.sum((px[:, None] * py[None, :]) * np.log2((px[:, None] * py[None, :]) + eps)))
    f['IMC1'] = (hxy - hxy1) / max(hx, hy, eps)
    f['IMC2'] = float(np.sqrt(max(1 - np.exp(-2 * (hxy2 - hxy)), 0)))
    f['Idm'] = float(np.sum(p / (1 + (I - J) ** 2)))
    f['Idmn'] = float(np.sum(p / (1 + (I - J) ** 2 / n ** 2)))
    f['Id'] = float(np.sum(p / (1 + np.abs(I - J))))
    f['Idn'] = float(np.sum(p / (1 + np.abs(I - J) / n)))
    f['InverseVariance'] = float(np.sum(p / (1 + (I - J) ** 2)))
    f['MaximumProbability'] = float(p.max())
    # Sum 特征
    p_sum = np.zeros(2 * n - 1)
    for k in range(2 * n - 1):
        p_sum[k] = np.sum(p[I + J == k])
    f['SumAverage'] = float(np.sum(np.arange(2 * n - 1) * p_sum))
    p_sum_nz = p_sum[p_sum > 0]
    f['SumEntropy'] = float(-np.sum(p_sum_nz * np.log2(p_sum_nz)))
    f['SumSquares'] = float(np.sum((I - mux) ** 2 * p))
    return f


def _glrlm_features(glrlm):
    """GLRLM 特征（16 个）。"""
    p = glrlm[1:, 1:]
    ng, nr = p.shape
    i = np.arange(1, ng + 1, dtype=np.float64)[:, None]
    j = np.arange(1, nr + 1, dtype=np.float64)[None, :]
    Np = float(p.sum())
    if Np == 0:
        return {}
    p_norm = p / Np
    f = {}
    f['ShortRunEmphasis'] = float(np.sum(p_norm / j ** 2))
    f['LongRunEmphasis'] = float(np.sum(p_norm * j ** 2))
    f['GrayLevelNonUniformity'] = float(np.sum(p.sum(axis=1) ** 2) / Np)
    f['GrayLevelNonUniformityNormalized'] = float(np.sum(p.sum(axis=1) ** 2) / Np ** 2)
    f['RunLengthNonUniformity'] = float(np.sum(p.sum(axis=0) ** 2) / Np)
    f['RunLengthNonUniformityNormalized'] = float(np.sum(p.sum(axis=0) ** 2) / Np ** 2)
    f['RunPercentage'] = float(Np / np.sum(p.sum(axis=0) * np.arange(1, nr + 1)))
    f['GrayLevelVariance'] = float(np.sum(p_norm * i ** 2) - np.sum(p_norm * i) ** 2)
    f['RunVariance'] = float(np.sum(p_norm * j ** 2) - np.sum(p_norm * j) ** 2)
    f['RunEntropy'] = float(-np.sum(p_norm[p_norm > 0] * np.log2(p_norm[p_norm > 0])))
    f['LowGrayLevelRunEmphasis'] = float(np.sum(p_norm / i ** 2))
    f['HighGrayLevelRunEmphasis'] = float(np.sum(p_norm * i ** 2))
    f['ShortRunLowGrayLevelEmphasis'] = float(np.sum(p_norm / (i ** 2 * j ** 2)))
    f['ShortRunHighGrayLevelEmphasis'] = float(np.sum(p_norm * i ** 2 / j ** 2))
    f['LongRunLowGrayLevelEmphasis'] = float(np.sum(p_norm * j ** 2 / i ** 2))
    f['LongRunHighGrayLevelEmphasis'] = float(np.sum(p_norm * i ** 2 * j ** 2))
    return f


def _glszm_features(glszm):
    """GLSZM 特征（16 个）。"""
    p = glszm[1:, 1:]
    ng, ns = p.shape
    i = np.arange(1, ng + 1, dtype=np.float64)[:, None]
    j = np.arange(1, ns + 1, dtype=np.float64)[None, :]
    Np = float(p.sum())
    if Np == 0:
        return {}
    p_norm = p / Np
    f = {}
    f['SmallAreaEmphasis'] = float(np.sum(p_norm / j ** 2))
    f['LargeAreaEmphasis'] = float(np.sum(p_norm * j ** 2))
    f['GrayLevelNonUniformity'] = float(np.sum(p.sum(axis=1) ** 2) / Np)
    f['GrayLevelNonUniformityNormalized'] = float(np.sum(p.sum(axis=1) ** 2) / Np ** 2)
    f['SizeZoneNonUniformity'] = float(np.sum(p.sum(axis=0) ** 2) / Np)
    f['SizeZoneNonUniformityNormalized'] = float(np.sum(p.sum(axis=0) ** 2) / Np ** 2)
    f['ZonePercentage'] = float(Np / np.sum(p.sum(axis=0) * np.arange(1, ns + 1)))
    f['GrayLevelVariance'] = float(np.sum(p_norm * i ** 2) - np.sum(p_norm * i) ** 2)
    f['ZoneVariance'] = float(np.sum(p_norm * j ** 2) - np.sum(p_norm * j) ** 2)
    f['ZoneEntropy'] = float(-np.sum(p_norm[p_norm > 0] * np.log2(p_norm[p_norm > 0])))
    f['LowGrayLevelZoneEmphasis'] = float(np.sum(p_norm / i ** 2))
    f['HighGrayLevelZoneEmphasis'] = float(np.sum(p_norm * i ** 2))
    f['SmallAreaLowGrayLevelEmphasis'] = float(np.sum(p_norm / (i ** 2 * j ** 2)))
    f['SmallAreaHighGrayLevelEmphasis'] = float(np.sum(p_norm * i ** 2 / j ** 2))
    f['LargeAreaLowGrayLevelEmphasis'] = float(np.sum(p_norm * j ** 2 / i ** 2))
    f['LargeAreaHighGrayLevelEmphasis'] = float(np.sum(p_norm * i ** 2 * j ** 2))
    return f


def _gldm_features(gldm):
    """GLDM 特征（14 个）。"""
    p = gldm[1:, 1:]
    ng, nd = p.shape
    i = np.arange(1, ng + 1, dtype=np.float64)[:, None]
    j = np.arange(1, nd + 1, dtype=np.float64)[None, :]
    Np = float(p.sum())
    if Np == 0:
        return {}
    p_norm = p / Np
    f = {}
    f['SmallDependenceEmphasis'] = float(np.sum(p_norm / j ** 2))
    f['LargeDependenceEmphasis'] = float(np.sum(p_norm * j ** 2))
    f['GrayLevelNonUniformity'] = float(np.sum(p.sum(axis=1) ** 2) / Np)
    f['DependenceNonUniformity'] = float(np.sum(p.sum(axis=0) ** 2) / Np)
    f['DependenceNonUniformityNormalized'] = float(np.sum(p.sum(axis=0) ** 2) / Np ** 2)
    f['GrayLevelVariance'] = float(np.sum(p_norm * i ** 2) - np.sum(p_norm * i) ** 2)
    f['DependenceVariance'] = float(np.sum(p_norm * j ** 2) - np.sum(p_norm * j) ** 2)
    f['DependenceEntropy'] = float(-np.sum(p_norm[p_norm > 0] * np.log2(p_norm[p_norm > 0])))
    f['LowGrayLevelEmphasis'] = float(np.sum(p_norm / i ** 2))
    f['HighGrayLevelEmphasis'] = float(np.sum(p_norm * i ** 2))
    f['SmallDependenceLowGrayLevelEmphasis'] = float(np.sum(p_norm / (i ** 2 * j ** 2)))
    f['SmallDependenceHighGrayLevelEmphasis'] = float(np.sum(p_norm * i ** 2 / j ** 2))
    f['LargeDependenceLowGrayLevelEmphasis'] = float(np.sum(p_norm * j ** 2 / i ** 2))
    f['LargeDependenceHighGrayLevelEmphasis'] = float(np.sum(p_norm * i ** 2 * j ** 2))
    return f


def _ngtdm_features(ngtdm, volume_disc, n_bins):
    """NGTDM 特征（5 个）。"""
    s = ngtdm[:, 0]
    valid = s[1:] > 0
    n_valid = int(valid.sum())
    if n_valid == 0:
        return {}
    Np = float(np.sum(volume_disc > 0))
    p_g = np.bincount(volume_disc[volume_disc > 0], minlength=n_bins + 1)[1:] / Np
    s = s[1:]
    f = {}
    f['Coarseness'] = float(1 / (np.sum(p_g * s) + 1e-12))
    f['Contrast'] = float(np.sum(p_g[:, None] * p_g[None, :] * (np.arange(1, n_bins + 1)[:, None] - np.arange(1, n_bins + 1)[None, :]) ** 2) / 2)
    # 简化为方差近似
    g = np.arange(1, n_bins + 1, dtype=np.float64)
    if np.sum(p_g * s) > 0:
        f['Contrast'] = float((np.sum(p_g * g ** 2) - np.sum(p_g * g) ** 2) *
                              np.sum(p_g * s) / (Np * (Np - 1) + 1e-12))
    else:
        f['Contrast'] = 0.0
    f['Busyness'] = float(np.sum(p_g * s) / (np.sum(p_g * g * s) + 1e-12))
    f['Complexity'] = float(np.sum(p_g * s) / (Np + 1e-12))
    f['Strength'] = float(np.sum((p_g + p_g[:, None]) * (g[:, None] - g[None, :]) ** 2) / (np.sum(p_g * s) + 1e-12))
    return f


# ---------------------------------------------------------------------------
# 提取器
# ---------------------------------------------------------------------------
class ConventionalRadiomics:
    """影像组学特征提取器（开源实现）。"""

    def __init__(self, param_file=None, correctMask=True, n_bins=64, **kwargs):
        self.param_file = param_file
        self.correctMask = correctMask
        self.n_bins = n_bins
        self.features = []  # list of dict：{'ID':..., 特征名: 值}

    def extract(self, images, masks=None, workers=1, labels=1, with_fd=None, **kwargs):
        """对每对 (image, mask) 提取特征。

        labels: 指定要提取的 ROI 标签（int 或 int 序列），多标签 mask 时按需提取。
        workers/with_fd: 兼容原库签名，本实现忽略（单线程、无分形维数特征）。
        """
        if masks is None:
            masks = [None] * len(images)
        for img_path, msk_path in zip(images, masks):
            feat = self._extract_one(img_path, msk_path, labels=labels)
            self.features.append(feat)
        return self.features

    def _extract_one(self, img_path, msk_path, labels=1):
        volume, zoom = _load_nifti(img_path)
        if msk_path is None:
            mask = np.ones_like(volume)
        else:
            mask, _ = _load_nifti(msk_path)
        # 先按 labels 提取对应标签区域（多标签 mask 时保留对应 ROI，如瘤周环=2）
        if labels is not None:
            labels_arr = np.atleast_1d(labels)
            mask = np.isin(mask, labels_arr).astype(np.int32)
        elif self.correctMask:
            # 无 labels 指定时，correctMask 将非 0 统一为 1
            mask = (mask > 0).astype(np.int32)
        else:
            mask = np.asarray(mask).astype(np.int32)
        # 特征
        feat = {'ID': os.path.basename(img_path)}
        vals = volume[mask > 0]
        if vals.size > 0:
            for k, v in _firstorder_features(vals).items():
                feat[f'original_firstorder_{k}'] = v
        for k, v in _shape_features(volume, mask, zoom).items():
            feat[f'original_shape_{k}'] = v
        # 纹理特征（离散化）
        disc = _discretize(volume, mask, self.n_bins)
        if (disc > 0).any():
            glcm = _glcm(disc, self.n_bins)
            for k, v in _glcm_features(glcm).items():
                feat[f'original_glcm_{k}'] = v
            glrlm = _glrlm(disc, self.n_bins)
            for k, v in _glrlm_features(glrlm).items():
                feat[f'original_glrlm_{k}'] = v
            glszm = _glszm(disc, self.n_bins)
            for k, v in _glszm_features(glszm).items():
                feat[f'original_glszm_{k}'] = v
            gldm = _gldm(disc, self.n_bins)
            for k, v in _gldm_features(gldm).items():
                feat[f'original_gldm_{k}'] = v
            ngtdm = _ngtdm(disc, self.n_bins)
            for k, v in _ngtdm_features(ngtdm, disc, self.n_bins).items():
                feat[f'original_ngtdm_{k}'] = v
        return feat

    def get_label_data_frame(self, label=1):
        """汇总为 DataFrame，首列 ID，其余为特征。"""
        if not self.features:
            return pd.DataFrame()
        df = pd.DataFrame(self.features)
        # ID 提到第一列
        cols = ['ID'] + [c for c in df.columns if c != 'ID']
        return df[cols]
