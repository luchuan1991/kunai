"""生成演示数据：小样本、合成、无真实患者信息，可安全分发。

用法::

    python -m kunai_std.examples.make_demo_data --out ./examples

产出
----
* ``clinical_demo.csv``：180 例 × 14 列（分组、年龄、BMI、合并症、化验、结局、随访）
* ``triples_demo.csv``：中医"证候-方剂-药物-靶点"示例三元组（40 条）
* ``ratings_demo.csv``：两名评价者对 60 例的一致性评分（做 ICC 用）
* ``items_demo.csv``：8 个量表条目 × 120 例（做 Cronbach α 用）

数据是**固定种子模拟**的，与任何真实研究无关，仅用于跑通流程与写示例。
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20261122


def clinical(n: int = 180, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    age = rng.normal(58, 12, n).clip(18, 90)
    bmi = rng.normal(24, 3.4, n).clip(15, 40)
    sex = rng.choice(["男", "女"], n, p=[0.55, 0.45])
    group = rng.choice(["对照", "干预"], n, p=[0.5, 0.5])
    hypertension = (rng.random(n) < 1 / (1 + np.exp(-(0.03 * (age - 55) + 0.4)))).astype(int)
    diabetes = (rng.random(n) < 0.28).astype(int)
    # 干预组略有改善，制造可检出的组间差异
    effect = np.where(group == "干预", -0.55, 0.0)
    score = 42 + 0.25 * age + 0.9 * bmi - 3 * diabetes + effect * 5 + rng.normal(0, 6, n)
    crp = np.exp(rng.normal(1.1 + 0.4 * diabetes - 0.05 * (group == "干预"), 0.6, n))
    follow = rng.integers(6, 48, n)
    # 事件风险由年龄、CRP、干预共同决定（用于生存分析与 logistic）
    lp = -1.05 + 0.035 * (age - 58) + 0.35 * np.log(crp) - 0.7 * (group == "干预")
    p_event = 1 / (1 + np.exp(-lp))
    event = (rng.random(n) < p_event).astype(int)
    time = np.where(event == 1, rng.integers(1, follow + 1), follow)

    return pd.DataFrame({
        "患者编号": [f"D{i:04d}" for i in range(1, n + 1)],
        "分组": group,
        "年龄": age.round(1),
        "性别": sex,
        "BMI": bmi.round(1),
        "高血压": hypertension,
        "糖尿病": diabetes,
        "CRP": crp.round(2),
        "评分": score.round(1),
        "结局": event,
        "随访月": time,
        "住院天数": rng.gamma(4, 2.2, n).round(0).astype(int),
        "分期": rng.choice(["I", "II", "III"], n, p=[0.35, 0.4, 0.25]),
        "中心": rng.choice(["中心A", "中心B", "中心C"], n, p=[0.5, 0.3, 0.2]),
    })


def triples() -> pd.DataFrame:
    rows = [
        ("四君子汤", "主治", "脾胃气虚证"), ("四君子汤", "组成", "人参"),
        ("四君子汤", "组成", "白术"), ("四君子汤", "组成", "茯苓"),
        ("四君子汤", "组成", "甘草"), ("人参", "功效", "大补元气"),
        ("白术", "功效", "健脾益气"), ("茯苓", "功效", "利水渗湿"),
        ("甘草", "功效", "调和诸药"), ("脾胃气虚证", "表现", "食少便溏"),
        ("脾胃气虚证", "表现", "面色萎白"), ("脾胃气虚证", "治法", "益气健脾"),
        ("六味地黄丸", "主治", "肾阴虚证"), ("六味地黄丸", "组成", "熟地黄"),
        ("六味地黄丸", "组成", "山茱萸"), ("六味地黄丸", "组成", "山药"),
        ("六味地黄丸", "组成", "泽泻"), ("六味地黄丸", "组成", "牡丹皮"),
        ("六味地黄丸", "组成", "茯苓"), ("肾阴虚证", "表现", "腰膝酸软"),
        ("肾阴虚证", "表现", "潮热盗汗"), ("熟地黄", "功效", "滋阴补血"),
        ("山茱萸", "功效", "补益肝肾"), ("山药", "功效", "补脾养胃"),
        ("泽泻", "功效", "利水泄热"), ("牡丹皮", "功效", "清热凉血"),
        ("补中益气汤", "主治", "中气下陷证"), ("补中益气汤", "组成", "黄芪"),
        ("补中益气汤", "组成", "升麻"), ("补中益气汤", "组成", "柴胡"),
        ("黄芪", "功效", "补气升阳"), ("升麻", "功效", "升举阳气"),
        ("柴胡", "功效", "疏肝解郁"), ("中气下陷证", "表现", "久泻脱肛"),
        ("逍遥散", "主治", "肝郁脾虚证"), ("逍遥散", "组成", "柴胡"),
        ("逍遥散", "组成", "当归"), ("逍遥散", "组成", "白芍"),
        ("当归", "功效", "补血活血"), ("白芍", "功效", "养血柔肝"),
    ]
    return pd.DataFrame(rows, columns=["head", "relation", "tail"])


def ratings(n: int = 60, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed + 1)
    true = rng.normal(50, 12, n)
    r1 = true + rng.normal(0, 3.2, n)
    r2 = true + rng.normal(0, 3.8, n)
    return pd.DataFrame({
        "受试者": [f"S{i:03d}" for i in range(1, n + 1)],
        "评价者A": r1.round(1),
        "评价者B": r2.round(1),
    })


def items(n: int = 120, k: int = 8, seed: int = SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed + 2)
    latent = rng.normal(0, 1, n)
    data = {}
    for j in range(k):
        load = 0.6 + 0.03 * j
        data[f"Q{j+1}"] = np.clip(
            np.round(3 + load * latent + rng.normal(0, 0.7, n)), 1, 5
        ).astype(int)
    return pd.DataFrame(data)


def trial(n: int = 200, seed: int = SEED + 3) -> pd.DataFrame:
    """前后对照试验数据：基线/终点双时点，供「临床试验差值分析」使用。

    干预组降压幅度更大、反应率更高，便于演示组内/组间/ANCOVA 三种口径的差别。
    """
    rng = np.random.default_rng(seed)
    group = rng.choice(["对照", "干预"], n, p=[0.5, 0.5])
    age = rng.normal(62, 10, n).clip(30, 88)
    sex = rng.choice(["男", "女"], n, p=[0.52, 0.48])
    base_sbp = rng.normal(152, 12, n)
    delta = np.where(group == "干预", -18, -9) + rng.normal(0, 9, n)
    end_sbp = base_sbp + delta
    base_ldl = rng.normal(3.4, 0.8, n)
    end_ldl = base_ldl + np.where(group == "干预", -0.8, -0.3) + rng.normal(0, 0.5, n)
    base_crp = np.exp(rng.normal(1.0, 0.5, n))
    end_crp = base_crp * np.exp(np.where(group == "干预", -0.35, -0.1) + rng.normal(0, 0.3, n))
    return pd.DataFrame({
        "患者编号": [f"T{i:04d}" for i in range(1, n + 1)],
        "分组": group,
        "年龄": age.round(1),
        "性别": sex,
        "基线收缩压": base_sbp.round(1),
        "终点收缩压": end_sbp.round(1),
        "基线LDL": base_ldl.round(2),
        "终点LDL": end_ldl.round(2),
        "基线CRP": base_crp.round(2),
        "终点CRP": end_crp.round(2),
        "依从性": rng.choice(["好", "一般", "差"], n, p=[0.6, 0.3, 0.1]),
    })


def rates(seed: int = SEED + 4) -> pd.DataFrame:
    """分年龄组的人口与死亡数：供「率的标准化」演示。

    两个地区**年龄别死亡率完全相同**，但年龄结构不同（A 更老），
    因此粗率 A>B，直接标化后两者接近——这正是"粗率不能直接比"的经典例子。
    """
    rng = np.random.default_rng(seed)
    age_rate = {"0-14": 0.0008, "15-44": 0.0018, "45-64": 0.0080, "65+": 0.0450}
    structure = {
        "地区A": {"0-14": 0.12, "15-44": 0.30, "45-64": 0.30, "65+": 0.28},
        "地区B": {"0-14": 0.18, "15-44": 0.42, "45-64": 0.26, "65+": 0.14},
    }
    total = {"地区A": 220000, "地区B": 150000}
    rows = []
    for region, dist in structure.items():
        for label, share in dist.items():
            pop = int(total[region] * share)
            cases = int(pop * age_rate[label] * rng.uniform(0.92, 1.08))
            rows.append({"地区": region, "年龄组": label, "死亡数": cases, "人口数": pop})
    return pd.DataFrame(rows)


def scale_items(n: int = 400, seed: int = SEED + 5) -> pd.DataFrame:
    """两维度 Likert 量表（8 条目 × 400 例）：供 EFA/CFA 演示。

    Q1–Q4 属"认知负荷"，Q5–Q8 属"情绪反应"，两维度相关 0.3；1–5 计分。
    """
    rng = np.random.default_rng(seed)
    F = rng.multivariate_normal([0, 0], [[1, 0.3], [0.3, 1]], n)
    L = np.array([[.80, 0], [.75, 0], [.70, 0], [.65, 0],
                  [0, .80], [0, .75], [0, .70], [0, .65]])
    X = F @ L.T + rng.normal(0, np.sqrt(1 - (L**2).sum(axis=1)), (n, 8))
    items = np.clip(np.round(X * 1.2 + 3.5), 1, 5).astype(int)
    return pd.DataFrame(items, columns=[f"Q{i + 1}" for i in range(8)])


def longitudinal(n_patient: int = 90, visits: int = 4, seed: int = SEED + 6) -> pd.DataFrame:
    """纵向随访数据：90 例 × 4 次访视，含随机截距与治疗效应。

    结局"评分"随时间下降，干预组下降更快；患者间存在稳定差异（ICC≈0.5），
    用于演示混合效应模型为何优于普通回归。
    """
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(1, n_patient + 1):
        treat = rng.choice(["对照", "干预"], p=[0.5, 0.5])
        base = rng.normal(0, 1.0)          # 随机截距（患者间差异）
        age = rng.normal(60, 9)
        for v in range(visits):
            month = v * 3
            slope = -1.2 if treat == "干预" else -0.5
            score = 60 + base * 5 + slope * v + 0.05 * (age - 60) + rng.normal(0, 3)
            rows.append({
                "患者编号": f"L{i:03d}", "分组": treat, "年龄": round(age, 1),
                "访视": v + 1, "随访月": month, "评分": round(score, 1),
            })
    return pd.DataFrame(rows)


def prepost(n_per: int = 60, seed: int = SEED + 7) -> pd.DataFrame:
    """三组干预前后数据：供「前后差值差异性分析」演示。

    A/B/C 三种方案的收缩压下降幅度分别约 15/9/4 mmHg，基线相近，
    便于验证"差值两两比较"能把 A 与 C 分开。
    """
    rng = np.random.default_rng(seed)
    rows = []
    effects = {"A方案": -15.0, "B方案": -9.0, "C方案": -4.0}
    for name, eff in effects.items():
        base = rng.normal(140, 12, n_per)
        fup = base + eff + rng.normal(0, 6, n_per)
        for b, f in zip(base, fup, strict=False):
            rows.append({"干预方案": name, "基线收缩压": round(float(b), 1),
                         "随访收缩压": round(float(f), 1),
                         "基线LDL": round(float(rng.normal(2.9, 0.7)), 2)})
    df = pd.DataFrame(rows)
    df["随访LDL"] = (df["基线LDL"] - np.where(df["干预方案"] == "A方案", 0.6,
                                        np.where(df["干预方案"] == "B方案", 0.3, 0.1))
                     + rng.normal(0, 0.25, len(df))).round(2)
    return df


def main() -> int:
    ap = argparse.ArgumentParser(description="生成 kunai_std 演示数据")
    ap.add_argument("--out", default=str(Path(__file__).parent), help="输出目录")
    ap.add_argument("--n", type=int, default=180, help="临床样本量")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "clinical_demo.csv": clinical(args.n),
        "trial_demo.csv": trial(),
        "rates_demo.csv": rates(),
        "triples_demo.csv": triples(),
        "ratings_demo.csv": ratings(),
        "items_demo.csv": items(),
        "scale_demo.csv": scale_items(),
        "longitudinal_demo.csv": longitudinal(),
        "prepost_demo.csv": prepost(),
    }
    for name, df in files.items():
        path = out / name
        df.to_csv(path, index=False, encoding="utf-8-sig")
        print(f"写出 {path}（{df.shape[0]} 行 × {df.shape[1]} 列）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
