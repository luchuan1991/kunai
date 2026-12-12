"""模型公平性体检：亚组之间的判别、校准与决策差异。

对应《最新 AI 技术全景图谱》第 12 节「公平性 / 偏差检测」：临床 AI 的偏见审计不是
一句「我们做了亚组分析」，而是把四个口径分别算出来：

- **判别**：各组 AUC（同样的人群，模型是不是对某一组更「看得准」）；
- **均等机会 / 均等赔率**：TPR 差、FPR 差（漏诊与误诊在各组是否对等）；
- **预测一致性**：PPV 差（同样的阳性预测，落在不同组意味着什么）；
- **人口学均等**：各组阳性率差（是不是某一组被系统性地多判阳性）；
- **校准**：各组 ECE 差（概率在不同组是否同样可信）。

只做评估，不做「去偏」：重加权、阈值分组调整这些要回到建模流程里，且必须写清
干预后的代价 —— 平台上不做「一键消除偏见」这种承诺。
"""

from __future__ import annotations

import math

import numpy as np

from .uncertainty import _auc

MAX_ROWS = 20000
MIN_GROUP = 50          # 小于这个数，任何差异都可能是噪声


def _parse(text: str):
    lines = [ln for ln in str(text or "").replace("\r", "").split("\n") if ln.strip()]
    if len(lines) < 6:
        raise ValueError("至少要有表头 + 5 行数据")
    delim = "\t" if "\t" in lines[0] else ","
    head = [x.strip().lower() for x in lines[0].split(delim)]
    alias = {
        "group": ("group", "组", "分组", "亚组", "subgroup", "cohort"),
        "prob": ("prob", "p", "y_prob", "概率", "预测概率", "risk", "score"),
        "label": ("label", "y", "outcome", "结局", "标签", "真值", "truth"),
    }
    idx = {}
    for k, names in alias.items():
        for i, h in enumerate(head):
            if h in names:
                idx[k] = i
                break
    miss = [k for k in ("group", "prob", "label") if k not in idx]
    if miss:
        raise ValueError("缺列：" + "、".join({"group": "分组", "prob": "预测概率",
                                            "label": "结局"}[k] for k in miss))
    groups, probs, labels = [], [], []
    for n, ln in enumerate(lines[1:]):
        c = [x.strip() for x in ln.split(delim)]
        try:
            g = c[idx["group"]]
            p = float(c[idx["prob"]])
            y = int(float(c[idx["label"]]))
        except (ValueError, IndexError) as exc:
            raise ValueError(f"第 {n + 2} 行读不出来") from exc
        if not 0 <= p <= 1:
            raise ValueError(f"第 {n + 2} 行的概率不在 0–1 之间")
        if y not in (0, 1):
            raise ValueError(f"第 {n + 2} 行的结局不是 0/1")
        groups.append(g)
        probs.append(p)
        labels.append(y)
    if len(probs) > MAX_ROWS:
        raise ValueError(f"行数太多（{len(probs)}），上限 {MAX_ROWS}")
    return np.array(groups), np.array(probs, dtype=float), np.array(labels, dtype=int)


def _ece(p: np.ndarray, y: np.ndarray, bins: int = 8) -> float:
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    tot = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            tot += m.sum() / len(p) * abs(y[m].mean() - p[m].mean())
    return float(tot)


def _metrics(p: np.ndarray, y: np.ndarray, thr: float) -> dict:
    pred = (p >= thr).astype(int)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    sens = tp / (tp + fn) if tp + fn else float("nan")
    spec = tn / (tn + fp) if tn + fp else float("nan")
    ppv = tp / (tp + fp) if tp + fp else float("nan")
    npv = tn / (tn + fn) if tn + fn else float("nan")
    return {
        "n": int(len(y)),
        "pos": int(y.sum()),
        "prev": round(float(y.mean()), 4),
        "pos_rate": round(float(pred.mean()), 4),
        "auc": round(float(_auc(y, p)), 4),
        "sens": round(float(sens), 4),
        "spec": round(float(spec), 4),
        "ppv": round(float(ppv), 4),
        "npv": round(float(npv), 4),
        "fpr": round(float(1 - spec), 4) if not math.isnan(spec) else None,
        "ece": round(_ece(p, y), 4),
        "mean_pred": round(float(p.mean()), 4),
    }


def run(payload: dict) -> dict:
    g, p, y = _parse(payload.get("table") or "")
    thr = float(payload.get("threshold") or 0.5)
    if not 0.05 <= thr <= 0.95:
        raise ValueError("阈值应在 0.05–0.95 之间")
    boot = int(payload.get("boot") or 400)

    names = sorted(set(g.tolist()))
    if len(names) < 2:
        raise ValueError("只有一个分组，没法比较")
    if len(names) > 8:
        raise ValueError(f"分组太多（{len(names)}），最多 8 组；请先合并过小的组")
    overall = _metrics(p, y, thr)
    groups = []
    for name in names:
        m = g == name
        row = {"name": name}
        row.update(_metrics(p[m], y[m], thr))
        groups.append(row)
    groups.sort(key=lambda r: -r["n"])

    ref_name = str(payload.get("reference") or groups[0]["name"])
    ref = next((r for r in groups if r["name"] == ref_name), None)
    if ref is None:
        raise ValueError(f"参照组「{ref_name}」不在数据里")

    rng = np.random.default_rng(int(payload.get("seed") or 11))

    def boot_gap(name: str, key: str) -> list[float] | None:
        a, b = g == name, g == ref["name"]
        if a.sum() < 10 or b.sum() < 10:
            return None
        vals = []
        for _ in range(boot):
            ia = rng.integers(0, a.sum(), a.sum())
            ib = rng.integers(0, b.sum(), b.sum())
            pa, ya = p[a][ia], y[a][ia]
            pb, yb = p[b][ib], y[b][ib]
            if key == "auc":
                va = _auc(ya, pa)
                vb = _auc(yb, pb)
            else:
                va = _metrics(pa, ya, thr)[key]
                vb = _metrics(pb, yb, thr)[key]
            if not (math.isnan(va) or math.isnan(vb)):
                vals.append(va - vb)
        if not vals:
            return None
        vals.sort()
        lo = vals[int(0.025 * len(vals))]
        hi = vals[int(0.975 * len(vals)) - 1]
        return [round(float(lo), 4), round(float(hi), 4)]

    # 与参照组的差距（该组 − 参照组；负值表示这一组更差）
    gaps = []
    for row in groups:
        if row["name"] == ref["name"]:
            continue
        gap = {"name": row["name"]}
        for k in ("auc", "sens", "fpr", "ppv", "mean_pred", "ece"):
            if row.get(k) is None or ref.get(k) is None:
                gap[k] = None
            else:
                gap[k] = round(row[k] - ref[k], 4)
        gap["ci_auc"] = boot_gap(row["name"], "auc")
        gap["ci_sens"] = boot_gap(row["name"], "sens")
        gaps.append(gap)

    flags = []
    for row in groups:
        if row["n"] < MIN_GROUP:
            flags.append({"level": "high", "group": row["name"],
                          "msg": f"只有 {row['n']} 例（<{MIN_GROUP}），这一组的任何差异都可能是噪声，"
                                 "不能写进结论"})
        if row["pos"] < 10:
            flags.append({"level": "high", "group": row["name"],
                          "msg": f"只有 {row['pos']} 个阳性事件，敏感度与 PPV 极不稳定"})
    for gap in gaps:
        if gap["ci_sens"] and (gap["ci_sens"][0] > 0 or gap["ci_sens"][1] < 0) \
                and abs(gap["sens"] or 0) >= 0.1:
            flags.append({"level": "high", "group": gap["name"],
                          "msg": f"敏感度比参照组差 {abs(gap['sens']):.0%}"
                                 f"（95%CI {gap['ci_sens'][0]:+.2f}~{gap['ci_sens'][1]:+.2f}，不含 0）"})
        elif abs(gap["sens"] or 0) >= 0.15:
            flags.append({"level": "mid", "group": gap["name"],
                          "msg": f"敏感度低 {abs(gap['sens']):.0%}，但样本量不足，CI 跨 0 —— 提示存在，需扩样"})
        if abs(gap["fpr"] or 0) >= 0.1:
            flags.append({"level": "mid", "group": gap["name"],
                          "msg": f"假阳性率差 {gap['fpr']:+.1%}"})
        if abs(gap["ece"] or 0) >= 0.05:
            flags.append({"level": "mid", "group": gap["name"],
                          "msg": f"校准差 {gap['ece']:+.3f}：概率在这一组不可直接当风险用"})

    worst = min(groups, key=lambda r: (r["auc"] if not math.isnan(r["auc"]) else 9))
    notes = [f"{len(names)} 组、{overall['n']} 例；阈值 {thr}，参照组「{ref['name']}」"]
    notes.append(f"判别最弱的一组是「{worst['name']}」（AUC {worst['auc']}，"
                 f"比整体 {overall['auc']}）")
    if not flags:
        notes.append("未检出实质性差距；但「没检出」不等于「没有」—— 小样本组的把握度本来就不足")
    else:
        hi = sum(1 for f in flags if f["level"] == "high")
        notes.append(f"共 {len(flags)} 条提示，其中 {hi} 条属于「不能写进结论」的级别")
    notes.append("公平性不是统计显著性问题：即使差异不显著，只要方向上系统性偏向某一人群，"
                 "也需要在讨论里交代，并说明打算怎么处理")

    return {
        "n": overall["n"],
        "n_groups": len(names),
        "threshold": thr,
        "overall": overall,
        "groups": groups,
        "reference": ref["name"],
        "gaps": gaps,
        "flags": flags,
        "notes": notes,
        "caveat": "这里只做审计，不做去偏。重加权、分组阈值、重新采样都会改变整体性能与收益，"
                  "必须在方案里写清干预的代价，并在独立队列上复核；"
                  "另外，分组变量本身可能是代理变量（如「就诊机构」代理了经济状况），"
                  "解释时要说明这一点。",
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
