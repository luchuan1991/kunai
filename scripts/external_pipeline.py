"""用 D:/kunai_data 的真实数据跑通 kunai 的临床统计与建模，并出图。
（路径可用环境变量 KUNAI_EXTERNAL_DATA 覆盖，不绑定具体盘符）

四套数据、25 条分析：

* ``MASTER``（237 例 × 128）临床 + 107 个影像组学特征 + 二分类/多分类/连续/生存四种结局
* ``EXT``（1832 例）维生素 D 暴露 → 结局，含随访时间
* ``RATERS``（63 例 × 11 位评分者）评分者一致性
* ``TCM``（237 例 × 16 个四分级症状）中医证候 → B 超诊断阳性

产物：``_data/external_out/{runs,tables,figures,report.csv,summary.md,index.html}``。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "_data" / "external"
OUT = ROOT / "_data" / "external_out"

os.environ.setdefault("KUNAI_DATA_DIR", str(ROOT / "_data"))
os.environ.setdefault("KUNAI_OUT_DIR", str(OUT / "runs"))
os.environ.setdefault("KUNAI_PROGRESS", "0")

sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402


# ---------------------------------------------------------------------------
# 数据
# ---------------------------------------------------------------------------
def load() -> dict[str, pd.DataFrame]:
    master = pd.read_csv(DATA / "master.csv")
    ext = pd.read_csv(DATA / "cohort_ext.csv")
    raters = pd.read_csv(DATA / "raters.csv")
    tcm = pd.read_csv(DATA / "tcm_grade.csv")
    return {"MASTER": master, "EXT": ext, "RATERS": raters, "TCM": tcm}


def radiomics_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c.startswith("original_")]


# ---------------------------------------------------------------------------
# 前置产物
# ---------------------------------------------------------------------------
def split_by_group(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """数据自带 train/val 划分（group 列），直接复用，不重新随机拆。"""
    tr = df[df["group"].astype(str).str.lower().eq("train")].copy()
    va = df[df["group"].astype(str).str.lower().eq("val")].copy()
    if len(tr) < 20 or len(va) < 10:      # 分不开时才回退
        rng = np.random.default_rng(42)
        idx = rng.permutation(len(df))
        cut = int(len(df) * 0.8)
        return df.iloc[idx[:cut]].copy(), df.iloc[idx[cut:]].copy()
    return tr, va


def logit_prob(df: pd.DataFrame, y: str, xs: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """拟合一个 logistic 拿概率，供 prediction/calibration 使用。"""
    from sklearn.linear_model import LogisticRegression

    d = df[[y, *xs]].dropna()
    model = LogisticRegression(max_iter=3000).fit(d[xs], d[y].astype(int))
    return d[y].astype(int).to_numpy(), model.predict_proba(d[xs])[:, 1]


def vd_tertile(df: pd.DataFrame) -> pd.DataFrame:
    """维生素 D 三分位分组，用于 KM 曲线（连续暴露直接分组才有临床可读性）。"""
    d = df.copy()
    d["VD分组"] = pd.qcut(d["Exp_VD"], 3, labels=["低", "中", "高"])
    return d


def raters_items(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c != "ID"]


# ---------------------------------------------------------------------------
# 25 条分析
# ---------------------------------------------------------------------------
def cases() -> list[dict]:
    m_radio = "MASTER"      # 占位，实际在 main 里补列名

    def c(cid, entry, data=None, prep=None, note="", **kw):
        return {"id": cid, "entry": entry, "data": data, "prep": prep,
                "kw": kw, "note": note}

    return [
        # ---------- MASTER：临床与结局 ----------
        c("m_table1", "kunai_std.stats.table1:table1", "MASTER",
          by="结局", vars=["age", "BMI", "Tstage", "gender", "chemotherapy", "smoke", "drink"]),
        c("m_logistic", "kunai_std.stats.logistic:logit", "MASTER",
          y="结局", xs=["age", "BMI", "Tstage", "gender", "chemotherapy"]),
        c("m_uni", "kunai_std.stats.uni:uni_multivar", "MASTER",
          y="结局", candidates=["age", "BMI", "Tstage", "gender", "chemotherapy", "smoke", "drink"],
          family="logistic"),
        c("m_nomogram", "kunai_std.stats.prediction:nomogram", "MASTER",
          y="结局", xs=["age", "BMI", "Tstage", "chemotherapy"]),
        # ---------- MASTER：影像组学 ----------
        c("m_corr", "kunai_std.stats.correlation:corr_matrix", "MASTER", prep="corr"),
        c("m_pca", "kunai_std.stats.dimreduce:pca_analysis", "MASTER", prep="pca"),
        c("m_lasso", "kunai_std.stats.penalized:penalized_regression", "MASTER", prep="lasso",
          y="结局", family="binomial"),
        c("m_vselect", "kunai_std.stats.variable_selection:variable_selection", "MASTER",
          prep="vselect", y="结局", family="logistic"),
        c("m_cluster", "kunai_std.stats.cluster:cluster_analysis", "MASTER", prep="cluster"),
        c("m_diag", "kunai_std.stats.diagnostic:diagnostic_test", "MASTER", prep="diag"),
        # ---------- MASTER：预测建模 ----------
        c("m_predfit", "kunai_std.stats.predflow:fit_logistic_prediction", "MASTER", prep="predfit",
          y="结局"),
        c("m_predval", "kunai_std.stats.predflow:validate_prediction", "MASTER", prep="predval",
          y="结局"),
        c("m_predflow", "kunai_std.stats.predflow:prediction_flow", "MASTER", prep="predflow",
          y="结局", ratio=0.8, seed=1234),
        c("m_calib", "kunai_std.stats.calibration:calibration_binary", "MASTER", prep="calib"),
        # ---------- MASTER：生存 ----------
        c("m_km", "kunai_std.stats.survival:survival_analysis", "MASTER",
          time="duration", event="event", group="Tstage"),
        c("m_cox", "kunai_std.stats.survival:cox_regression", "MASTER",
          time="duration", event="event",
          candidates=["age", "BMI", "Tstage", "chemotherapy"]),
        # ---------- MASTER：多分类 / 连续 ----------
        c("m_multinom", "kunai_std.stats:multinom", "MASTER",
          y="label_multiclass_label", xs=["age", "BMI", "Tstage"]),
        c("m_linear", "kunai_std.stats.linear:ols", "MASTER",
          y="label_reg_label", xs=["age", "BMI", "Tstage"]),
        # ---------- EXT：1832 例 ----------
        c("e_table1", "kunai_std.stats.table1:table1", "EXT", by="label",
          vars=["Exp_VD", "Cov_Age", "Cov_Smk", "Cov_Alc", "Cov_HBP", "Cov_CVD",
                "InflammatoryIndex"]),
        c("e_logistic", "kunai_std.stats.logistic:logit", "EXT",
          y="label", xs=["Exp_VD", "Cov_Age", "Cov_Smk", "Cov_HBP", "InflammatoryIndex"]),
        c("e_rcs", "kunai_std.stats.trend:rcs_analysis", "EXT",
          outcome="label", exposure="Exp_VD", family="logistic"),
        c("e_km", "kunai_std.stats.survival:survival_analysis", "EXT", prep="vd",
          time="TTS", event="label", group="VD分组"),
        # ---------- RATERS：评分者一致性 ----------
        c("r_icc", "kunai_std.stats.reliability:reliability", "RATERS", prep="raters"),
        # ---------- TCM：证候 → B 超 ----------
        c("t_table1", "kunai_std.stats.table1:table1", "TCM", prep="tcm_table"),
        c("t_logistic", "kunai_std.stats.logistic:logit", "TCM", prep="tcm_logit",
          y="B超诊断阳性=1"),
        c("t_corr", "kunai_std.stats.correlation:corr_matrix", "TCM", prep="tcm_corr"),
    ]


# ---------------------------------------------------------------------------
# 执行
# ---------------------------------------------------------------------------
def resolve(case: dict, data: dict[str, pd.DataFrame]) -> tuple[list, dict]:
    from kunai_std.core.registry import find_entry

    kw = dict(case["kw"])
    prep = case.get("prep")
    master, ext = data["MASTER"], data["EXT"]
    radio = radiomics_cols(master)

    if prep == "corr":
        kw["cols"] = radio[:12]
    elif prep == "pca":
        kw["vars"] = radio
    elif prep == "lasso":
        kw["xs"] = radio
    elif prep == "vselect":
        kw["xs"] = ["age", "BMI", "Tstage"] + radio[:10]
    elif prep == "cluster":
        kw["vars"] = radio[:10]
    elif prep == "diag":
        kw.update(gold="结局", test=radio[3])
    elif prep == "predfit":
        kw["xs"] = ["age", "BMI", "Tstage", "chemotherapy"] + radio[:3]
    elif prep == "predval":
        tr, va = split_by_group(master)
        kw.update(train=tr, valid=va)
        kw["xs"] = ["age", "BMI", "Tstage", "chemotherapy"] + radio[:3]
    elif prep == "predflow":
        kw["xs"] = ["age", "BMI", "Tstage", "chemotherapy"] + radio[:3]
    elif prep == "calib":
        y, p = logit_prob(master, "结局", ["age", "BMI", "Tstage", "chemotherapy"])
        kw.update(y=y, p=p)
    elif prep == "vd":
        kw["df"] = vd_tertile(ext)
        return [], kw
    elif prep == "raters":
        kw["items"] = raters_items(data["RATERS"])
    elif prep == "tcm_table":
        tcm = data["TCM"]
        kw.update(by="B超诊断阳性=1",
                  vars=[c for c in tcm.columns if c not in ("ID", "B超诊断阳性=1")])
    elif prep == "tcm_logit":
        tcm = data["TCM"]
        kw["xs"] = [c for c in tcm.columns if c not in ("ID", "B超诊断阳性=1")]
    elif prep == "tcm_corr":
        tcm = data["TCM"]
        kw["cols"] = [c for c in tcm.columns if c not in ("ID", "B超诊断阳性=1")]

    # 这两个命令的主数据已经在 kw 里（train/valid、y/p），不能再给位置参数：
    # 否则 Python 会报「got multiple values for argument」，实测已复现
    if prep in ("predval", "calib"):
        return [], kw

    tag = case.get("data")
    if tag is None:
        return [], kw
    return [data[tag].copy()], kw


def run_case(case: dict, data: dict, fig_dir: Path, tbl_dir: Path) -> dict:
    from kunai_std.core.registry import find_entry

    t0 = time.time()
    row = {"id": case["id"], "entry": case["entry"], "status": "?", "sec": 0.0,
           "metrics": 0, "tables": 0, "figures": 0, "error": "", "run_dir": "",
           "note": case.get("note", ""), "fig_files": []}
    try:
        args, kw = resolve(case, data)
        cap = find_entry(case["entry"])
        if cap is None:
            raise KeyError(f"registry 无入口 {case['entry']}")
        res = cap.load()(*args, **kw)
    except Exception as exc:  # noqa: BLE001
        row["status"] = "FAIL"
        row["error"] = f"{type(exc).__name__}: {exc}"
        row["sec"] = round(time.time() - t0, 1)
        row["trace"] = traceback.format_exc()[-1400:]
        plt.close("all")
        return row

    row["status"] = "OK"
    row["sec"] = round(time.time() - t0, 1)

    if isinstance(res, plt.Figure):
        row["figures"] = 1
        try:
            dst = fig_dir / f"{case['id']}_1.png"
            res.savefig(dst, dpi=300, bbox_inches="tight")
            row["fig_files"] = [dst.name]
        except Exception:  # noqa: BLE001
            pass
        plt.close(res)
        return row
    if isinstance(res, pd.DataFrame):
        row["tables"] = 1
        row["metrics"] = 1
        row["note"] = (row["note"] + " ").strip() + f"返回数据框 {res.shape[0]}×{res.shape[1]}"
        try:
            res.to_csv(tbl_dir / f"{case['id']}.csv", index=False, encoding="utf-8-sig")
        except OSError:
            pass
        return row

    row["metrics"] = len(getattr(res, "metrics", {}) or {})
    row["tables"] = len(getattr(res, "tables", {}) or {})
    figs = list(getattr(res, "figures", []) or [])
    row["figures"] = len(figs)
    run_dir = getattr(getattr(res, "run", None), "dir", None)
    row["run_dir"] = str(run_dir) if run_dir else ""
    for i, f in enumerate(figs, 1):
        try:
            src = Path(f)
            if src.exists():
                dst = fig_dir / f"{case['id']}_{i}{src.suffix or '.png'}"
                shutil.copy2(src, dst)
                row["fig_files"].append(dst.name)
        except OSError:
            continue
    warns = getattr(res, "warnings", []) or []
    if warns:
        row["warn"] = " | ".join(warns[:2])[:200]
    plt.close("all")
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    out = Path(args.out)
    fig_dir, tbl_dir = out / "figures", out / "tables"
    for d in (fig_dir, tbl_dir, out / "runs"):
        d.mkdir(parents=True, exist_ok=True)

    data = load()
    print("数据：", {k: v.shape for k, v in data.items()}, flush=True)
    all_cases = cases()
    only = {s.strip() for s in args.only.split(",") if s.strip()}
    todo = [c for c in all_cases if not only or c["id"] in only]

    rows = []
    for i, case in enumerate(todo, 1):
        row = run_case(case, data, fig_dir, tbl_dir)
        rows.append(row)
        flag = "OK  " if row["status"] == "OK" else "FAIL"
        print(f"[{i:>2}/{len(todo)}] {flag} {row['id']:<12} {row['sec']:>5.1f}s "
              f"表{row['tables']} 图{row['figures']} 指标{row['metrics']}  {row['error'][:60]}",
              flush=True)

    df = pd.DataFrame(rows)
    stem = "report" if not only else "report_partial"
    df.drop(columns=["fig_files"], errors="ignore").to_csv(
        out / f"{stem}.csv", index=False, encoding="utf-8-sig")
    (out / f"{stem}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    ok = int((df["status"] == "OK").sum())
    print(f"\n通过 {ok}/{len(df)}，图 {int(df['figures'].sum())} 张 → {out}", flush=True)
    return 0 if ok == len(df) else 1


if __name__ == "__main__":
    raise SystemExit(main())
