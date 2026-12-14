"""LLM 输出的可靠性：证据融合、自一致性/语义熵、校准与共形预测。

对应《基于证据理论的大模型不确定性估计》的四块可算内容：

1. **Dempster-Shafer 融合**（第 4 章）：多来源给出 mass，合成后看 Bel/Pl 与冲突 K；
2. **主观逻辑 / EDL 口径**：mass 落在「单元素 + 全集」上，就是证据深度学习那一套；
3. **自一致性与语义熵**（第 5 章）：同一问题采样 N 次，看答案聚成几簇、熵有多大；
4. **校准与共形预测**（第 2.5 / 5.2 节）：ECE、Brier、可靠性曲线，以及有覆盖率保证的预测集。

不做：贝叶斯神经网络、MC Dropout、Deep Ensembles（要模型权重）；
真正的语义熵需要嵌入模型或 LM 判等价，这里用字符相似度做近似，页面上会写明。
"""

from __future__ import annotations

import csv
import io
import math
from decimal import Decimal

import numpy as np

MAX_CLASS = 8          # 2^8 = 256 个焦元，够用且不会爆
MAX_ROWS = 2000
MAX_ANSWERS = 400
MAX_BOOT = 1000


# ---------------------------------------------------------------- 通用
def _universe_label(s: str) -> bool:
    t = str(s).strip().upper()
    return t in ("Θ", "Ω", "U", "ALL", "全集", "全部", "THETA", "OMEGA")


def _frame(text) -> list[str]:
    if isinstance(text, str):
        items = [x.strip() for x in text.replace("，", ",").replace("、", ",").split(",")]
    else:
        items = [str(x).strip() for x in (text or [])]
    cls = [x for x in items if x]
    if len(cls) < 2:
        raise ValueError("至少要有两个类别（辨识框架的大小 ≥ 2）")
    if len(cls) > MAX_CLASS:
        raise ValueError(f"类别太多（{len(cls)}），上限 {MAX_CLASS}：焦元数会指数增长")
    if len(set(cls)) != len(cls):
        raise ValueError("类别名不能重复")
    if any(_universe_label(name) or any(ch in name for ch in "|+＋∪") for name in cls):
        raise ValueError("类别名请避开全集标记和并集运算符")
    return cls


# ---------------------------------------------------------------- ① 证据融合
def _mask_of(label: str, cls: list[str]) -> int:
    """把 'A' / 'A|B' / 'Θ' 解析成位掩码。"""
    t = str(label).strip()
    if _universe_label(t):
        return (1 << len(cls)) - 1
    parts = [p.strip() for p in t.replace("＋", "|").replace("+", "|").replace("∪", "|").split("|")]
    mask = 0
    for p in parts:
        if p in cls:
            mask |= 1 << cls.index(p)
        else:
            raise ValueError(f"焦元「{t}」里有类别「{p}」不在辨识框架里（可选：{'、'.join(cls)}）")
    return mask


def _label_of(mask: int, cls: list[str]) -> str:
    if mask == (1 << len(cls)) - 1:
        return "Θ"
    return "|".join(cls[i] for i in range(len(cls)) if mask >> i & 1) or "∅"


def parse_mass(text: str, cls: list[str]) -> dict:
    """证据表：首列来源名，其余列是焦元；每行 mass 之和应接近 1。"""
    lines = [ln for ln in str(text or "").replace("\r", "").split("\n") if ln.strip()]
    if len(lines) < 2:
        raise ValueError("至少要表头 + 一行证据")
    delim = "\t" if "\t" in lines[0] else ","
    head = [x.strip() for x in lines[0].split(delim)]
    if len(head) < 2:
        raise ValueError("表头至少要有「来源」列 + 一个焦元列")
    masks = []
    for h in head[1:]:
        m = _mask_of(h, cls)
        if m == 0:
            raise ValueError(f"焦元「{h}」是空集，mass 不能赋给空集")
        masks.append(m)
    if len(set(masks)) != len(masks):
        raise ValueError("有重复的焦元列")

    sources, rows = [], []
    for i, ln in enumerate(lines[1:]):
        cells = [c.strip() for c in ln.split(delim)]
        if len(cells) != len(head):
            raise ValueError(f"第 {i + 2} 行列数不对（{len(cells)} vs {len(head)}）")
        try:
            vals = [float(c) for c in cells[1:]]
        except ValueError as exc:
            raise ValueError(f"第 {i + 2} 行有非数字") from exc
        if not all(math.isfinite(v) for v in vals) or not math.isfinite(sum(vals)):
            raise ValueError(f"第 {i + 2} 行 mass 应为有限数值")
        if any(v < 0 for v in vals):
            raise ValueError(f"第 {i + 2} 行有负数 mass")
        s = sum(vals)
        if s <= 0:
            raise ValueError(f"第 {i + 2} 行 mass 全为 0")
        sources.append(cells[0] or f"来源{i + 1}")
        rows.append([v / s for v in vals])        # 归一，并在 notes 里说明是否被改过
    raw_sums = [round(sum(float(c) for c in ln.split(delim)[1:]), 4) for ln in lines[1:]]
    return {"sources": sources, "masks": masks, "rows": rows, "sums": raw_sums}


def _combine_two(m1: dict, m2: dict, n_cls: int):
    """Dempster 规则：m(A∩B) 累加，冲突归一到 1-K。"""
    out: dict[int, float] = {}
    conflict = 0.0
    for a, va in m1.items():
        for b, vb in m2.items():
            inter = a & b
            if inter == 0:
                conflict += va * vb
            else:
                out[inter] = out.get(inter, 0.0) + va * vb
    if conflict >= 1 - 1e-12:
        return None, 1.0
    return {k: v / (1.0 - conflict) for k, v in out.items()}, conflict


def fuse(payload: dict) -> dict:
    cls = _frame(payload.get("classes"))
    src = parse_mass(payload.get("table") or "", cls)
    n = len(cls)

    sources = []
    for name, row, s in zip(src["sources"], src["rows"], src["sums"]):
        sources.append({"name": name,
                        "mass": [{"set": _label_of(m, cls), "m": round(v, 4)}
                                 for m, v in zip(src["masks"], row) if v > 0],
                        "sum_raw": s})
    # 逐条累积融合，顺便记录每一步的冲突，能看出「是哪两条打架」
    cum = {src["masks"][j]: src["rows"][0][j] for j in range(len(src["masks"]))}
    steps = []
    total_k = 0.0
    for i in range(1, len(src["rows"])):
        single = {src["masks"][j]: src["rows"][i][j] for j in range(len(src["masks"]))}
        comb, k = _combine_two(cum, single, n)
        steps.append({"after": src["sources"][i], "conflict": round(k, 4)})
        if comb is None:
            raise ValueError(f"「{src['sources'][i]}」与其他证据完全冲突（K=1），无法融合；"
                             "请检查是否有证据把 mass 赋给了互斥的判断")
        cum = comb
        total_k = 1 - (1 - total_k) * (1 - k)

    bel, pl = [], []
    for i in range(n):
        mask = 1 << i
        b = sum(v for s, v in cum.items() if s & mask == s)
        p = sum(v for s, v in cum.items() if s & mask)
        bel.append(round(b, 4))
        pl.append(round(p, 4))
        # 单元素 mass 就是 belief（因为 {i} 的子集只有它自己）
    betp = []
    for i in range(n):
        mask = 1 << i
        v = 0.0
        for s, mv in cum.items():
            inter = bin(s & mask).count("1")
            if inter:
                v += mv * inter / bin(s).count("1")
        betp.append(v)
    best = max(betp)
    leaders = [c for c, p in zip(cls, betp) if math.isclose(p, best, rel_tol=1e-12)]
    decision = leaders[0] if len(leaders) == 1 else None
    margin = best - sorted(betp, reverse=True)[1]

    notes = []
    edited = [f"{s}（{x:g}）" for s, x in zip(src["sources"], src["sums"]) if abs(x - 1) > 1e-6]
    if edited:
        notes.append("这些来源的 mass 之和不是 1，已按比例归一：" + "、".join(edited))
    if total_k >= 0.8:
        notes.append(f"整体冲突 K={total_k:.3f} 很高：证据彼此矛盾，Dempster 规则在这种情况下会给出"
                     "反直觉的结果（Zadeh 悖论），应当拒绝自动决策、转人工或改用 Yager 规则")
    elif total_k >= 0.3:
        notes.append(f"冲突 K={total_k:.3f}：存在实质性分歧，决策前应复核最不一致的那条证据")
    else:
        notes.append(f"冲突 K={total_k:.3f}：证据基本一致")
    if decision is None:
        notes.append("最高 BetP 并列，涉及" + "、".join(leaders) + "，无法确定唯一首选。")
    else:
        notes.append(f"{decision} 的 BetP 最高（{best:.6g}），与次高值相差 {margin:.4g}。")

    return {
        "classes": cls,
        "sources": sources,
        "steps": steps,
        "combined": [{"set": _label_of(s, cls), "m": round(v, 4)}
                     for s, v in sorted(cum.items(), key=lambda kv: -kv[1])],
        "bel": dict(zip(cls, bel)),
        "pl": dict(zip(cls, pl)),
        "betp": {c: round(v, 8) for c, v in zip(cls, betp)},
        "conflict": round(float(total_k), 4),
        "decision": decision, "leaders": leaders,
        "margin": round(margin, 8),
        "notes": notes,
        "caveat": "Dempster 规则要求证据**独立**。同一个模型采样多次、或同一个专家换个说法，"
                  "都不是独立证据 —— 把它们当独立证据融合，会把「重复」当成「互相印证」，"
                  "置信度虚高。",
    }


# ---------------------------------------------------------------- ② 自一致性 / 语义熵
def _canon(s: str) -> str:
    keep = [c for c in str(s) if c.isalnum()]
    return "".join(keep).lower()


def _jaccard(a: str, b: str) -> float:
    A, B = set(a), set(b)
    if not A or not B:
        return 1.0 if a == b else 0.0
    return len(A & B) / len(A | B)


def consistency(payload: dict) -> dict:
    raw = payload.get("answers")
    if isinstance(raw, str):
        answers = [x.strip() for x in raw.replace("\r", "").split("\n") if x.strip()]
    else:
        answers = [str(x).strip() for x in (raw or []) if str(x).strip()]
    if len(answers) < 3:
        raise ValueError("至少要有 3 个采样答案")
    if len(answers) > MAX_ANSWERS:
        raise ValueError(f"答案太多（{len(answers)}），上限 {MAX_ANSWERS}")
    thr = float(payload.get("threshold", 0.6))
    if not 0.2 <= thr <= 1.0:
        raise ValueError("聚类阈值应在 0.2–1.0 之间")

    canon = [_canon(a) for a in answers]
    clusters: list[list[int]] = []
    reps: list[str] = []
    for i, c in enumerate(canon):
        placed = False
        for k, rep in enumerate(reps):
            if _jaccard(c, rep) >= thr:
                clusters[k].append(i)
                placed = True
                break
        if not placed:
            clusters.append([i])
            reps.append(c)
    n = len(answers)
    counts = [len(c) for c in clusters]
    order = np.argsort(-np.array(counts))
    clusters = [clusters[i] for i in order]
    counts = [counts[i] for i in order]

    def entropy(cs):
        tot = sum(cs)
        return float(-sum((c / tot) * math.log(c / tot) for c in cs if c > 0))

    # 精确匹配（self-consistency 的原始口径）
    exact: dict[str, int] = {}
    for c in canon:
        exact[c] = exact.get(c, 0) + 1
    ex_counts = sorted(exact.values(), reverse=True)

    h_sem = entropy(counts)
    h_exact = entropy(ex_counts)
    # 归一化熵：除以 log(簇数上界)，让不同 N 之间可比
    h_norm = round(h_sem / math.log(n), 4) if n > 1 else 0.0
    top_share = counts[0] / n
    agree = float(payload.get("agree_threshold", 0.8))
    if not 0 < agree <= 1:
        raise ValueError("自一致性门槛应大于 0 且不超过 1")
    tied = counts.count(counts[0]) > 1

    notes = [f"{n} 个采样聚成 {len(clusters)} 个语义簇（字符级近似，阈值 {thr}）"]
    notes.append(f"语义熵 {h_sem:.3f} nat，精确匹配熵 {h_exact:.3f} nat；"
                 f"归一化熵 {h_norm:.3f}（0 = 完全一致，1 = 全不同）")
    if tied:
        notes.append("多个簇的频数并列最高，无法确定唯一的代表答案。")
    elif top_share >= agree:
        notes.append(f"最大簇占比 {top_share:.1%}，达到预设门槛 {agree:.1%}。")
    else:
        notes.append(f"最大簇占比 {top_share:.1%}，低于预设门槛 {agree:.1%}。")
    if len(clusters) > 1:
        small = [i for i, c in enumerate(counts) if c / n < 0.15]
        if small:
            notes.append(f"有 {len(small)} 个少数簇（<15%）：这些是「换一种说法」还是「真的答错」，"
                         "需要看具体内容判断，别只按比例丢掉")

    return {
        "n": n,
        "clusters": [{"share": round(c / n, 4), "count": c,
                      "members": [answers[i] for i in cl][:6]} for cl, c in zip(clusters, counts)],
        "n_clusters": len(clusters),
        "entropy_sem": round(h_sem, 4),
        "entropy_exact": round(h_exact, 4),
        "entropy_norm": h_norm,
        "top_share": round(top_share, 4),
        "answer": None if tied else answers[clusters[0][0]],
        "consistent": bool(not tied and top_share >= agree),
        "notes": notes,
        "caveat": "这里的「语义」是用字符集合的 Jaccard 近似：同义改写（「心梗」vs「心肌梗死」）"
                  "会被算成不同簇。真正的语义熵要用句子嵌入或让 LM 判等价；"
                  "本页指标适合当「答案稳定性」的快速读数，不适合当论文里的语义熵数值。",
    }


# ---------------------------------------------------------------- ③ 校准 + 共形
def _auc(y: np.ndarray, s: np.ndarray) -> float:
    pos, neg = s[y == 1], np.sort(s[y == 0])
    if not len(pos) or not len(neg):
        return float("nan")
    # 每个阳性样本按负例中严格较低的个数计分，同分计一半。
    left = np.searchsorted(neg, pos, side="left")
    right = np.searchsorted(neg, pos, side="right")
    return float((left + right).mean() / (2 * len(neg)))


def _prediction_table(text: str, *, grouped: bool, max_rows: int):
    text = str(text or "").lstrip("\ufeff").strip()
    delimiter = "\t" if "\t" in text.partition("\n")[0] else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter, strict=True)
    aliases = {
        "预测概率": ("prob", "p", "y_prob", "概率", "预测概率", "risk", "score"),
        "结局": ("label", "y", "outcome", "结局", "标签", "真值", "truth"),
    }
    if grouped:
        aliases["分组"] = ("group", "组", "分组", "亚组", "subgroup", "cohort")
    groups, probs, labels = [], [], []
    try:
        header = [cell.strip().lower() for cell in next(reader, [])]
        columns = {}
        for name, options in aliases.items():
            matches = [i for i, col in enumerate(header) if col in options]
            if len(matches) != 1:
                raise ValueError(f"表头应有且仅有一列{name}")
            columns[name] = matches[0]
        for row in reader:
            if not row or (len(row) == 1 and not row[0].strip()):
                continue
            line = reader.line_num
            if len(row) != len(header):
                raise ValueError(f"第 {line} 行列数与表头不符")
            try:
                prob = float(row[columns["预测概率"]])
                label = float(row[columns["结局"]])
            except ValueError as exc:
                raise ValueError(f"第 {line} 行的概率和结局应为数值") from exc
            if not 0 <= prob <= 1:
                raise ValueError(f"第 {line} 行的概率应在 0–1 之间")
            if label not in (0, 1):
                raise ValueError(f"第 {line} 行的结局只能是 0/1")
            if grouped:
                group = row[columns["分组"]].strip()
                if not group:
                    raise ValueError(f"第 {line} 行缺少分组")
                groups.append(group)
            probs.append(prob)
            labels.append(int(label))
            if len(labels) > max_rows:
                raise ValueError(f"数据行数上限为 {max_rows}")
    except csv.Error as exc:
        raise ValueError(f"第 {reader.line_num} 行 CSV 格式错误") from exc
    minimum = 5 if grouped else 10
    if len(labels) < minimum:
        raise ValueError(f"至少需要 {minimum} 行数据和一行表头")
    return np.asarray(groups), np.asarray(probs), np.asarray(labels)


def calibrate(payload: dict) -> dict:
    _, p, y = _prediction_table(payload.get("table"), grouped=False, max_rows=MAX_ROWS)
    if len(np.unique(y)) < 2:
        raise ValueError("结局全是一个值，无法计算校准")

    bins = float(payload.get("bins", 10))
    if not bins.is_integer() or not 3 <= bins <= 20:
        raise ValueError("分箱数应为 3–20 的整数")
    bins = int(bins)
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    curve, ece, mce = [], 0.0, 0.0
    for b in range(bins):
        m = idx == b
        if not m.any():
            continue
        conf, acc, cnt = float(p[m].mean()), float(y[m].mean()), int(m.sum())
        gap = abs(acc - conf)
        ece += cnt / len(p) * gap
        mce = max(mce, gap)
        curve.append({"bin": f"{edges[b]:.3g}–{edges[b + 1]:.3g}", "n": cnt,
                      "conf": round(conf, 3), "acc": round(acc, 3), "gap": round(gap, 3)})
    brier = float(np.mean((p - y) ** 2))

    # 分割共形，按预设种子打乱并保留独立测试集。
    alpha = float(payload.get("alpha", 0.1))
    if not 0.01 <= alpha <= 0.3:
        raise ValueError("α 应在 0.01–0.3 之间")
    seed = int(payload.get("seed", 7))
    order = np.random.default_rng(seed).permutation(len(p))
    cut = len(p) * 7 // 10
    ci, ti = order[:cut], order[cut:]
    scores = np.where(y == 1, 1 - p, p)
    rank = math.ceil((cut + 1) * (1 - Decimal(str(alpha))))
    # 超出校准样本数时，二分类分数上界 1 纳入全部类别。
    q = float(np.partition(scores[ci], rank - 1)[rank - 1]) if rank <= cut else 1.0
    sizes = (p[ti] <= q).astype(int) + (1 - p[ti] <= q).astype(int)
    coverage = float(np.mean(scores[ti] <= q))
    conformal = {
        "alpha": alpha, "target": 1 - alpha,
        "q": q, "rank": rank, "seed": seed, "n_cal": len(ci), "n_test": len(ti),
        "coverage": round(coverage, 4), "avg_size": round(float(np.mean(sizes)), 3),
        "single_pct": round(100.0 * sum(1 for s in sizes if s == 1) / len(sizes), 1),
    }

    notes = [
        f"{len(p)} 例，阳性 {int(y.sum())}，全样本 AUC={_auc(y, p):.3f}。",
        f"全样本按 {bins} 个等宽区间评估校准，ECE={ece:.3f}，MCE={mce:.3f}，Brier={brier:.3f}。",
        f"随机种子 {seed}，测试集覆盖率 {coverage:.1%}，目标 {1-alpha:.1%}。"
        "边际覆盖依赖校准样本和未来样本可交换，个体及亚组的覆盖率可能不同。",
    ]
    if rank > cut:
        notes.append("校准样本量不足以支持该覆盖目标，预测集纳入两个类别。")

    return {
        "n": len(p),
        "pos": int(y.sum()),
        "auc": round(_auc(y, p), 4),
        "ece": round(ece, 4),
        "mce": round(mce, 4),
        "brier": round(brier, 4),
        "curve": curve,
        "conformal": conformal,
        "notes": notes,
        "caveat": "校准依赖人群：换一个中心、换一个患病率，ECE 就会变。要让概率可迁移，"
                  "需要在目标人群上重新校准（Platt / isotonic），并把这一步写进方法。",
    }


MODES = {"fuse": "证据融合（Dempster-Shafer）",
         "consistency": "自一致性与语义熵",
         "calibrate": "校准与共形预测"}


def run(payload: dict) -> dict:
    mode = str(payload.get("mode") or "fuse")
    fn = {"fuse": fuse, "consistency": consistency, "calibrate": calibrate}.get(mode)
    if fn is None:
        raise ValueError(f"未知模式：{mode}")
    out = fn(payload)
    out["mode"] = mode
    return out


# ---------------------------------------------------------------- 示例
def demo(mode: str) -> dict:
    if mode == "fuse":
        cls = "细菌性肺炎,病毒性肺炎,非感染性"
        table = ("来源,细菌性肺炎,病毒性肺炎,非感染性,细菌性肺炎|病毒性肺炎,Θ\n"
                 "模型A(症状+化验),0.55,0.15,0.10,0.10,0.10\n"
                 "模型B(胸片),0.35,0.20,0.15,0.20,0.10\n"
                 "模型C(病原学快检),0.30,0.45,0.05,0.10,0.10")
        return {"mode": "fuse", "classes": cls, "table": table,
                "note": "三个来源（症状+化验 / 胸片 / 快检）各自给 mass；"
                        "A 与 C 在「细菌 vs 病毒」上分歧明显，看冲突 K 与融合后的 BetP。"}
    if mode == "consistency":
        answers = (["病毒性肺炎"] * 7 + ["病毒性肺炎可能性大"] * 2
                   + ["细菌性肺炎"] * 2 + ["需要结合病原学检查"] * 1)
        return {"mode": "consistency", "answers": "\n".join(answers), "threshold": 0.6,
                "note": "12 次采样：7 次直接答对，2 次同义改写，2 次答成细菌性，1 次拒答。"}
    if mode == "calibrate":
        rng = np.random.default_rng(3)
        n = 300
        y = rng.binomial(1, 0.35, n)
        # 造一个「过度自信」的模型：真值 0.35 先验，概率被推向两端
        p = np.clip(0.35 + 0.35 * (y - 0.35) + rng.normal(0, 0.14, n), 0.01, 0.99)
        p = np.clip(p ** 0.75, 0.01, 0.99)
        lines = ["prob,label"] + [f"{p[i]:.3f},{y[i]}" for i in range(n)]
        return {"mode": "calibrate", "table": "\n".join(lines), "alpha": 0.1, "bins": 10,
                "note": "300 例、患病率 35%，模型明显过度自信（概率被推向两端）——"
                        "ECE 会很大，共形预测集也会偏大。"}
    raise ValueError(f"未知模式：{mode}")
