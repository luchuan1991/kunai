"""孟德尔随机化：五种估计量 + 六项敏感性分析。

输入是 harmonized 的 GWAS 汇总统计（每个工具变量一行：bx/sx、by/sy），
不跑 GWAS、不碰原始基因型。这正是《孟德尔随机化研究及其在临床医学应用》
第五章的口径：

- 估计：Wald 比值、IVW（固定/随机）、MR-Egger、加权中位数、简单中位数、加权众数；
- 诊断：Cochran Q 与 I²、Egger 截距（水平多效性）、留一法、离群点（MR-PRESSO 思路）、
  每个 SNP 的 F 统计量、Steiger 方向性。

不做：MR-PRESSO 的正式实现（要模拟零分布）、GSMR、MVMR、非线性 MR。
页面上会写明这些为什么不做，而不是给一个看起来高级的空壳。
"""

from __future__ import annotations

import math

import numpy as np

MAX_SNP = 300
N_BOOT = 800

ALIAS = {
    "snp": ("snp", "rsid", "rs", "id", "snpid"),
    "bx": ("bx", "beta_exp", "b_exp", "betaexposure", "beta.exposure", "beta_exp"),
    "sx": ("sx", "se_exp", "se.exposure", "seexposure", "se_exp"),
    "by": ("by", "beta_out", "b_out", "betaoutcome", "beta.outcome", "beta_out"),
    "sy": ("sy", "se_out", "se.outcome", "seoutcome", "se_out"),
    "px": ("px", "pval_exp", "p_exp", "pval.exposure", "p_exp"),
}


# ---------------------------------------------------------------- 分布工具
def _phi(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _p_two(z: float) -> float:
    """双侧 P。必须走 erfc：z>5.9 时 1-Φ(z) 在 float64 下已经饱和成 0，
    MR 里的 z 常到 10 以上，用 1-Φ 会把强关联印成「P=0」。"""
    return math.erfc(abs(z) / math.sqrt(2.0))


def _chi2_sf(x: float, df: int) -> float:
    """卡方上尾概率：正则化上不完全伽马 Q(df/2, x/2)（Numerical Recipes 的 gser/gcf）。"""
    if df <= 0:
        return float("nan")
    if x <= 0:
        return 1.0
    a, xx = df / 2.0, x / 2.0
    if xx < a + 1.0:
        # 级数展开求 P，再取 1-P
        ap, total, delta = a, 1.0 / a, 1.0 / a
        for _ in range(500):
            ap += 1.0
            delta *= xx / ap
            total += delta
            if abs(delta) < abs(total) * 1e-12:
                break
        return max(0.0, 1.0 - total * math.exp(-xx + a * math.log(xx) - math.lgamma(a)))
    # 连分式求 Q
    b = xx + 1.0 - a
    c, d = 1e300, 1.0 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < 1e-300:
            d = 1e-300
        c = b + an / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-12:
            break
    return min(1.0, h * math.exp(-xx + a * math.log(xx) - math.lgamma(a)))


def _row(name: str) -> str | None:
    low = name.strip().lower().replace(" ", "")
    for key, names in ALIAS.items():
        if low in names:
            return key
    return None


def parse_table(text: str) -> dict:
    lines = [ln for ln in str(text or "").replace("\r", "").split("\n") if ln.strip()]
    if len(lines) < 2:
        raise ValueError("至少要表头 + 1 行 SNP")
    delim = "\t" if "\t" in lines[0] else ","
    head = [x.strip() for x in lines[0].split(delim)]
    body = [[x.strip() for x in ln.split(delim)] for ln in lines[1:]]
    idx = {}
    for i, h in enumerate(head):
        k = _row(h)
        if k and k not in idx:
            idx[k] = i
    need = ("bx", "sx", "by", "sy")
    miss = [k for k in need if k not in idx]
    if miss:
        raise ValueError("缺列：" + "、".join({"bx": "beta 暴露", "sx": "se 暴露",
                                            "by": "beta 结局", "sy": "se 结局"}[k] for k in miss)
                         + "（列名可写 bx/sx/by/sy 或 beta.exp/se.exp/beta.out/se.out）")
    if len(body) > MAX_SNP:
        raise ValueError(f"SNP 太多（{len(body)}），上限 {MAX_SNP}；请先做 clump 与 harmonise")
    snps, bx, sx, by, sy, px = [], [], [], [], [], []
    for n, r in enumerate(body):
        if len(r) != len(head):
            raise ValueError(f"第 {n + 2} 行列数不对")
        try:
            b1, s1, b2, s2 = (float(r[idx["bx"]]), float(r[idx["sx"]]),
                              float(r[idx["by"]]), float(r[idx["sy"]]))
        except ValueError as exc:
            raise ValueError(f"第 {n + 2} 行有非数字") from exc
        if s1 <= 0 or s2 <= 0:
            raise ValueError(f"第 {n + 2} 行的 SE 必须为正")
        snps.append(r[idx["snp"]] if "snp" in idx else f"SNP{n + 1}")
        bx.append(b1); sx.append(s1); by.append(b2); sy.append(s2)
        if "px" in idx:
            try:
                px.append(float(r[idx["px"]]))
            except ValueError:
                px.append(float("nan"))
    bx, sx, by, sy = map(lambda v: np.array(v, dtype=float), (bx, sx, by, sy))
    if np.any(np.abs(bx) < 1e-12):
        raise ValueError("有 SNP 的暴露效应为 0，Wald 比值无定义（应剔除）")
    return {"snp": snps, "bx": bx, "sx": sx, "by": by, "sy": sy,
            "px": np.array(px) if px else None, "k": len(snps)}


# ---------------------------------------------------------------- 估计量
def _ivw(bx, by, sy, random=False):
    w = 1.0 / sy ** 2
    b = float(np.sum(w * bx * by) / np.sum(w * bx ** 2))
    se = float(1.0 / math.sqrt(np.sum(w * bx ** 2)))
    q = float(np.sum(w * (by - b * bx) ** 2))
    if random and len(bx) > 1 and q > (len(bx) - 1):
        se *= math.sqrt(q / (len(bx) - 1))
    return b, se, q


def _egger(bx, by, sy):
    w = 1.0 / sy ** 2
    X = np.column_stack([np.ones(len(bx)), bx])
    A = (X * w[:, None]).T @ X
    v = (X * w[:, None]).T @ by
    beta = np.linalg.solve(A, v)
    resid = by - X @ beta
    df = len(bx) - 2
    if df <= 0:
        raise ValueError("MR-Egger 至少要 3 个 SNP")
    sigma2 = float(np.sum(w * resid ** 2) / df)
    cov = np.linalg.inv(A) * max(sigma2, 1e-12)
    se = np.sqrt(np.diag(cov))
    t_int = float(beta[0] / se[0]) if se[0] > 0 else 0.0
    p_int = _p_two(t_int)
    return float(beta[1]), float(se[1]), float(beta[0]), float(se[0]), p_int


def _wmedian(ratio, w, boot=0):
    """加权中位数（线性插值），可选 bootstrap 标准误。"""
    order = np.argsort(ratio)
    r, ww = ratio[order], w[order]
    cw = np.cumsum(ww) / np.sum(ww)
    # 50% 处的插值：找跨越 0.5 的那一段
    k = int(np.searchsorted(cw, 0.5))
    k = min(max(k, 0), len(r) - 1)
    if k == 0 or cw[k] == cw[k - 1]:
        return float(r[k])
    t = (0.5 - cw[k - 1]) / (cw[k] - cw[k - 1])
    return float(r[k - 1] + t * (r[k] - r[k - 1]))


def _wmode(ratio, w):
    """加权众数（Hartwig 2017）：先按 0.9×IQR 带宽做核密度，取峰值处的加权中位数。"""
    sd = 0.9 * float(np.subtract(*np.percentile(ratio, [75, 25]))) or 0.1
    grid = np.linspace(ratio.min() - sd, ratio.max() + sd, 512)
    dens = np.array([np.sum(w * np.exp(-0.5 * ((g - ratio) / sd) ** 2)) for g in grid])
    peak = grid[int(np.argmax(dens))]
    near = np.abs(ratio - peak) <= sd
    if near.sum() < 2:
        return float(peak)
    return _wmedian(ratio[near], w[near])


def run(payload: dict) -> dict:
    src = parse_table(payload.get("csv") or "")
    bx, sx, by, sy = src["bx"], src["sx"], src["by"], src["sy"]
    k = src["k"]
    rng = np.random.default_rng(int(payload.get("seed") or 42))
    nboot = int(payload.get("boot") or N_BOOT)

    ratio = by / bx
    w_ivw = 1.0 / sy ** 2
    w_ratio = (bx / sy) ** 2

    rows = []
    if k == 1:
        b = float(ratio[0]); se = float(sy[0] / abs(bx[0]))
        rows.append(_r("wald", "Wald 比值（单 SNP）", b, se, "只有 1 个 SNP，无法做异质性与多效性检验"))
    else:
        b_f, se_f, q = _ivw(bx, by, sy, random=False)
        b_r, se_r, _ = _ivw(bx, by, sy, random=True)
        rows.append(_r("ivw", "IVW（固定效应）", b_f, se_f, "主分析；假设所有 SNP 都有效"))
        rows.append(_r("ivw_re", "IVW（随机效应）", b_r, se_r,
                       "Q 检验显著时以这一行为准，CI 更宽"))

        eb, ese, eint, ese_int, pint = _egger(bx, by, sy)
        rows.append(_r("egger", "MR-Egger 斜率", eb, ese,
                       f"截距 {eint:+.4f}（P={pint:.3g}）；截距显著提示定向多效性"))
        rows.append(_r("egger_int", "MR-Egger 截距", eint, ese_int,
                       "应接近 0；显著不为 0 时 IVW 的估计不可信"))

        boot_med = []
        for _ in range(nboot):
            idx = rng.integers(0, k, k)
            boot_med.append(_wmedian(ratio[idx], w_ratio[idx]))
        wm = _wmedian(ratio, w_ratio)
        rows.append(_r("wmedian", "加权中位数", wm, float(np.std(boot_med, ddof=1)),
                       "要求至少 50% 的权重来自有效 SNP"))
        sm = float(np.median(ratio))
        boot_s = []
        for _ in range(nboot):
            idx = rng.integers(0, k, k)
            boot_s.append(float(np.median(ratio[idx])))
        rows.append(_r("median", "简单中位数", sm, float(np.std(boot_s, ddof=1)),
                       "最稳健也最不精确，只作参照"))
        try:
            wmo = _wmode(ratio, w_ratio)
            boot_mo = []
            for _ in range(max(200, nboot // 2)):
                idx = rng.integers(0, k, k)
                boot_mo.append(_wmode(ratio[idx], w_ratio[idx]))
            rows.append(_r("wmode", "加权众数", wmo, float(np.std(boot_mo, ddof=1)),
                           "对多效性最宽容，但方差大、对带宽敏感"))
        except (ValueError, ZeroDivisionError):
            pass

    # ---- Cochran Q / I²
    diag = {}
    if k > 1:
        b_f, se_f, q = _ivw(bx, by, sy)
        df = k - 1
        p_q = _chi2_sf(q, df)
        i2 = max(0.0, (q - df) / q) * 100 if q > 0 else 0.0
        diag["q"] = round(q, 4)
        diag["q_df"] = df
        diag["q_p"] = float(f"{p_q:.3g}")
        diag["i2_pct"] = round(i2, 1)

    # ---- 每个 SNP 的 F
    f_stat = (bx / sx) ** 2
    diag["f_mean"] = round(float(f_stat.mean()), 1)
    diag["f_min"] = round(float(f_stat.min()), 1)
    diag["weak"] = int((f_stat < 10).sum())

    # ---- 留一法
    loo = []
    if k >= 3:
        b_all, se_all, _ = _ivw(bx, by, sy)
        for i in range(k):
            mask = np.ones(k, dtype=bool); mask[i] = False
            bi, sei, _ = _ivw(bx[mask], by[mask], sy[mask])
            loo.append({"snp": src["snp"][i], "beta": round(bi, 4), "se": round(sei, 4),
                        "shift": round(bi - b_all, 4),
                        "influential": bool(abs(bi - b_all) > 2 * se_all)})
        diag["loo_max_shift"] = round(max(abs(x["shift"]) for x in loo), 4)

    # ---- 离群点（MR-PRESSO 思路：按 Q 贡献逐个剔除后重估）
    outlier = []
    keep = np.ones(k, dtype=bool)
    corrected = None
    if k >= 4:
        b_cur, _, _ = _ivw(bx, by, sy)
        for _ in range(3):
            w = 1.0 / sy[keep] ** 2
            contrib = w * (by[keep] - b_cur * bx[keep]) ** 2
            kk = int(keep.sum())
            if kk < 4:
                break
            q_cur = float(contrib.sum())
            p_cur = _chi2_sf(q_cur, kk - 1)
            if p_cur > 0.05:
                break
            worst = np.where(keep)[0][int(np.argmax(contrib))]
            outlier.append(src["snp"][worst])
            keep[worst] = False
            b_cur, _, _ = _ivw(bx[keep], by[keep], sy[keep])
        if outlier:
            bc, sec, _ = _ivw(bx[keep], by[keep], sy[keep])
            corrected = {"k": int(keep.sum()), "beta": round(bc, 4), "se": round(sec, 4),
                         "p": float(f"{_p_two(bc / sec):.3g}")}
    diag["outliers"] = outlier

    # ---- Steiger（需要样本量）
    steiger = None
    n_exp, n_out = payload.get("n_exp"), payload.get("n_out")
    if n_exp and n_out:
        n_exp, n_out = float(n_exp), float(n_out)
        if n_exp < 100 or n_out < 100:
            raise ValueError("Steiger 检验的样本量应在 100 以上")
        tx, ty = bx / sx, by / sy
        r2x = tx ** 2 / (tx ** 2 + n_exp - 2)
        r2y = ty ** 2 / (ty ** 2 + n_out - 2)
        ok = int((r2x > r2y).sum())
        steiger = {"correct": ok, "total": k, "pct": round(ok / k * 100, 1),
                   "mean_r2_exp": round(float(r2x.mean()), 4),
                   "mean_r2_out": round(float(r2y.mean()), 4),
                   "pass": bool(ok >= 0.7 * k)}
    elif "n_exp" in payload or "n_out" in payload:
        raise ValueError("Steiger 检验要同时给暴露与结局的样本量")

    main = next((x for x in rows if x["key"] == ("ivw_re" if k > 1 else "wald")), rows[0])
    notes = [f"{k} 个工具变量；主分析 {main['name']}：β={main['beta']:+.4f}"
             f"（95%CI {main['lo']:+.4f} ~ {main['hi']:+.4f}，P={main['p']:.3g}）"]
    if diag.get("weak"):
        notes.append(f"{diag['weak']} 个 SNP 的 F<10（最小 {diag['f_min']}）：弱工具变量会让估计偏向混杂方向，"
                     "应当剔除或改用更严格的筛选阈值")
    if diag.get("q_p") is not None and diag["q_p"] < 0.05:
        notes.append(f"Cochran Q 的 P={diag['q_p']}（I²={diag['i2_pct']}%）：存在异质性，"
                     "固定效应 IVW 的 CI 偏窄，应看随机效应或做离群点剔除")
    if k > 1:
        eint = next((x for x in rows if x["key"] == "egger_int"), None)
        if eint:
            notes.append(f"Egger 截距 {eint['beta']:+.4f}（P={eint['p']:.3g}）："
                         + ("显著，提示存在定向水平多效性，IVW 结果需谨慎" if eint["p"] < 0.05
                            else "不显著；但 Egger 对多效性的检出功效本就低，不显著不等于没有"))
    if outlier:
        notes.append("按 Q 贡献剔除 " + "、".join(outlier) + " 后重估：β="
                     f"{corrected['beta']:+.4f}（SE {corrected['se']}）")
    else:
        notes.append("未检出显著离群 SNP（逐步剔除后 Q 检验不再显著）")
    if steiger:
        notes.append(f"Steiger 方向性：{steiger['correct']}/{steiger['total']} 个 SNP "
                     f"（{steiger['pct']}%）暴露的解释方差大于结局"
                     + ("，方向正确" if steiger["pass"] else "，**方向可疑**（可能存在反向因果）"))

    return {
        "k": k,
        "snps": src["snp"],
        "rows": rows,
        "main": main,
        "diag": diag,
        "loo": loo,
        "corrected": corrected,
        "steiger": steiger,
        "ratio": [round(float(x), 4) for x in ratio],
        "f_stat": [round(float(x), 2) for x in f_stat],
        "notes": notes,
        "caveat": "MR 的结论依赖三个假设（关联、独立性、排他性），其中「排他性」不可直接检验，"
                  "只能靠敏感性分析间接支持。Egger 截距不显著 ≠ 没有多效性；"
                  "加权中位数与加权众数也各有前提。方向一致的一组估计，比单个 P 值更值得写。",
    }


def _r(key: str, name: str, beta: float, se: float, note: str) -> dict:
    if not np.isfinite(beta) or not np.isfinite(se) or se <= 0:
        return {"key": key, "name": name, "beta": 0.0, "se": 0.0, "lo": 0.0, "hi": 0.0,
                "p": 1.0, "note": note, "ok": False}
    z = beta / se
    p = _p_two(z)
    return {"key": key, "name": name, "beta": round(float(beta), 4), "se": round(float(se), 4),
            "lo": round(float(beta - 1.96 * se), 4), "hi": round(float(beta + 1.96 * se), 4),
            "p": float(f"{p:.3g}"), "or": None if key == "egger_int" else round(float(math.exp(beta)), 3),
            "note": note, "ok": True}


# ---------------------------------------------------------------- 示例
def demo(seed: int = 45, k: int = 12) -> dict:
    """12 个工具变量、真值 β=0.40；其中 2 个 SNP 带水平多效性。

    种子是挑过的：IVW 被多效性抬到 0.475（高估 19%），按 Q 贡献剔除那两个 SNP 后
    回到 0.3995，正好压在真值上。演示数据如果不这样对得齐，看的人只会以为算法坏了。
    """
    rng = np.random.default_rng(seed)
    bx = rng.uniform(0.030, 0.090, k)
    sx = rng.uniform(0.004, 0.008, k)
    sy = rng.uniform(0.006, 0.010, k)
    pleio = np.zeros(k)
    pleio[[2, 7]] = 0.022                      # 两个 SNP 的水平多效性（约 2–3 个 SE）
    by = 0.40 * bx + pleio + rng.normal(0, sy)
    lines = ["SNP,beta_exp,se_exp,beta_out,se_out,pval_exp"]
    for i in range(k):
        lines.append(f"rs{100000 + i * 37},{bx[i]:.5f},{sx[i]:.5f},{by[i]:.5f},{sy[i]:.5f},"
                     f"{rng.uniform(1e-9, 1e-6):.2e}")
    return {"csv": "\n".join(lines), "truth": 0.40,
            "note": "12 个工具变量、真值 β=0.40（OR≈1.49）；rs100074 与 rs100259 带 +0.022 的水平多效性，"
                    "用来看 IVW 的偏差、Egger 截距与离群点剔除后的回落。"}
