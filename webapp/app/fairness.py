"""按独立个体比较二分类模型在各亚组的判别、决策与校准。"""

from __future__ import annotations

import numpy as np

from .uncertainty import _auc, _prediction_table

MAX_ROWS = 20000
MIN_GROUP = 50
GAP_KEYS = ("auc", "sens", "fpr", "ppv", "pos_rate", "ece", "mean_pred")


def _metrics(p: np.ndarray, y: np.ndarray, thr: float) -> dict:
    pred = p >= thr
    pos = int(y.sum())
    neg = len(y) - pos
    tp = int(y[pred].sum())
    fp = int(pred.sum()) - tp
    tn, fn = neg - fp, pos - tp
    # 每箱的预测和与观察和之差已经包含箱内样本数权重。
    bins = np.minimum((p * 8).astype(int), 7)
    ece = np.abs(np.bincount(bins, weights=p - y)).sum() / len(y)
    return {
        "n": len(y), "pos": pos, "tp": tp, "fp": fp, "tn": tn, "fn": fn,
        "prev": pos / len(y), "pos_rate": (tp + fp) / len(y),
        "auc": _auc(y, p) if pos and neg else None,
        "sens": tp / pos if pos else None,
        "spec": tn / neg if neg else None,
        "ppv": tp / (tp + fp) if tp + fp else None,
        "npv": tn / (tn + fn) if tn + fn else None,
        "fpr": fp / neg if neg else None,
        "ece": float(ece), "mean_pred": float(p.mean()),
    }


def _bootstrap(p, y, threshold, boot, rng):
    # 在各组内对个体有放回抽样，每次重抽的全部指标共享同一组行号。
    draws = np.empty((boot, len(GAP_KEYS)))
    for i in range(boot):
        idx = rng.integers(0, len(y), len(y))
        metrics = _metrics(p[idx], y[idx], threshold)
        draws[i] = [metrics[key] for key in GAP_KEYS]
    return draws


def _compare(row, ref, draws):
    name = row["name"]
    gap = {"name": name}
    for i, key in enumerate(GAP_KEYS):
        gap[key] = gap["ci_" + key] = None
        gap["valid_" + key] = 0
        if row[key] is None or ref[key] is None:
            continue
        gap[key] = round(row[key] - ref[key], 4)
        if name in draws:
            diff = draws[name][:, i] - draws[ref["name"]][:, i]
            valid = diff[np.isfinite(diff)]
            gap["valid_" + key] = len(valid)
            if len(valid) >= 2:
                gap["ci_" + key] = np.quantile(valid, [0.025, 0.975]).round(4).tolist()
    return gap


def _flags(groups, gaps):
    flags = []
    for row in groups:
        name = row["name"]
        if row["n"] < MIN_GROUP:
            flags.append({"level": "high", "group": name,
                          "msg": f"仅 {row['n']} 例，差异可能受抽样噪声影响。"})
        for count, label, metric in (
            (row["pos"], "实际阳性", "敏感度"),
            (row["n"] - row["pos"], "实际阴性", "假阳性率和特异度"),
            (row["tp"] + row["fp"], "预测阳性", "阳性预测值"),
            (row["tn"] + row["fn"], "预测阴性", "阴性预测值"),
        ):
            if count < 10:
                status = "无法估计" if count == 0 else "估计可能不稳定"
                flags.append({"level": "high", "group": name,
                              "msg": f"{label} {count} 例，{metric}{status}。"})
    for gap in gaps:
        for key, label, cutoff in (("sens", "敏感度", 0.10), ("fpr", "假阳性率", 0.10),
                                   ("ece", "校准误差 ECE", 0.05)):
            delta = gap[key]
            if delta is None or abs(delta) < cutoff:
                continue
            direction = "高" if delta > 0 else "低"
            ci = gap["ci_" + key]
            level = "high" if ci and (ci[0] > 0 or ci[1] < 0) else "mid"
            flags.append({"level": level, "group": gap["name"],
                          "msg": f"{label}比参照组{direction} {abs(delta)*100:.1f} 个百分点。"})
    return flags


def _rounded(row):
    return {key: round(value, 4) if isinstance(value, float) else value
            for key, value in row.items()}


def run(payload: dict) -> dict:
    g, p, y = _prediction_table(payload.get("table"), grouped=True, max_rows=MAX_ROWS)
    thr = float(payload.get("threshold", 0.5))
    if not 0.05 <= thr <= 0.95:
        raise ValueError("阈值应在 0.05–0.95 之间")
    boot = float(payload.get("boot", 400))
    if not boot.is_integer() or not 2 <= boot <= 10000:
        raise ValueError("Bootstrap 次数应为 2–10000 的整数")
    boot = int(boot)
    seed = int(payload.get("seed", 11))
    if seed < 0:
        raise ValueError("随机种子应为非负整数")
    names = sorted(set(g.tolist()))
    if not 2 <= len(names) <= 8:
        raise ValueError("比较需要 2–8 个分组")
    if y.min() == y.max():
        raise ValueError("整体数据需同时包含 0 和 1 两种结局")

    data = {}
    groups = []
    for name in names:
        mask = g == name
        data[name] = p[mask], y[mask]
        groups.append({"name": name, **_metrics(*data[name], thr)})
    groups.sort(key=lambda row: -row["n"])
    ref_name = str(payload.get("reference") or "").strip() or groups[0]["name"]
    ref = next((row for row in groups if row["name"] == ref_name), None)
    if ref is None:
        raise ValueError(f"参照组「{ref_name}」不在数据里")

    rng = np.random.default_rng(seed)
    draws = {}
    if ref["n"] >= 10:
        for name, (probs, labels) in data.items():
            if len(labels) >= 10:
                draws[name] = _bootstrap(probs, labels, thr, boot, rng)
    gaps = [_compare(row, ref, draws) for row in groups if row != ref]
    notes = [
        f"组内按个体有放回抽样 {boot} 次，随机种子 {seed}。取有效差值的第 2.5 和 97.5 百分位数。"
        "任一比较组少于 10 例或有效重复少于 2 次时省略区间。",
        "各区间单独计算，未做多重比较校正。区间包含 0 时，数据与零差异相容。",
    ]
    if any(gap["valid_" + k] < boot for gap in gaps for k in GAP_KEYS if gap[k] is not None):
        notes.append("部分区间缺少有效重复，见差值表中的有效次数。稀疏数据下区间可能失真。")
    return {
        "n": len(y), "n_groups": len(names), "threshold": thr, "boot": boot, "seed": seed,
        "overall": _rounded(_metrics(p, y, thr)),
        "groups": [_rounded(row) for row in groups], "reference": ref_name,
        "gaps": gaps, "flags": _flags(groups, gaps), "notes": notes,
        "caveat": "提示阈值仅供筛查。请结合亚组基线风险、误判代价和预先指定的差异界值解释结果。",
    }


def demo(seed: int = 5) -> dict:
    """三组：A 65%、B 25%、C 10%；模型对 C 组的敏感度明显偏低。"""
    rng = np.random.default_rng(seed)
    rows = ["group,prob,label"]
    specs = [("A", 520, 0.35, 1.00), ("B", 210, 0.40, 0.92), ("C", 95, 0.38, 0.72)]
    for name, n, prev, sens_factor in specs:
        y = rng.binomial(1, prev, n)
        # 阳性病例的概率按 sens_factor 抬高，阴性病例给个基础概率
        # 阳性给更高的概率、阴性给更低的概率；sens_factor 越小，两团越重叠 ——
        # 这就是「同一模型在某一组看不准」的样子，也让整体 AUC 落在 0.85 上下而不是假的 0.98。
        p = np.where(y == 1, rng.normal(0.58 * sens_factor + 0.10, 0.20, n),
                     rng.normal(0.28, 0.17, n))
        p = np.clip(p, 0.01, 0.99)
        for i in range(n):
            rows.append(f"{name},{p[i]:.3f},{y[i]}")
    return {"table": "\n".join(rows),
            "note": "三组共 825 例（A 520 / B 210 / C 95）；模型对 C 组的敏感度明显偏低，"
                    "用来演示「整体 AUC 好看、但某一组在漏诊」。"}
