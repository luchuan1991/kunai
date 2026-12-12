"""机器学习线 11 个入口的整组回归。"""
from __future__ import annotations

import csv
import json
import time
import urllib.request
from pathlib import Path

B = "http://127.0.0.1:8848"
COH = "data/ml_demo/cohort.csv"
VIEW_REF = "data/ml_demo/views_ref.csv"
VIEW_TEST = "data/ml_demo/views_test.csv"
FEATS = ["年龄", "性别", "BMI", "eGFR", "白蛋白", "CRP"]

CASES = [
    ("队列拆分", "kunai_std.ml.split:split_cohort",
     {"outcome": "结局", "by_center": "中心", "test_center": "中心C",
      "test_size": 0.25, "val_size": 0.0, "seed": 42}, COH, ["train（行数）", "test（行数）"]),
    ("特征筛选", "kunai_std.ml.features:select_features",
     {"outcome": "结局", "features": [*FEATS, "噪声1", "噪声2"], "max_features": 5,
      "corr_threshold": 0.9, "task": "binary", "seed": 42}, COH, ["n_in", "n_out"]),
    ("网格搜索", "kunai_std.ml.grid:grid_search",
     {"outcome": "结局", "features": FEATS, "model": "logit_np",
      "param_grid": '{"max_iter": [100, 300, 600]}', "cv": 3, "test_size": 0.25,
      "seed": 42, "max_combos": 12}, COH, ["最优 CV AUC", "样本量"]),
    ("训练分类器", "kunai_std.ml.train:train_classifier",
     {"outcome": "结局", "features": FEATS, "model": "rf", "categorical": ["性别"],
      "test_size": 0.25, "cv": 3, "missing": "median", "seed": 42}, COH,
     ["test_auc", "cv_auc_mean"]),
    ("二分类评价", "kunai_std.ml.evaluate:evaluate_binary",
     {"y_true": "结局", "prob": "临床", "n_boot": 200}, VIEW_REF, ["auc"]),
    ("可解释性", "kunai_std.ml.explain:explain_model",
     {"outcome": "结局", "features": FEATS, "model": "logit_np",
      "categorical": ["性别"], "n_repeats": 3, "seed": 42}, COH, ["base_auc", "n"]),
    ("多视图融合", "kunai_std.ml.fusion:fuse_views",
     {"y_ref": "结局", "scores_ref": VIEW_REF, "scores_test": VIEW_TEST,
      "y_test": VIEW_TEST, "temperature": 0.05}, VIEW_REF, ["auc_ref", "auc_test"]),
    ("多模型比较", "kunai_std.ml.insight:compare_models",
     {"outcome": "结局", "features": FEATS, "test_size": 0.25, "missing": "median",
      "categorical": ["性别"], "seed": 42}, COH, ["best_model", "best_auc"]),
    ("单因素ROC", "kunai_std.ml.insight:uni_roc",
     {"outcome": "结局", "features": FEATS, "max_panels": 6, "bins": 10}, COH, ["n"]),
    ("建模全流程", "kunai_std.ml.workflow:run_ml_workflow",
     {"outcome": "结局", "features": FEATS, "positive": "1", "test_size": 0.25,
      "cv": 3, "top_k": 5, "seed": 42}, COH, ["n_features_selected", "cv_auc_mean"]),
    ("联邦学习", "kunai_std.gaps:g5",
     {"epochs": 3, "seed": 42, "algo": "fedavg", "device": "cpu"}, None,
     ["平均AUC_fedavg", "掉点"]),
]


def post(p, b):
    r = urllib.request.Request(B + p, data=json.dumps(b).encode(),
                               headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=120))


def get(p):
    return json.load(urllib.request.urlopen(B + p, timeout=120))


def run(entry, params, data):
    body = {"entry": entry, "params": params}
    if data:
        body["data"] = data
    try:
        j = post("/api/caps/run", body)
    except Exception as exc:
        return None, f"启动失败 {exc}", 0.0
    jid = j["job"]["id"] if isinstance(j["job"], dict) else j["job"]
    t0, d = time.time(), {}
    for _ in range(400):
        time.sleep(0.4)
        d = get(f"/api/caps/jobs/{jid}")["job"]
        if d["status"] in ("succeeded", "failed", "error"):
            break
    el = time.time() - t0
    if d.get("status") != "succeeded":
        err = d.get("error") or " | ".join(l["text"][:90] for l in (d.get("lines") or [])[-5:])
        return None, f"[{d.get('status')}] {err[:300]}", el
    return d, None, el


def brief(res, keys):
    m = res.get("metrics") or {}
    out = []
    for k in keys:
        if k in m:
            v = m[k]
            out.append(f"{k}={v:.3f}" if isinstance(v, float) else f"{k}={v}")
    return " ".join(out)[:110] or "（无指标：" + ",".join(list(m)[:5]) + "）"


ok, fail = [], []
for tag, entry, params, data, keys in CASES:
    d, err, el = run(entry, params, data)
    if err:
        fail.append((tag, entry, err, el))
        print(f"[FAIL] {tag:12s} {el:6.1f}s  {err[:190]}")
    else:
        r = d.get("result") or {}
        nfig = len(r.get("figures") or [])
        b = brief(r, keys)
        ok.append((tag, entry, b, el, nfig))
        print(f"[ OK ] {tag:12s} {el:6.1f}s  图{nfig}  {b}")

print(f"\n通过 {len(ok)} / {len(CASES)}，失败 {len(fail)}")
out = Path("_outputs/机器学习回归")
out.mkdir(parents=True, exist_ok=True)
with open(out / "回归结果.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["入口", "entry", "关键指标", "耗时(秒)", "图数", "状态"])
    for t, e, b, el, n in ok:
        w.writerow([t, e, b, f"{el:.1f}", n, "通过"])
    for t, e, err, el in fail:
        w.writerow([t, e, err, f"{el:.1f}", 0, "失败"])
print("报告 →", out / "回归结果.csv")
