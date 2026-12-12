"""中医客观化：舌象特征、脉波特征、证候评分、体质辨识。

三条线的共同点
------------
中医四诊客观化的核心不是"AI 黑箱"，而是**先把可测量的量定义清楚**：
舌色的 L*a*b* 与光泽、脉波的上升时间与谐波比、证候条目的加权得分。
本模块给的是这些量的可复现定义与计算，不替代医生的判断。

输入约定
--------
* 舌象：RGB 图像（PIL 可读），需在**固定光源/白平衡**下拍摄；本模块不做色彩校正，
  而是在结果里输出原始色度值，跨设备比较前必须先做白平衡标定。
* 脉波：一维压力波形 + 采样率（Hz），单周期或多周期均可（会按峰值切分）。
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import signal as sps
from scipy import stats as st

from ..core.config import RunContext
from ..core.io import style
from ..core.result import Result

#: 9 种体质的标准名称（《中医体质分类与判定》ZYYXH/T157-2009）
CONSTITUTIONS = ("平和质", "气虚质", "阳虚质", "阴虚质", "痰湿质", "湿热质", "血瘀质", "气郁质", "特禀质")


# ---------------------------------------------------------------------------
# 舌象
# ---------------------------------------------------------------------------
def _rgb_to_hsv(rgb: np.ndarray) -> np.ndarray:
    from matplotlib.colors import rgb_to_hsv

    return rgb_to_hsv(rgb)


def tongue_features(image) -> dict:
    """舌象特征：色度（Lab）、亮度、饱和度、纹理熵、高光比例。

    ``image`` 可为路径或 H×W×3 的 0–1 数组（已裁剪到舌体，避免嘴唇/牙齿污染）。
    """
    if isinstance(image, (str, bytes)) or hasattr(image, "__fspath__"):
        from PIL import Image

        arr = np.asarray(Image.open(image).convert("RGB"), dtype=float) / 255.0
    else:
        arr = np.asarray(image, dtype=float)
        if arr.max() > 1.0:
            arr = arr / 255.0
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError("需要 H×W×3 的 RGB 图像")

    from ..spectra import cielab_from_rgb

    flat = arr.reshape(-1, 3)
    lab = cielab_from_rgb(flat * 255.0)
    hsv = _rgb_to_hsv(arr)
    gray = arr.mean(axis=2)
    hist, _ = np.histogram(gray, bins=32, range=(0, 1))
    prob = hist / max(hist.sum(), 1)
    nz = prob[prob > 0]
    entropy = float(-(nz * np.log2(nz)).sum())
    # 高光比例：亮度前 2% 且近饱和，反映舌面津液
    gloss = float((hsv[..., 2] > 0.92).mean())
    # 纹理：梯度幅值均值（裂纹/芒刺会抬高）
    gy, gx = np.gradient(gray)
    edge = float(np.sqrt(gx**2 + gy**2).mean())

    return {
        "L_mean": round(float(lab["mean"]["L"]), 2),
        "a_mean": round(float(lab["mean"]["a"]), 2),
        "b_mean": round(float(lab["mean"]["b"]), 2),
        "L_sd": round(float(np.std(lab["L"])), 2),
        "a_sd": round(float(np.std(lab["a"])), 2),
        "b_sd": round(float(np.std(lab["b"])), 2),
        "saturation_mean": round(float(hsv[..., 1].mean()), 3),
        "value_mean": round(float(hsv[..., 2].mean()), 3),
        "texture_entropy": round(entropy, 3),
        "gloss_ratio": round(gloss, 4),
        "edge_density": round(edge, 4),
        "hue_mean": round(float(hsv[..., 0].mean()) * 360, 1),
    }


def tongue_color_class(features: dict) -> str:
    """按 a*/b* 给出粗略舌色/舌苔倾向（**辅助提示，不作诊断**）。"""
    a, b, L = features["a_mean"], features["b_mean"], features["L_mean"]
    if L < 35:
        return "舌质偏暗（建议排除拍摄曝光不足）"
    if a > 22:
        return "舌质偏红"
    if a < 10 and b < 8:
        return "舌质偏淡"
    if b > 20:
        return "苔偏黄"
    if L > 70 and b < 12:
        return "苔偏白"
    return "色度在参考范围"


# ---------------------------------------------------------------------------
# 脉波
# ---------------------------------------------------------------------------
def pulse_features(wave, fs: float = 200.0) -> dict:
    """脉波时域/频域特征。

    临床对应的量：心率、主波幅、上升时间（反映射血速度）、
    h1/h2 谐波比（与血管阻力相关）、重搏波比例（反射波强度）。
    """
    x = np.asarray(wave, dtype=float).reshape(-1)
    if x.size < int(fs * 2):
        raise ValueError(f"波形过短（{x.size} 点），至少需要 2 秒数据")
    x = x - np.mean(x)

    # 峰值检测估计周期
    peaks, _ = sps.find_peaks(x, distance=int(fs * 0.3), prominence=np.std(x) * 0.5)
    if peaks.size < 2:
        raise ValueError("未检测到足够脉搏周期，检查波形质量或采样率")
    periods = np.diff(peaks) / fs
    hr = 60.0 / float(np.median(periods))

    # 以"谷→峰"作为上升支：用负峰找谷，避免从波峰开始切导致上升时间为 0
    troughs, _ = sps.find_peaks(-x, distance=int(fs * 0.3), prominence=np.std(x) * 0.4)
    peak1 = int(peaks[0])
    prev_troughs = troughs[troughs < peak1]
    start = int(prev_troughs[-1]) if prev_troughs.size else 0
    up = x[start: peak1 + 1]
    base, top = float(up.min()), float(up.max())
    amp = float(top - base)
    lo_thr = base + 0.1 * amp
    hi_thr = base + 0.9 * amp
    i10 = int(np.argmax(up >= lo_thr))
    i90 = int(np.argmax(up >= hi_thr))
    rise_time_ms = float((i90 - i10) / fs * 1000)
    seg = x[peak1: int(peaks[1])] if peaks.size > 1 else x[peak1:]
    peak_idx = 0

    # 谐波：h1/h2 幅值比
    n = len(x)
    spec = np.abs(np.fft.rfft(x * np.hanning(n)))
    freqs = np.fft.rfftfreq(n, d=1 / fs)
    f0 = hr / 60.0
    def _amp_at(f: float) -> float:
        idx = int(np.argmin(np.abs(freqs - f)))
        return float(spec[idx])
    h1, h2, h3 = _amp_at(f0), _amp_at(2 * f0), _amp_at(3 * f0)

    # 重搏波：峰值之后的次高峰
    after = seg[peak_idx:]
    if len(after) > 3:
        d2, _ = sps.find_peaks(after, prominence=amp * 0.02)
        dicrotic = float(after[d2[0]] - base) / amp if d2.size else float("nan")
    else:
        dicrotic = float("nan")

    return {
        "heart_rate": round(hr, 1),
        "amplitude": round(amp, 4),
        "rise_time_ms": round(rise_time_ms, 1),
        "h1_h2_ratio": round(h1 / h2, 3) if h2 > 0 else None,
        "h1_h3_ratio": round(h1 / h3, 3) if h3 > 0 else None,
        "dicrotic_ratio": round(dicrotic, 3) if dicrotic == dicrotic else None,
        "spectral_entropy": round(float(-(lambda p: (p[p > 0] * np.log2(p[p > 0])).sum())(
            spec / max(spec.sum(), 1e-12))), 3),
        "n_cycles": int(peaks.size),
    }


def pulse_class(features: dict) -> str:
    """按上升时间与谐波比给出粗分类提示（弦/滑/细等需结合医生指下感觉）。"""
    rt = features.get("rise_time_ms") or 0
    h = features.get("h1_h2_ratio") or 0
    if rt and rt < 90:
        return "上升支陡（偏弦/数脉倾向）"
    if h and h > 3:
        return "主波突出、谐波衰减快（偏弦脉倾向）"
    if h and 0 < h < 1.5:
        return "谐波丰富（偏滑脉倾向）"
    return "波形未见明显倾向"


# ---------------------------------------------------------------------------
# 证候与体质
# ---------------------------------------------------------------------------
def syndrome_score(df: pd.DataFrame, items: list[str], weights: dict[str, float] | None = None,
                   cutoff: float = 60.0) -> pd.DataFrame:
    """证候加权评分：条目归一化后加权求和 → 0–100 分，≥cutoff 判为"成立"。

    ``items`` 为症状/体征列（0/1 或 0–3 等级），``weights`` 为各条目权重（默认等权）。
    """
    data = df[items].apply(pd.to_numeric, errors="coerce").fillna(0)
    w = np.array([float((weights or {}).get(c, 1.0)) for c in items])
    raw = data.to_numpy(float) @ w
    max_raw = float((data.max() if len(data) else 0).clip(lower=1).to_numpy(float) @ w) or 1.0
    score = np.clip(raw / max_raw * 100, 0, 100)
    out = df.copy()
    out["证候得分"] = score.round(1)
    out["证候判定"] = np.where(score >= cutoff, "成立", "不成立")
    return out


def constitution(df: pd.DataFrame, item_map: dict[str, list[str]],
                 cutoff: float = 60.0) -> pd.DataFrame:
    """九种体质评分。

    ``item_map`` 形如 ``{"气虚质": ["疲乏", "气短"], "阳虚质": [...], ...}``，
    每个条目 1–5 分（《中医体质分类与判定》用 5 级量表）。
    得分 = (原始分 − 条目数) / (条目数 × 4) × 100，与官方转化分公式一致。
    """
    out = df.copy()
    scores = {}
    for name in CONSTITUTIONS:
        cols = [c for c in item_map.get(name, []) if c in df.columns]
        if not cols:
            continue
        raw = df[cols].apply(pd.to_numeric, errors="coerce").fillna(1).sum(axis=1)
        k = len(cols)
        scores[name] = ((raw - k) / (k * 4) * 100).round(1)
    for name, s in scores.items():
        out[f"{name}_得分"] = s
    if scores:
        mat = pd.DataFrame(scores)
        out["主体质"] = mat.idxmax(axis=1)
        out["是否偏颇"] = np.where(mat.drop(columns=["平和质"], errors="ignore").max(axis=1) >= cutoff,
                                   "偏颇体质", "平和")
    return out


# ---------------------------------------------------------------------------
# 统一入口
# ---------------------------------------------------------------------------
def tcm_report(kind: str, run: RunContext | None = None, **kwargs) -> Result:
    """``kind`` ∈ {tongue, pulse, syndrome, constitution}。"""
    if kind == "tongue":
        f = tongue_features(kwargs.pop("image"))
        r = Result.create("舌象客观化", run)
        r.add_table("features", pd.DataFrame([{"指标": k, "值": v} for k, v in f.items()]))
        r.add_metric("L", f["L_mean"])
        r.add_metric("a", f["a_mean"])
        r.add_metric("b", f["b_mean"])
        r.add_text(f"{tongue_color_class(f)}。色度值需在固定光源下标定后跨设备比较。")
        r.save()
        return r

    if kind == "pulse":
        f = pulse_features(kwargs.pop("wave"), kwargs.pop("fs", 200.0))
        r = Result.create("脉波客观化", run)
        r.add_table("features", pd.DataFrame([{"指标": k, "值": v} for k, v in f.items()]))
        r.add_metric("heart_rate", f["heart_rate"])
        r.add_metric("rise_time_ms", f["rise_time_ms"])
        r.add_text(f"{pulse_class(f)}。脉象分类需结合医生指下感觉，本结果仅作量化参考。")
        r.save()
        return r

    if kind == "syndrome":
        out = syndrome_score(kwargs.pop("df"), kwargs.pop("items"),
                             kwargs.pop("weights", None), kwargs.pop("cutoff", 60.0))
        r = Result.create("证候评分", run, n=len(out))
        r.add_table("scores", out[["证候得分", "证候判定"]].describe().round(2).reset_index())
        r.add_metric("positive_rate", round(float((out["证候判定"] == "成立").mean()), 3))
        r.add_text("证候判定阈值为经验值，需在本院数据上校准后再用于研究。")
        r.save()
        return r

    if kind == "constitution":
        out = constitution(kwargs.pop("df"), kwargs.pop("item_map"), kwargs.pop("cutoff", 60.0))
        r = Result.create("体质辨识", run, n=len(out))
        cols = [c for c in out.columns if c.endswith("_得分")]
        r.add_table("mean_scores", out[cols].mean().round(2).rename("均值").reset_index())
        if "主体质" in out:
            r.add_table("distribution", out["主体质"].value_counts().rename_axis("体质").reset_index(name="人数"))
        r.save()
        return r

    raise ValueError(f"未知中医方法 {kind}（tongue/pulse/syndrome/constitution）")
