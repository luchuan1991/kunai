"""分析已完成方向协调、独立筛选的汇总统计。共定位使用同一区域的完整重叠位点。"""
import numpy as np
import pandas as pd
from scipy.special import logsumexp, softmax
from scipy.stats import chi2, norm

from kunai_std.causal.mr import ivw, mr_egger


def weighted_fit(x, y, sy, names):
    design = x / sy[:, None]
    if len(y) <= len(names) or np.linalg.matrix_rank(design) < len(names):
        raise ValueError("有效工具变量太少或效应矩阵共线")
    beta = np.linalg.lstsq(design, y/sy, rcond=None)[0]
    q = np.sum(((y - x @ beta) / sy)**2)
    df = len(y) - len(names)
    se = np.sqrt(np.diag(np.linalg.inv(design.T @ design)) * max(1, q/df))
    return pd.DataFrame(dict(term=names, beta=beta, se=se, p=2*norm.sf(abs(beta/se)),
                             Q=q, df=df, Q_p=chi2.sf(q, df)))


def multivariable(key, df, ax):
    names = ["bx"] + [c for c in df if c.startswith("bx") and c[2:].isdigit()]
    if len(names) < 2:
        raise ValueError("至少提供 bx、bx2 两列暴露效应")
    x = df[names].to_numpy(float)
    y = df.by.to_numpy(float)
    sy = df.sy.to_numpy(float)
    if key == "mv_pleiotropy":
        sign = np.where(x[:, 0] < 0, -1, 1)
        x = np.column_stack((np.ones(len(df)), x * sign[:, None]))
        result = weighted_fit(x, y*sign, sy, ["intercept", *names])
        ax.errorbar(result.beta, result.term, xerr=1.96*result.se, fmt="o", capsize=4)
        ax.axvline(0, ls="--")
        return f"MVMR-Egger · 按首暴露定向 · 截距 P = {result.p.iloc[0]:.4g}", {"回归系数": result}
    result = weighted_fit(x, y, sy, names)
    if key == "mv_lasso_mr":
        # 消去未惩罚暴露系数，对每个工具的直接效应施加 L1 惩罚。
        from sklearn.linear_model import lasso_path
        design = x/sy[:, None]
        project = np.eye(len(y)) - design @ np.linalg.pinv(design)
        alphas, effects, _ = lasso_path(project/sy, project @ (y/sy), max_iter=10000)
        active = abs(effects) > 1e-8
        rss = np.sum((project @ ((y[:, None]-effects)/sy[:, None]))**2, axis=0)
        bic = rss + active.sum(axis=0) * np.log(len(y))
        bic[active.sum(axis=0) >= len(y)-len(names)] = np.inf
        best = np.argmin(bic)
        keep = ~active[:, best]
        post = weighted_fit(x[keep], y[keep], sy[keep], names)
        ax.plot(alphas, effects.T)
        ax.axvline(alphas[best], ls="--")
        ax.set(xscale="log", xlabel="Penalty", ylabel="Direct effect")
        return f"直接效应 LASSO · BIC 选惩罚系数 · 保留 {keep.sum()}/{len(y)} 个工具", {
            "筛选后估计": post, "工具筛选": pd.DataFrame(dict(SNP=df.SNP, keep=keep, effect=effects[:, best])),
            "惩罚路径": pd.DataFrame(dict(alpha=alphas, Q=rss, BIC=bic))}
    parts = []
    for i, snp in enumerate(df.SNP):
        keep = np.arange(len(df)) != i
        parts.append(weighted_fit(x[keep], y[keep], sy[keep], names).assign(omitted=snp))
    loo = pd.concat(parts)
    for name, part in loo.groupby("term"):
        ax.plot(part.omitted.astype(str), part.beta, ".-", label=name)
    ax.legend()
    ax.tick_params(axis="x", rotation=60)
    ax.set(xlabel="Omitted instrument", ylabel="Estimate")
    return f"MVMR · Q = {result.Q.iloc[0]:.3f}，P = {result.Q_p.iloc[0]:.4g}", {"异质性": result, "留一法": loo}


def coloc(df, ax):
    # Wakefield ABF，两个连续标准化性状，单个因果位点假设。
    def log_abf(beta, se):
        r = .15**2/(se**2+.15**2)
        return .5*(np.log1p(-r) + r*(beta/se)**2)
    a = log_abf(df.bx.to_numpy(), df.sx.to_numpy())
    b = log_abf(df.by.to_numpy(), df.sy.to_numpy())
    # H3 仅含不同位点配对，前后缀 logsumexp 避免大数相减。
    left = np.logaddexp.accumulate(np.r_[-np.inf, b])[:-1]
    right = np.logaddexp.accumulate(np.r_[-np.inf, b[::-1]])[-2::-1]
    h3 = logsumexp(a + np.logaddexp(left, right))
    posterior = softmax([0, np.log(1e-4)+logsumexp(a), np.log(1e-4)+logsumexp(b),
                         np.log(1e-8)+h3, np.log(1e-5)+logsumexp(a+b)])
    labels = [f"H{i}" for i in range(5)]
    ax.bar(labels, posterior)
    ax.set(ylabel="Posterior probability", ylim=(0, 1))
    return f"单因果位点 ABF · PP.H4 = {posterior[4]:.4g} · 先验 1e−4 / 1e−4 / 1e−5", {
        "后验概率": pd.DataFrame(dict(hypothesis=labels, posterior=posterior)),
        "条件共定位概率": pd.DataFrame(dict(SNP=df.SNP, given_H4=softmax(a+b)))}


def mediation(df, ax):
    exposure = df[df["set"] == "X"]
    mediator = df[df["set"] == "M"]
    a = weighted_fit(exposure[["bx"]].values, exposure.bm.values, exposure.sm.values, ["X→M"])
    b = weighted_fit(mediator[["bm"]].values, mediator.by.values, mediator.sy.values, ["M→Y"])
    total = weighted_fit(exposure[["bx"]].values, exposure.by.values, exposure.sy.values, ["X→Y"])
    indirect = a.beta[0]*b.beta[0]
    se = np.hypot(a.beta[0]*b.se[0], b.beta[0]*a.se[0])
    overall = total.beta[0]
    estimates = [overall, overall-indirect, indirect]
    ax.bar(["Total", "Direct", "Indirect"], estimates)
    ax.set_ylabel("Effect")
    return "两步 IVW · 两组独立工具 · 间接效应使用一阶 Delta 标准误", {
        "效应": pd.DataFrame([dict(total=overall, direct=overall-indirect, indirect=indirect,
                                 indirect_se=se, proportion=indirect/overall if overall else None)]),
        "回归路径": pd.concat([a, b, total])}


def run(key, df, ax):
    identifiers = ["target", "SNP"] if key.startswith("drug_") and key != "drug_coloc" else ["SNP"]
    errors = df.filter(regex=r"^s[xyzm]\d*$")
    if df.duplicated(identifiers).any() or len(df) < 3 or (errors <= 0).any().any():
        raise ValueError("每组需不同的 SNP，标准误须为正，至少提供 3 条记录")
    if key == "drug_coloc":
        return coloc(df, ax)
    if key == "mr_mediation":
        if set(df["set"]) != {"X", "M"}:
            raise ValueError("set 需标明 X、M 两组独立工具")
        return mediation(df, ax)
    if key.startswith("mv_"):
        return multivariable(key, df, ax)
    records = []
    for target, group in df.groupby("target"):
        if len(group) < 3 or (group.bx == 0).any() or np.ptp(group.bx.abs()) == 0:
            raise ValueError("每个靶点至少需 3 个非零、强度不同的工具变量")
        data = group.assign(wald=group.by/group.bx, wald_se=group.sy/group.bx.abs())
        fit = mr_egger(data) if key == "drug_pleiotropy" else ivw(data)
        records.append(dict(target=target, **fit))
    table = pd.DataFrame(records)
    if key == "drug_heterogeneity":
        ax.barh(table.target.astype(str), table.Q)
        ax.set_xlabel("Cochran Q")
        summary = "分靶点异质性 · Cochran Q、P 与 I²"
    else:
        field = "intercept" if key == "drug_pleiotropy" else "beta"
        se = table.intercept_se if field == "intercept" else table.se
        ax.errorbar(table[field], table.target.astype(str), xerr=1.96*se, fmt="o", capsize=5)
        ax.axvline(0, ls="--")
        summary = "MR-Egger 截距检验" if field == "intercept" else "分靶点 IVW 效应与 95% 区间"
    return summary, {"靶点估计": table}
