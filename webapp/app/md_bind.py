"""MM-PBSA / MM-GBSA 结合自由能：分项汇总、不确定度、收敛诊断、ΔG→Kd。

不跑 MD。轨迹与能量分解表由 Amber 的 MMPBSA.py（或 gmx_MMPBSA）产出，
这里做的是「拿到表之后怎么读」这四件事：

1. 分项贡献与占比（哪一项在推动结合）；
2. **不确定度取哪一个**：逐帧 SEM 会严重低估（帧间自相关），必须用重复模拟
   或分块平均；
3. 跑没跑够：累计均值是否走平；
4. ΔG → Kd / pKd、配体效率 LE。

出处：《计算机辅助药物设计与 Amber 分子动力学模拟》第三篇（MM/PBSA 与
能量分解、结合自由能与 Kd 的关系、热点残基）。
"""

from __future__ import annotations

import math

import numpy as np

R_KCAL = 1.98720425864083e-3          # kcal/(mol·K)
T_DEFAULT = 298.15

# 熵罚列：ΔG = ΔE_MM + ΔG_solv + 熵罚，熵罚为正表示「熵损失削弱结合」
ENTROPY_HINTS = ("tds", "tδs", "entropy", "熵", "penalty", "ts")
ID_HINTS = ("frame", "time", "step", "rep", "replica", "run", "traj", "帧", "重复")


def _is_entropy(name: str) -> bool:
    low = name.lower().replace(" ", "").replace("_", "").replace("-", "")
    return any(h.replace("_", "") in low for h in ("tds", "tδs", "entropypenalty", "entropy", "熵罚"))


def _is_id(name: str) -> bool:
    low = name.lower().strip()
    return low in ("frame", "frame#", "#", "time", "step", "rep", "replica", "run", "traj") \
        or low.startswith("frame") or low.startswith("rep")


def parse_terms(text: str) -> dict:
    """能量分解表 → 分项矩阵。列为能量项，行是帧；frame/rep 列自动识别。"""
    lines = [ln for ln in str(text or "").replace("\r", "").split("\n") if ln.strip()]
    if len(lines) < 3:
        raise ValueError("能量分解表至少要有表头 + 2 帧")
    delim = "\t" if "\t" in lines[0] else ","
    head = [x.strip() for x in lines[0].split(delim)]
    body = [[x.strip() for x in ln.split(delim)] for ln in lines[1:]]
    if len(body[0]) != len(head):
        raise ValueError(f"表头 {len(head)} 列，数据行 {len(body[0])} 列，对不齐")

    names = list(head)
    frame = None
    rep = None
    keep = []
    for i, h in enumerate(names):
        if _is_id(h):
            col = []
            ok = True
            for r in body:
                try:
                    col.append(float(r[i]))
                except ValueError:
                    ok = False
                    break
            if ok and col:
                if "rep" in h.lower() or "run" in h.lower():
                    rep = np.array(col)
                else:
                    frame = np.array(col)
                continue
        keep.append(i)
    if not keep:
        raise ValueError("没有可用的能量列（除了 frame / rep 之外至少要有一列）")

    cols, terms, ent_idx = [], [], []
    for i in keep:
        try:
            cols.append([float(r[i]) for r in body])
        except ValueError as exc:
            raise ValueError(f"列「{names[i]}」里有非数字") from exc
        terms.append(names[i])
        if _is_entropy(names[i]):
            ent_idx.append(len(terms) - 1)
    M = np.array(cols, dtype=float).T                     # 帧 × 项
    if M.shape[0] < 2:
        raise ValueError("至少要有 2 帧")
    if not np.all(np.isfinite(M)):
        raise ValueError("能量表里有缺失或非有限值")
    if not ent_idx and not any(abs(M[:, j]).max() > 0 for j in range(M.shape[1])):
        raise ValueError("能量列全为 0，请确认导出的是结合自由能分解表")
    return {"terms": terms, "M": M, "frame": frame, "rep": rep,
            "entropy_cols": ent_idx, "n": int(M.shape[0])}


def _block_sem(v: np.ndarray, k: int = 5) -> float:
    """分块平均的标准误：把序列等分成 k 段，段均值的标准差/√k。

    这是对付「帧间自相关」的标准做法：直接对帧求 SEM 会随帧数无限变小，
    而分块 SEM 在相关长度之外就稳定了。
    """
    k = max(2, min(k, len(v) // 2 or 2))
    blocks = np.array_split(v, k)
    means = np.array([b.mean() for b in blocks if len(b)])
    if len(means) < 2:
        return float("nan")
    return float(means.std(ddof=1) / math.sqrt(len(means)))


def _kd(dg: float, T: float) -> dict:
    """ΔG = RT·ln(Kd) → Kd（M）。"""
    try:
        kd = math.exp(dg / (R_KCAL * T))
    except OverflowError:
        kd = float("inf")
    pkd = -dg / (2.302585093 * R_KCAL * T)
    if kd == float("inf"):
        label = ">1 M（基本不结合）"
    elif kd < 1e-9:
        label = f"{kd / 1e-12:.2f} pM"
    elif kd < 1e-6:
        label = f"{kd * 1e9:.2f} nM"
    elif kd < 1e-3:
        label = f"{kd * 1e6:.2f} µM"
    else:
        label = f"{kd * 1e3:.2f} mM"
    return {"kd_m": None if kd == float("inf") else kd, "kd_label": label,
            "pKd": round(pkd, 3)}


def summarize(src: dict, dg_only: bool = False) -> dict:
    terms, M, ent = src["terms"], src["M"], src["entropy_cols"]
    n = src["n"]
    # 总自由能：能量项求和 + 熵罚（熵罚列在表里就单独拿出来，避免被当普通能量项加两次）
    plain = [j for j in range(M.shape[1]) if j not in ent]
    total = M[:, plain].sum(axis=1) + (M[:, ent].sum(axis=1) if ent else 0.0)
    rows = []
    denom = abs(float(total.mean())) or 1.0
    for j, name in enumerate(terms):
        col = M[:, j]
        rows.append({
            "name": name,
            "kind": "熵罚" if j in ent else "能量项",
            "mean": round(float(col.mean()), 3),
            "sd": round(float(col.std(ddof=1)), 3) if n > 1 else 0.0,
            "sem": round(float(col.std(ddof=1) / math.sqrt(n)), 3) if n > 1 else 0.0,
            # 不给「占比」：ΔE 与 ΔG_solv 互相抵消，拿各自的均值除以净值会得到
            # −313%、+548% 这种数字，读者只会更糊涂。分项的绝对值本身已经说明问题。

        })
    return {"rows": rows, "total": total,
            "mean": float(total.mean()),
            "sd": float(total.std(ddof=1)) if n > 1 else 0.0,
            "sem_frame": float(total.std(ddof=1) / math.sqrt(n)) if n > 1 else 0.0}


def run(payload: dict) -> dict:
    src = parse_terms(payload.get("csv") or "")
    if "terms" not in src:
        raise ValueError("解析失败")
    T = float(payload.get("temp") or T_DEFAULT)
    if not 250 <= T <= 350:
        raise ValueError("温度应在 250–350 K 之间（别把摄氏当开尔文）")
    blocks = int(payload.get("blocks") or 5)
    hac = payload.get("heavy_atoms")

    s = summarize(src)
    total, mean, sd = s["total"], s["mean"], s["sd"]
    sem_frame = s["sem_frame"]
    sem_block = _block_sem(total, blocks)

    # 不确定度的取舍：重复模拟 > 分块平均 > 逐帧（最不可信）
    rep = src["rep"]
    un = {"kind": "frame", "sem": sem_frame, "label": "逐帧 SEM（会低估）"}
    sem_rep = None
    if rep is not None and len(set(rep.tolist())) >= 2:
        groups = [total[rep == r] for r in sorted(set(rep.tolist()))]
        means = np.array([g.mean() for g in groups])
        sem_rep = float(means.std(ddof=1) / math.sqrt(len(means)))
        un = {"kind": "replica", "sem": sem_rep, "label": f"{len(means)} 次重复模拟之间的 SEM",
              "replica_means": [round(float(x), 3) for x in means]}
    elif np.isfinite(sem_block):
        un = {"kind": "block", "sem": sem_block, "label": f"分块平均 SEM（{blocks} 块）"}

    kd = _kd(mean, T)
    le = None
    if hac not in (None, ""):
        hac = int(hac)
        if hac <= 0:
            raise ValueError("重原子数必须为正")
        # 惯例报正值：LE = −ΔG / 重原子数
        le = round(-mean / hac, 3)

    # 收敛：累计均值走平没有
    cum = np.cumsum(total) / np.arange(1, len(total) + 1)
    half = len(total) // 2
    drift = float(total[half:].mean() - total[:half].mean())
    # 判据要和「漂移自身的不确定度」比：两段均值之差的标准误是两边分块 SEM 的合成。
    # 早先写的是「漂移 < 10%·|ΔG|」，遇到 -74 这种大数就永远算「走平」，
    # 而 4 kcal/mol 的系统漂移在 -74 上只占 5%，却足以推翻结论。
    se_half = math.sqrt(sum(v ** 2 for v in
                            (_block_sem(total[:half], 3), _block_sem(total[half:], 3))
                            if v is not None and np.isfinite(v)))
    plateau = abs(drift) < max(0.3, 2.0 * se_half)

    notes = [
        f"{src['n']} 帧、{len(s['rows'])} 个能量项；ΔG = {mean:.2f} ± {un['sem']:.2f} kcal/mol"
        f"（{un['label']}）",
        f"逐帧标准差 {sd:.2f} kcal/mol，逐帧 SEM 只有 {sem_frame:.3f} —— "
        f"这两个数都不是「结论的不确定度」，因为相邻帧高度相关，等效独立样本远少于帧数",
        f"累计均值的前后半差 {drift:+.2f} kcal/mol（判据：|漂移| < max(0.3, 2×分块 SEM)）；"
        + ("已走平，采样足够" if plateau else "仍在漂移，说明这段轨迹还没平衡或采样不足，"
           "此时 ΔG 的绝对值不要写进结论"),
    ]
    if rep is not None and len(set(rep.tolist())) >= 2 and un["kind"] == "replica":
        spread = max(un["replica_means"]) - min(un["replica_means"])
        notes.append(f"各次重复的 ΔG 极差 {spread:.2f} kcal/mol："
                     "这个量级才是「换一个随机种子结论会不会变」的答案")
    if le is not None:
        notes.append(f"配体效率 LE = −ΔG/重原子数 = {le:.3f} kcal·mol⁻¹·atom⁻¹"
                     "（片段 0.3 以上、类药分子 0.25 以上算不错）")
    notes.append("不带熵校正的 MM/PBSA 常系统性偏负 5–15 kcal/mol，所以它只适合"
                 "同一靶点、同一套参数下的相对排序；跨靶点比绝对值没有意义")

    compare = None
    csv_b = (payload.get("csv_b") or "").strip()
    if csv_b:
        sb = summarize(parse_terms(csv_b), dg_only=True)
        d2 = sb["mean"]
        dd = d2 - mean                       # B − A，负值 = B 结合更强
        fold = math.exp(-dd / (R_KCAL * T))
        compare = {
            "a": round(mean, 3), "b": round(d2, 3), "ddg": round(dd, 3),
            "fold": round(fold, 2) if fold < 1e6 else None,
            "better": "B" if dd < 0 else ("A" if dd > 0 else "相同"),
            "kd_b": _kd(d2, T)["kd_label"],
        }
        notes.append(f"ΔΔG = {dd:+.2f} kcal/mol → B 的结合亲和力是 A 的 {fold:.2f} 倍"
                     if dd < 0 else
                     f"ΔΔG = {dd:+.2f} kcal/mol → A 的结合亲和力是 B 的 {1 / fold:.2f} 倍")

    return {
        "n_frames": src["n"],
        "n_reps": 0 if rep is None else int(len(set(rep.tolist()))),
        "temp": T,
        "rows": s["rows"],
        "dg": round(mean, 3),
        "sd": round(sd, 3),
        "sem_frame": round(sem_frame, 3),
        "uncertainty": {"kind": un["kind"], "sem": round(un["sem"], 3), "label": un["label"],
                        "replica_means": un.get("replica_means")},
        "ci": [round(mean - 1.96 * un["sem"], 3), round(mean + 1.96 * un["sem"], 3)],
        "kd": kd,
        "le": le,
        "heavy_atoms": None if hac in (None, "", 0) else int(hac),
        "convergence": {"cum": [round(float(x), 3) for x in cum[:: max(1, len(cum) // 60)]],
                        "drift": round(drift, 3), "plateau": bool(plateau)},
        "compare": compare,
        "notes": notes,
        "caveat": "MM/PBSA 的绝对值不可信是共识：介电常数、熵、显式水都被简化。"
                  "它擅长的是「同一体系内比较」（改一个基团、两个类似物），"
                  "以及用分解项找热点残基；拿它预测绝对 Kd 会被审稿人直接质疑。",
    }


def demo(seed: int = 11, reps: int = 3, frames: int = 400) -> dict:
    """示例：三个重复、每个 400 帧，AR(1) 相关噪声，真值 ΔG=-11.0。

    刻意造成「逐帧 SEM 极小、重复间差异 0.5 左右」，让不确定度的取舍有东西可讲。
    """
    rng = np.random.default_rng(seed)
    base = {"VDWAALS": -34.2, "EEL": -41.5, "EGB": 59.8, "ESURF": -4.1}
    penalty = 9.0                      # 熵罚（-TΔS > 0，削弱结合）
    offsets = [0.7, -0.5, -0.2][:reps]
    lines = ["frame,rep,VDWAALS,EEL,EGB,ESURF,TdS"]
    frame = 0
    for k in range(reps):
        e = rng.normal(0, 1.2)
        for _ in range(frames):
            e = 0.88 * e + rng.normal(0, 1.2 * math.sqrt(1 - 0.88 ** 2))
            vals = [base[n] + 0.35 * e + offsets[k] / 4 for n in base]
            lines.append(f"{frame},{k + 1}," + ",".join(f"{v:.2f}" for v in vals)
                         + f",{penalty:.2f}")
            frame += 1
    return {"csv": "\n".join(lines),
            "note": f"{reps} 次重复 × {frames} 帧；真值 ΔG≈-11.0 kcal/mol（≈8.7 nM）。"
                    "逐帧 SEM 会小到 0.06，但重复之间差 0.5 —— 这就是为什么不能只报逐帧 SEM。"}


MODES = {"mmgbsa": "MM-PBSA / MM-GBSA 分项与收敛"}
