"""演示图: 一条真实的临床数据分析流水线.

用合成数据跑通 DAG 分叉与汇聚, 覆盖:
  ① 并行分支      两个独立分析同时跑
  ② 汇聚节点      等两个分支都完成后汇总
  ③ 断点续跑      中途失败后重跑自动跳过已完成节点
  ④ 产物登记      图/表/报告全程留痕

数据是合成的, 不含任何真实患者信息.
"""

from __future__ import annotations

import json
import time
from typing import Any

import numpy as np

from .core.context import RunContext
from .graph import Graph, Node


def _synthetic_cohort(n: int = 400, seed: int = 42) -> dict[str, Any]:
    """构造合成队列: 模拟血透患者基线 + 随访结局."""
    rng = np.random.default_rng(seed)
    age = rng.normal(62, 12, n).clip(18, 90)
    sex = rng.integers(0, 2, n)
    albumin = rng.normal(36, 4, n)
    crp = rng.lognormal(1.2, 0.8, n)
    # 简化风险模型: 白蛋白低、CRP 高 -> 事件风险高
    lp = -0.15 * (albumin - 36) + 0.45 * (np.log(crp) - 1.2) + 0.02 * (age - 62)
    p_event = 1 / (1 + np.exp(-(-1.6 + lp)))
    event = rng.binomial(1, p_event)
    return {
        "age": age.tolist(), "sex": sex.tolist(),
        "albumin": albumin.tolist(), "crp": crp.tolist(),
        "event": event.tolist(), "n": n,
    }


# ---------- 节点函数 ----------

def task_prepare(ctx: RunContext) -> dict[str, Any]:
    """生成并落盘合成数据."""
    data = _synthetic_cohort(n=int(ctx.params.get("n", 400)),
                             seed=int(ctx.params.get("seed", 42)))
    path = ctx.produce("cohort.json", json.dumps(data), kind="data")
    ctx.produce("prepare.txt", f"n={data['n']}, events={sum(data['event'])}\n",
                kind="log")
    return {"n": data["n"], "events": int(sum(data["event"])), "path": str(path)}


def task_describe(ctx: RunContext) -> dict[str, Any]:
    """分支 A: 描述性统计."""
    import pandas as pd

    data = json.loads((ctx.artifacts / "cohort.json").read_text(encoding="utf-8"))
    df = pd.DataFrame(data)
    desc = df[["age", "albumin", "crp"]].describe().round(2)
    ctx.produce("table_describe.csv", desc.to_csv(), kind="table")

    text = ["# 基线特征", "", "| 变量 | 均值 | 标准差 | 最小 | 最大 |", "|---|---|---|---|---|"]
    for col in ["age", "albumin", "crp"]:
        text.append(f"| {col} | {df[col].mean():.2f} | {df[col].std():.2f} | "
                    f"{df[col].min():.2f} | {df[col].max():.2f} |")
    text.append(f"\n事件数 {int(df['event'].sum())} / {len(df)}")
    ctx.produce("table_describe.md", "\n".join(text), kind="table")
    return {"rows": len(df), "event_rate": round(float(df["event"].mean()), 4)}


def task_model(ctx: RunContext) -> dict[str, Any]:
    """分支 B: 逻辑回归风险模型."""
    import pandas as pd
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split

    data = json.loads((ctx.artifacts / "cohort.json").read_text(encoding="utf-8"))
    df = pd.DataFrame(data)
    feats = ["age", "sex", "albumin", "crp"]
    X = df[feats].assign(lcrp=np.log(df["crp"]))[["age", "sex", "albumin", "lcrp"]]
    y = df["event"]
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.3,
                                              random_state=42, stratify=y)
    model = LogisticRegression(max_iter=1000).fit(X_tr, y_tr)
    prob = model.predict_proba(X_te)[:, 1]

    coef = {c: round(float(v), 4) for c, v in zip(X.columns, model.coef_[0])}
    res = {"auc": round(float(roc_auc_score(y_te, prob)), 4),
           "coef": coef, "n_train": int(len(X_tr)), "n_test": int(len(X_te))}
    ctx.produce("model_result.json", json.dumps(res, indent=2), kind="result")

    body = ["# 风险模型", "", f"- 训练/验证: {res['n_train']} / {res['n_test']}",
            f"- 验证集 AUC: **{res['auc']}**", "", "## 系数", ""]
    for k, v in coef.items():
        body.append(f"- {k}: {v}")
    ctx.produce("model_report.md", "\n".join(body), kind="report")
    return res


def task_plot(ctx: RunContext) -> dict[str, Any]:
    """绘图分支: 依赖 describe 完成."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd

    data = json.loads((ctx.artifacts / "cohort.json").read_text(encoding="utf-8"))
    df = pd.DataFrame(data)

    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), dpi=150)
    axes[0].hist(df["albumin"], bins=25, color="#c0392b", alpha=.75)
    axes[0].set_title("Serum albumin (g/L)")
    axes[0].set_xlabel("albumin"); axes[0].set_ylabel("count")

    axes[1].scatter(df["age"], df["crp"], c=df["event"],
                    cmap="RdYlGn_r", s=12, alpha=.8)
    axes[1].set_title("Age vs CRP (color = event)")
    axes[1].set_xlabel("age"); axes[1].set_ylabel("CRP (mg/L)")
    fig.tight_layout()

    out = ctx.artifacts / "figure_distribution.png"
    fig.savefig(out)
    plt.close(fig)
    ctx.adopt(out, kind="figure")
    return {"figure": out.name}


def task_summarize(ctx: RunContext) -> dict[str, Any]:
    """汇聚节点: 等两个分支都完成."""
    # 直接读两个分支产物, 不依赖数据库
    model = json.loads((ctx.artifacts / "model_result.json").read_text(encoding="utf-8"))
    desc_md = (ctx.artifacts / "table_describe.md").read_text(encoding="utf-8")

    lines = ["# 分析汇总报告", "",
             f"生成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}", "",
             "## 模型表现", "",
             f"验证集 AUC = **{model['auc']}**", "", desc_md, "",
             "## 产物", "",
             "- table_describe.md / .csv",
             "- model_result.json / model_report.md",
             "- figure_distribution.png"]
    ctx.produce("report.md", "\n".join(lines), kind="report")
    return {"auc": model["auc"], "model_n_train": model["n_train"]}


# ---------- 图定义 ----------

def build_demo_graph() -> Graph:
    """prepare 之后三分支并行, 最后汇总.

    prepare ─┬─ describe ─┬─ plot ──┐
             └─ model ────┴─────────┴─ summarize
    """
    g = Graph("demo-clinical")
    g.add(Node("prepare", task_prepare, [], {"n": 400, "seed": 42}, agent="loader"))
    g.add(Node("describe", task_describe, ["prepare"], agent="statistician"))
    g.add(Node("model", task_model, ["prepare"], agent="modeler", retries=2))
    g.add(Node("plot", task_plot, ["describe"], agent="visualizer"))
    g.add(Node("summarize", task_summarize, ["describe", "model", "plot"],
               agent="main"))
    return g
