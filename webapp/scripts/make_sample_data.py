"""生成 `static/sample/` 下的教学示例数据与清单（**全部为合成数据**）。

为什么要有这个脚本
------------------
`static/sample/demo_clinical.csv` 是「从示例数据开始」按钮、17 篇教程、以及
`tests/test_analysis.py` 等 27 个用例共同依赖的资产。它曾经只存在于某台机器上，
一旦丢失（本仓库不在版本控制下，无法 checkout 恢复），工作台点「载入示例」就 404，
adapter 冒烟测试全红。把生成逻辑写成脚本，资产随时可重建，且**口径可审**：
列数、行数、效应方向、事件率都写在代码里，不是手工 Excel 攒出来的黑盒。

设计约束（与 docs/p1-西医-ARCH.md §「示例数据」和 17 篇教程的推荐参数对齐）
--------------------------------------------------------------------------
1. **200 行 × 17 列**：`tests/test_workbench.py::test_upload_preview` 断言 rows==200、
   len(columns)==17，且 `sex` 必须是分类（字符串）、`age` 数值、`group` 两类、
   `treatment` 数值且两类（与 group 同源）。
2. **每列都得有下游**：id → 去标识化演示；age/bmi → 连续变量；sex/group → 分类；
   duration/event → 生存分析；label → 二分类结局；feature_1..8 → ML 特征；
   treatment → PSM/subgroup 的 0/1 处理变量。
3. **信号可控**：label/event 由 age、bmi、feature_1、feature_2 经 logit 生成，
   保证 logistic 能收敛、RandomForest 的 ROC 明显好于 0.5（否则教程里的
   「AUC 0.7x」截图与数据对不上），同时**不制造完全分离**（否则 OR 爆炸、CI 无限宽）。
4. **无缺失值**：sklearn 的 LR 不接受 NaN，示例数据一旦带缺失，4 个 ML 任务会直接崩；
   缺失处理属于「用户自己的数据」环节，不放进教学基线。
5. 固定随机种子 —— 任何人重跑都得到同一份 CSV，教程截图可复现。

用法
----
    cd webapp
    .venv\\Scripts\\python scripts/make_sample_data.py            # 写入 static/sample/
    .venv\\Scripts\\python scripts/make_sample_data.py --check     # 只校验现有文件口径

产物
----
    static/sample/demo_clinical.csv      200 × 17  西医统计/ML 用
    static/sample/demo_formula_herb.csv  方剂-中药长表  中医 5 任务用
    static/sample/manifest.json          kunai.sample.v1：17 任务 → 示例文件 + 推荐参数 + 教程 id
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent
SAMPLE_DIR = BASE_DIR / "static" / "sample"
CLINICAL = SAMPLE_DIR / "demo_clinical.csv"
FORMULA_HERB = SAMPLE_DIR / "demo_formula_herb.csv"
MANIFEST = SAMPLE_DIR / "manifest.json"

SEED = 20261125
N_ROWS = 200
FEATURES = [f"feature_{i}" for i in range(1, 9)]

#: 列顺序必须稳定：前端参数面板按列序渲染，教程里的截图也是这个顺序。
CLINICAL_COLUMNS = [
    "id", "age", "sex", "bmi", "group", "treatment",
    "duration", "event", "label", *FEATURES,
]
assert len(CLINICAL_COLUMNS) == 17, "示例表必须是 17 列（测试断言）"


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-x))


def build_clinical(n: int = N_ROWS, seed: int = SEED) -> list[dict]:
    """合成 200 例（去标识化的假号 + 临床常见分布），返回按列序排好的行。"""
    rng = np.random.default_rng(seed)

    # --- 人口学 ---
    age = np.clip(rng.normal(58, 12, n), 30, 85).round(1)
    sex = np.where(rng.random(n) < 0.55, "男", "女")
    bmi = np.clip(rng.normal(23.5, 3.2, n), 17.0, 33.0).round(1)
    is_male = (sex == "男").astype(float)

    # --- 处理分组：严格 1:1，且 treatment 与 group 同源（前 100 例 Treatment）---
    treatment = np.zeros(n, dtype=int)
    treatment[: n // 2] = 1
    rng.shuffle(treatment)                      # 打散顺序，避免「前一半都是处理组」
    group = np.where(treatment == 1, "Treatment", "Control")

    # --- 潜在因子 → 特征与结局共用，保证「特征有信号但非确定」---
    z = rng.normal(0, 1, (n, 3))
    feat = rng.normal(0, 1, (n, 8))
    feat[:, 0] = 0.85 * z[:, 0] + 0.53 * feat[:, 0]     # feature_1 与潜在因子 1 相关
    feat[:, 1] = 0.85 * z[:, 1] + 0.53 * feat[:, 1]
    feat[:, 2] = 0.70 * z[:, 2] + 0.71 * feat[:, 2]

    # --- 二分类结局 label：主效应来自 age/bmi/feature_1/feature_2 ---
    # 系数刻意压小：让 OR 落在 1.0–3.0 区间，教程里的森林图才有看头又不会发散
    logit_label = (
        -1.05
        + 0.040 * (age - 58)
        + 0.200 * (bmi - 23.5)
        + 0.75 * z[:, 0]
        + 0.45 * z[:, 1]
        + 0.25 * is_male
        + 0.30 * treatment            # 处理组略高，便于 subgroup 讲「方向不一致」
    )
    label = rng.binomial(1, _sigmoid(logit_label))

    # --- 生存：event 与 label 部分同源；有事件者随访更短（真实世界的删失形态）---
    # 截距调到事件率 ≈30%：教程 KM/COX 截图里两组曲线要能拉开，事件太少会是一条平线
    logit_event = -1.30 + 0.030 * (age - 58) + 0.70 * (label - 0.4) + 0.20 * z[:, 2]
    event = rng.binomial(1, _sigmoid(logit_event))
    dur_event = np.clip(rng.exponential(16, n) + 1.0, 1.0, 60.0)
    dur_censor = np.clip(rng.uniform(18, 60, n), 1.0, 60.0)
    duration = np.where(event == 1, dur_event, dur_censor).round(1)

    rows: list[dict] = []
    for i in range(n):
        row = {
            "id": f"S{i + 1:03d}",              # 假号，非住院号；PHI 不落在示例数据里
            "age": float(age[i]),
            "sex": str(sex[i]),
            "bmi": float(bmi[i]),
            "group": str(group[i]),
            "treatment": int(treatment[i]),
            "duration": float(duration[i]),
            "event": int(event[i]),
            "label": int(label[i]),
        }
        for j, name in enumerate(FEATURES):
            row[name] = round(float(feat[i, j]), 3)
        rows.append(row)
    return rows


#: 12 首常用方（药味取自 medtcm 内置 HERB 库的 85 味，保证四气/五味/归经能命中）。
#: 选方兼顾「补益 / 解表 / 清热 / 活血 / 理气 / 祛湿」六类，聚类与关联规则才有结构。
FORMULAS: dict[str, list[str]] = {
    "四君子汤": ["人参", "白术", "茯苓", "甘草"],
    "四物汤": ["熟地黄", "当归", "白芍", "川芎"],
    "八珍汤": ["人参", "白术", "茯苓", "甘草", "熟地黄", "当归", "白芍", "川芎"],
    "补中益气汤": ["黄芪", "人参", "白术", "甘草", "当归", "陈皮"],
    "六味地黄丸": ["熟地黄", "山茱萸", "山药", "泽泻", "牡丹皮", "茯苓"],
    "桂枝汤": ["桂枝", "白芍", "生姜", "大枣", "甘草"],
    "麻黄汤": ["麻黄", "桂枝", "杏仁", "甘草"],
    "小柴胡汤": ["柴胡", "黄芩", "半夏", "人参", "甘草", "生姜", "大枣"],
    "黄连解毒汤": ["黄连", "黄芩", "黄柏", "栀子"],
    "血府逐瘀汤": ["桃仁", "红花", "当归", "生地黄", "川芎", "赤芍", "牛膝", "桔梗"],
    "二陈汤": ["半夏", "陈皮", "茯苓", "甘草"],
    "平胃散": ["苍术", "厚朴", "陈皮", "甘草"],
}


def build_formula_herb() -> list[dict]:
    """方剂-中药长表：一行 = 一首方里的 一味药（频次/关联/聚类都吃这个形态）。"""
    rows: list[dict] = []
    for formula, herbs in FORMULAS.items():
        for herb in herbs:
            rows.append({"formula": formula, "herb": herb})
    return rows


def _manifest() -> dict:
    """17 任务 → 示例文件 + 推荐参数 + 教程 id（参数口径抄自 docs/教程/*.md 的参数表）。"""
    f8 = list(FEATURES)
    tasks = {
        "descriptive": {
            "sample": "demo_clinical.csv", "tutorial": "descriptive",
            "params": {"continuous_cols": ["age", "bmi"], "categorical_cols": ["sex", "group"]},
        },
        "table1": {
            "sample": "demo_clinical.csv", "tutorial": "table1",
            "params": {"group_col": "group", "continuous_cols": ["age", "bmi"],
                       "categorical_cols": ["sex"]},
        },
        "hypothesis": {
            "sample": "demo_clinical.csv", "tutorial": "hypothesis",
            "params": {"group_col": "group", "continuous_cols": ["age", "bmi"],
                       "categorical_cols": ["sex"]},
        },
        "logistic": {
            "sample": "demo_clinical.csv", "tutorial": "logistic",
            "params": {"outcome": "label", "features": ["age", "bmi", "feature_1", "feature_2"]},
        },
        "cox": {
            "sample": "demo_clinical.csv", "tutorial": "cox",
            "params": {"duration": "duration", "event": "event",
                       "exposure": "age", "covariates": ["bmi"]},
        },
        "km": {
            "sample": "demo_clinical.csv", "tutorial": "km",
            "params": {"duration": "duration", "event": "event", "group": "group"},
        },
        "psm": {
            "sample": "demo_clinical.csv", "tutorial": "psm",
            "params": {"treatment": "treatment", "covariates": ["age", "bmi"],
                       "caliper": 0.2, "ratio": 1},
        },
        "subgroup": {
            "sample": "demo_clinical.csv", "tutorial": "subgroup",
            "params": {"outcome": "label", "treatment": "treatment",
                       "subgroup_var": "sex", "covariates": []},
        },
        "ml_feature_select": {
            "sample": "demo_clinical.csv", "tutorial": "ml_feature_select",
            "params": {"label": "label", "features": f8, "topn": 10, "threshold": 0.9},
        },
        "ml_model": {
            "sample": "demo_clinical.csv", "tutorial": "ml_model",
            "params": {"label": "label", "features": f8,
                       "models": ["LR", "RandomForest"], "test_size": 0.2},
        },
        "ml_evaluate": {
            "sample": "demo_clinical.csv", "tutorial": "ml_evaluate",
            "params": {"label": "label", "features": f8, "model": "RandomForest"},
        },
        "ml_interpretability": {
            "sample": "demo_clinical.csv", "tutorial": "ml_interpretability",
            "params": {"label": "label", "features": f8, "model": "RandomForest", "topn": 8},
        },
        "tcm_freq": {
            "sample": "demo_formula_herb.csv", "tutorial": "tcm_freq",
            "params": {"herb_col": "herb"},
        },
        "tcm_property": {
            "sample": "demo_formula_herb.csv", "tutorial": "tcm_property",
            "params": {"herb_col": "herb"},
        },
        "tcm_effect": {
            "sample": "demo_formula_herb.csv", "tutorial": "tcm_effect",
            "params": {"herb_col": "herb"},
        },
        "tcm_assoc": {
            "sample": "demo_formula_herb.csv", "tutorial": "tcm_assoc",
            "params": {"formula_col": "formula", "herb_col": "herb",
                       "min_support": 0.1, "min_confidence": 0.5},
        },
        "tcm_cluster": {
            "sample": "demo_formula_herb.csv", "tutorial": "tcm_cluster",
            "params": {"formula_col": "formula", "herb_col": "herb",
                       "method": "average", "top_n": 30},
        },
    }
    return {
        "schema": "kunai.sample.v1",
        "generated_by": "scripts/make_sample_data.py",
        "seed": SEED,
        "note": "全部为合成数据，不含任何真实病例或个人健康信息（PHI）；仅用于教学与流程演示。",
        "clinical": {"file": "demo_clinical.csv", "rows": N_ROWS, "columns": CLINICAL_COLUMNS},
        "tcm": {"file": "demo_formula_herb.csv",
                "formulas": len(FORMULAS),
                "rows": sum(len(v) for v in FORMULAS.values())},
        "tasks": tasks,
    }


def _write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    print(f"  写入 {path.relative_to(BASE_DIR)}  {len(rows)} 行 × {len(columns)} 列")


def check() -> int:
    """只校验不重写：列数/行数/关键分布是否仍满足测试与教程口径。"""
    ok = True
    if not CLINICAL.is_file():
        print(f"[MISS] {CLINICAL} 不存在")
        return 1
    with CLINICAL.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        columns = list(reader.fieldnames or [])
        rows = list(reader)
    if columns != CLINICAL_COLUMNS:
        print(f"[FAIL] 列不符：{columns}")
        ok = False
    if len(rows) != N_ROWS:
        print(f"[FAIL] 行数 {len(rows)} != {N_ROWS}")
        ok = False
    rates = {}
    for key in ("label", "event", "treatment"):
        vals = [r.get(key) for r in rows]
        rates[key] = sum(1 for v in vals if str(v) in ("1", "1.0")) / max(len(rows), 1)
    if not 0.15 <= rates["label"] <= 0.65:
        print(f"[WARN] label 阳性率 {rates['label']:.3f} 偏离 0.15–0.65，教程示例会失真")
    if not FORMULA_HERB.is_file():
        print(f"[MISS] {FORMULA_HERB} 不存在")
        ok = False
    if not MANIFEST.is_file():
        print(f"[MISS] {MANIFEST} 不存在")
        ok = False
    if ok:
        print(f"[OK] 行数 {len(rows)}、列数 {len(columns)}；"
              f"阳性率 label={rates['label']:.2f} event={rates['event']:.2f} "
              f"treatment={rates['treatment']:.2f}")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="生成/校验 kunai 教学示例数据（合成数据）")
    ap.add_argument("--check", action="store_true", help="只校验现有文件，不重写")
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()

    if args.check:
        return check()

    print("生成合成示例数据（无真实病例）...")
    clinical = build_clinical(seed=args.seed)
    _write_csv(CLINICAL, clinical, CLINICAL_COLUMNS)

    fh_rows = build_formula_herb()
    _write_csv(FORMULA_HERB, fh_rows, ["formula", "herb"])

    MANIFEST.write_text(json.dumps(_manifest(), ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
    print(f"  写入 {MANIFEST.relative_to(BASE_DIR)}  {len(_manifest()['tasks'])} 任务")

    label_rate = sum(r["label"] for r in clinical) / len(clinical)
    event_rate = sum(r["event"] for r in clinical) / len(clinical)
    print(f"  阳性率：label={label_rate:.2%}，event={event_rate:.2%}"
          f"（教程里 AUC 0.7x / 事件率 ~30% 的口径即由此而来）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
