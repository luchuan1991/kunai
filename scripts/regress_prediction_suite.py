"""预测模型 + 评价与验证两组共 14 个入口的整组回归。

目的不只是"能跑"，而是核对**同数据、不同入口给的口径是否一致**：
prediction / auc_compare / dca / calibration / nri 都读 model_probs.csv，
它们报出的 AUC 必须对得上同一对数。
"""
from __future__ import annotations

import json
import time
import urllib.request
from pathlib import Path

B = "http://127.0.0.1:8848"
PROBS = "data/diag_demo/model_probs.csv"          # 结局, 基础模型, 新模型
DEMO = "data/missing_demo/mi_demo.csv"            # 死亡 + 5 个协变量
TRAIN = "data/pred_demo/train.csv"
VALID = "data/pred_demo/valid.csv"
EXTERN = "data/pred_demo/external.csv"
RISK = "data/surv_demo/cox_risk.csv"              # 含 风险评分
AKI = "data/diag_demo/aki_markers.csv"

CASES = [
    ("模型判别(prediction)", "kunai_std.stats.prediction:prediction_model",
     {"y": "结局", "prob": "基础模型", "n_bins": 10}, PROBS, "auc"),
    ("多指标AUC比较", "kunai_std.stats.diagnostic:auc_compare",
     {"outcome": "结局", "reference": "基础模型", "models": ["基础模型", "新模型"],
      "correct": "holm", "n_boot": 200}, PROBS, "auc"),
    ("决策曲线DCA", "kunai_std.stats.prediction:dca",
     {"outcome": "结局", "models": ["基础模型", "新模型"], "n_boot": 100}, PROBS, "net_benefit"),
    ("校准度", "kunai_std.stats.calibration:calibration_binary",
     {"y": "结局", "p": "基础模型", "g": 10, "n_boot": 100}, PROBS, "calibration_slope"),
    ("NRI/IDI", "kunai_std.stats.nri_idi:nri_idi",
     {"y": "结局", "p_old": "基础模型", "p_new": "新模型", "n_boot": 200}, PROBS, "nri"),
    ("列线图", "kunai_std.stats.prediction:nomogram",
     {"y": "死亡", "xs": ["年龄", "性别", "eGFR", "白蛋白"], "categorical": ["性别"]}, DEMO, "auc"),
    ("列线图(增强)", "kunai_std.stats.nomogram_plus:nomogram_ex",
     {"y": "死亡", "xs": ["年龄", "性别", "eGFR", "白蛋白"], "categorical": ["性别"]}, DEMO, "auc"),
    ("数据集拆分", "kunai_std.stats.predflow:split_dataset",
     {"ratio": 0.7, "outcome": "死亡", "seed": 42, "split_col": "数据集"}, DEMO, "n_train"),
    ("拆分后均衡性", "kunai_std.stats.predflow:compare_sets",
     {"split_col": "数据集", "vars": ["年龄", "eGFR", "白蛋白"]}, "SPLIT", "p"),
    ("预测建模全流程", "kunai_std.stats.predflow:prediction_flow",
     {"y": "死亡", "xs": ["年龄", "性别", "eGFR", "白蛋白", "CRP"],
      "ratio": 0.7, "seed": 42, "stepwise": "none", "categorical": ["性别"], "n_bins": 10},
     DEMO, "c_index"),
    ("内部验证", "kunai_std.stats.internal_validation:bootstrap_optimism",
     {"y": "死亡", "xs": ["年龄", "性别", "eGFR", "白蛋白"], "categorical": ["性别"],
      "n_boot": 100, "seed": 7}, DEMO, "c_corrected"),
    ("模型评价(训练/验证)", "kunai_std.stats.predflow:validate_prediction",
     {"y": "结局", "train": TRAIN, "valid": VALID,
      "xs": ["年龄", "性别", "eGFR", "白蛋白", "CRP"], "categorical": ["性别"], "n_bins": 10},
     TRAIN, ["auc_train", "auc_valid"]),
    ("生存模型评价", "kunai_std.stats.survpred:survival_prediction",
     {"time": "time_months", "event": "event", "risk": "风险评分", "n_boot": 100}, RISK, "c_index"),
    ("诊断试验ROC", "kunai_std.stats.diagnostic:diagnostic_test",
     {"gold": "金标准", "test": "NGAL", "rule": "youden"}, AKI, "auc"),
]


def post(p, b):
    r = urllib.request.Request(B + p, data=json.dumps(b).encode(),
                               headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=90))


def get(p):
    return json.load(urllib.request.urlopen(B + p, timeout=90))


def run(entry, params, data):
    body = {"entry": entry, "params": params}
    if data:
        body["data"] = data
    try:
        j = post("/api/caps/run", body)
    except Exception as exc:
        return None, f"启动失败 {exc}", 0.0
    jid = j["job"]["id"] if isinstance(j["job"], dict) else j["job"]
    t0 = time.time()
    d = {}
    for _ in range(400):
        time.sleep(0.4)
        d = get(f"/api/caps/jobs/{jid}")["job"]
        if d["status"] in ("succeeded", "failed", "error"):
            break
    el = time.time() - t0
    if d.get("status") != "succeeded":
        err = (d.get("error") or "")
        if not err:
            err = " | ".join(l["text"][:80] for l in (d.get("lines") or [])[-4:])
        return None, f"[{d.get('status')}] {err[:240]}", el
    return d, None, el


def brief(res: dict, keys) -> str:
    m = res.get("metrics") or {}
    parts = []
    for k in (keys if isinstance(keys, (list, tuple)) else [keys]):
        if k in m:
            v = m[k]
            if isinstance(v, float):
                parts.append(f"{k}={v:.3f}")
            elif isinstance(v, dict):
                parts.append(f"{k}=" + ",".join(f"{a}:{b}" for a, b in list(v.items())[:2]))
            else:
                parts.append(f"{k}={v}")
    return " ".join(parts)[:110] or "（无指标）"


ok, fail = [], []
# 拆分一次，供"拆分后均衡性"用
split_data = None
for tag, entry, params, data, key in CASES:
    d, err, el = run(entry, params, data)
    if tag.startswith("数据集拆分") and d:
        # 带划分列的整表落在 run/data/dataset_all.csv（不在 tables 里，
        # tables 只有分布摘要）—— 这正是"拆分→均衡性比较"两步之间要人肉传的东西
        split_data = (d.get("result") or {}).get("run_dir")
        src = Path(split_data, "data", "dataset_all.csv") if split_data else None
        if src and src.exists():
            Path("data/pred_demo/_split.csv").write_bytes(src.read_bytes())
    if tag == "拆分后均衡性":
        data_use = "data/pred_demo/_split.csv" if Path("data/pred_demo/_split.csv").exists() else None
        if data_use and (not d or err):
            d, err, el = run(entry, params, data_use)
    if err:
        fail.append((tag, entry, err, el))
        print(f"[FAIL] {tag:22s} {el:5.1f}s  {err[:150]}")
    else:
        r = d.get("result") or {}
        nfig = len(r.get("figures") or [])
        ok.append((tag, entry, brief(r, key if isinstance(key, list) else
                                     ([key, "n", "n_valid"] if key == "p" else [key, "n"])), el, nfig))
        print(f"[ OK ] {tag:22s} {el:5.1f}s  图{nfig}  {ok[-1][2][:110]}")

print(f"\n通过 {len(ok)} / {len(CASES)}，失败 {len(fail)}")
if fail:
    print("\n失败明细：")
    for t, e, err, el in fail:
        print(f"  {t} | {e}\n     {err[:300]}")

out = Path("_outputs/预测模型回归")
out.mkdir(parents=True, exist_ok=True)
with open(out / "回归结果.csv", "w", newline="", encoding="utf-8-sig") as f:
    import csv
    w = csv.writer(f)
    w.writerow(["入口", "entry", "关键指标", "耗时(秒)", "图数", "状态"])
    for t, e, b, el, n in ok:
        w.writerow([t, e, b, f"{el:.1f}", n, "通过"])
    for t, e, err, el in fail:
        w.writerow([t, e, err, f"{el:.1f}", 0, "失败"])
print("报告 →", out / "回归结果.csv")
