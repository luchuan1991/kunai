# -*- coding: utf-8 -*-
"""
eval.py —— sol8 效能评估（临床基线 + 临床模型 + DL 模型 + 融合 Nomogram）。

产出：
  data/stats_label.csv              临床基线统计表
  results/clinical_metrics.csv      临床模型指标
  results/dtl_metrics.csv           DL 模型指标
  results/metrics.csv               融合后汇总指标（Clinic / MC2_* / Combined）
  img/Clinic_model_roc.svg         临床模型 ROC
  img/DTL_*_roc.svg                DL 模型 ROC
  img/Combined_auc.svg / _dca / _cali / nomogram.png

用法：python main.py --mode eval
"""
import os

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import get_param

plt.rcParams["figure.dpi"] = 300


def _npy_to_gz(fname):
    """DL 结果里的 0.npy -> 0.nii.gz（与 clinical/label 的 ID 对齐）。"""
    stem = os.path.splitext(os.path.basename(str(fname)))[0]
    return stem + ".nii.gz"


def _fmt_ci(ci):
    """把 (low, high) 元组格式化为 'low-high' 字符串（保留 4 位小数）。"""
    try:
        return f"{float(ci[0]):.4f}-{float(ci[1]):.4f}"
    except Exception:
        return str(ci)


def _load_dl_scores(model_root, task_type, model_name):
    """读取某 DL 模型的 (ID->正类概率) 字典，返回 {ID(.nii.gz): prob1}。"""
    import glob
    viz = os.path.join(model_root, task_type, model_name, "viz")
    out = {}
    for cohort in ("TRAIN", "VAL"):
        path = os.path.join(viz, f"BST_{cohort}_RESULTS.txt")
        if not os.path.exists(path):
            continue
        log = pd.read_csv(path, names=["fname", "pred_score", "pred_label", "gt"], sep="\t")
        for _, r in log.iterrows():
            gz = _npy_to_gz(r["fname"])
            prob1 = float(r["pred_score"]) if int(r["pred_label"]) == 1 else 1 - float(r["pred_score"])
            out[gz] = prob1
    return out


def run(config_path="config.yaml"):
    os.makedirs("img", exist_ok=True)
    os.makedirs("results", exist_ok=True)
    os.makedirs("data", exist_ok=True)

    task = get_param("task_column", "label")
    model_root = get_param("model_root", "dl_models")
    clinic_file = get_param("clinic_file", "E:/kunai/data/imaging/CT/clinical.csv")
    label_file = get_param("label_file", "split_info/label-RND-0.csv")
    compare_models = get_param("compare_models", ["MC2_resnet50", "MC2_resnet101"])
    summary_models = get_param("summary_models", ["Clinic", "MC2"])
    sel_model = get_param("sel_model", {"Clinic": "LR", "MC2": "resnet50"})

    # ---- 1. 载入并合并临床 + 标签 ----
    clinical = pd.read_csv(clinic_file)
    clinical["ID"] = clinical["ID"].astype(str)
    label = pd.read_csv(label_file)
    label["ID"] = label["ID"].astype(str)
    data = clinical.merge(label[["ID", "label", "group"]], on="ID", how="inner")
    print(f"[eval] 临床样本合并后: {len(data)} 例 "
          f"(train={ (data['group']=='train').sum() }, "
          f"val={ (data['group']=='val').sum() }, "
          f"test={ (data['group']=='test').sum() })")

    feats = [c for c in data.columns if c not in ("ID", "label", "group")]

    # ---- 2. 临床基线统计 ----
    from utils.stats import clinic_stats
    try:
        stats = clinic_stats(data, stats_columns=feats, label_column=task,
                             group_column="group", pretty=True)
        stats.to_csv("data/stats_label.csv", index=False, encoding="utf_8_sig")
        print("[eval] 临床基线统计已写出 data/stats_label.csv")
    except Exception as e:
        print(f"[eval] 基线统计跳过: {e}")

    train = data[data["group"] == "train"]
    test = data[data["group"] != "train"]

    Xtr, ytr = train[feats].astype(float), train[task].values
    Xte, yte = test[feats].astype(float), test[task].values

    # ---- 3. 临床模型（多种 ML，选 LR 作为 Clinic 代表）----
    from utils.comp1 import create_clf_model, draw_roc, plot_DCA, draw_calibration
    from utils.metrics import analysis_pred_binary

    clf_names = ["LR", "SVM", "RandomForest", "XGBoost"]
    clf_models = create_clf_model(clf_names)
    clinical_metrics = []
    clinical_scores = {}   # name -> (test 正类概率)
    for name, m in clf_models.items():
        try:
            m.fit(Xtr, ytr)
            proba = m.predict_proba(Xte)
            score = proba[:, 1] if proba.shape[1] > 1 else proba[:, 0]
        except Exception as e:
            print(f"[eval] 临床模型 {name} 训练失败: {e}")
            continue
        clinical_scores[name] = score
        acc, auc, ci, sen, spe, ppv, npv, prec, rec, f1, thres = analysis_pred_binary(yte, score)
        clinical_metrics.append([name, acc, auc, _fmt_ci(ci), sen, spe, ppv, npv, prec, rec, f1])
    clinical_metrics_df = pd.DataFrame(
        clinical_metrics,
        columns=["Model", "Acc", "AUC", "95%CI", "Sens", "Spec", "PPV", "NPV",
                 "Prec", "Rec", "F1"])
    clinical_metrics_df.to_csv("results/clinical_metrics.csv", index=False)

    # 临床模型 ROC
    draw_roc([yte] * len(clinical_scores), list(clinical_scores.values()),
             labels=list(clinical_scores.keys()), title="Clinical Models ROC")
    plt.savefig("img/Clinic_model_roc.svg", bbox_inches="tight")
    plt.close()

    # ---- 4. DL 模型 ----
    dl_metrics = []
    dl_scores = {}   # task_type -> {ID: prob1}
    for mn in compare_models:
        mn_, sel_m = mn.split("_", 1)
        scores = _load_dl_scores(model_root, mn_, sel_m)
        dl_scores[mn] = scores
        # 对齐到 test 集
        ids = test["ID"].tolist()
        y_dl = test[task].values
        sc = np.array([scores.get(i, np.nan) for i in ids])
        mask = ~np.isnan(sc)
        if mask.sum() == 0:
            print(f"[eval] DL 模型 {mn} 无预测结果，跳过（需先 --mode train）")
            continue
        acc, auc, ci, sen, spe, ppv, npv, prec, rec, f1, thres = analysis_pred_binary(
            y_dl[mask], sc[mask])
        dl_metrics.append([mn, acc, auc, _fmt_ci(ci), sen, spe, ppv, npv, prec, rec, f1])
        print(f"[eval] DL {mn}: AUC={auc:.4f} (n={mask.sum()})")
    dl_metrics_df = pd.DataFrame(
        dl_metrics,
        columns=["Model", "Acc", "AUC", "95%CI", "Sens", "Spec", "PPV", "NPV",
                 "Prec", "Rec", "F1"])
    dl_metrics_df.to_csv("results/dtl_metrics.csv", index=False)

    # ---- 5. 融合 Nomogram（临床特征 + DL 评分）----
    clinic_score = clinical_scores.get(sel_model.get("Clinic", "LR"))
    dl_key = next((mn for mn in compare_models
                   if mn.endswith(sel_model.get("MC2", "resnet50"))), None)
    if clinic_score is not None and dl_key is not None:
        _build_nomogram(data, feats, task, model_root, dl_scores[dl_key],
                        sel_model, compare_models, clinical_scores, dl_scores)
    else:
        print("[eval] 跳过 Nomogram（缺少临床模型或 DL 评分）")

    print("[eval] 评估完成。results/ 与 img/ 已更新。")
    return clinical_metrics_df, dl_metrics_df


def _build_nomogram(data, feats, task, model_root, dl_score_map, sel_model,
                    compare_models, clinical_scores, dl_scores):
    """构建 Clinic + DL 融合列线图并输出指标。"""
    from utils.comp1 import draw_roc, plot_DCA, draw_calibration
    from utils.metrics import analysis_pred_binary
    from utils.nomogram import risk_nomogram
    from sklearn.linear_model import LogisticRegression

    train = data[data["group"] == "train"]
    test = data[data["group"] != "train"]

    def _score_df(sub, dl_map):
        d = sub.copy()
        d["DL"] = d["ID"].map(dl_map).astype(float)
        return d

    tr = _score_df(train, dl_score_map)
    te = _score_df(test, dl_score_map)
    # 用临床特征 + DL 评分拟合融合 LR
    pred_cols = feats + ["DL"]
    model = LogisticRegression(max_iter=1000, random_state=0)
    model.fit(tr[pred_cols].astype(float), tr[task].values)
    combined_score = model.predict_proba(te[pred_cols].astype(float))[:, 1]

    # 汇总指标：Clinic / MC2 / Combined
    metric_rows = []
    clinic_score = clinical_scores.get(sel_model.get("Clinic", "LR"))
    dl_key = next((mn for mn in compare_models if mn.endswith(sel_model.get("MC2"))), None)
    dl_score = te["ID"].map(dl_scores.get(dl_key, {})).values

    acc, auc, ci, sen, spe, ppv, npv, prec, rec, f1, thres = analysis_pred_binary(
        te[task].values, clinic_score)
    metric_rows.append(["Clinic", acc, auc, _fmt_ci(ci), sen, spe, ppv, npv])
    acc, auc, ci, sen, spe, ppv, npv, prec, rec, f1, thres = analysis_pred_binary(
        te[task].values, dl_score)
    metric_rows.append([dl_key, acc, auc, _fmt_ci(ci), sen, spe, ppv, npv])
    acc, auc, ci, sen, spe, ppv, npv, prec, rec, f1, thres = analysis_pred_binary(
        te[task].values, combined_score)
    metric_rows.append(["Combined", acc, auc, _fmt_ci(ci), sen, spe, ppv, npv])

    metrics_df = pd.DataFrame(metric_rows,
                              columns=["Signature", "Acc", "AUC", "95%CI",
                                       "Sens", "Spec", "PPV", "NPV"])
    metrics_df.to_csv("results/metrics.csv", index=False)
    print("[eval] 融合模型指标:")
    print(metrics_df.to_string(index=False))

    # ROC
    draw_roc([te[task].values] * 3, [clinic_score, dl_score, combined_score],
             labels=["Clinic", dl_key, "Combined"], title="Combined ROC")
    plt.savefig("img/Combined_auc.svg", bbox_inches="tight")
    plt.close()

    # DCA
    plot_DCA([clinic_score, dl_score, combined_score], te[task].values,
             labels=["Clinic", dl_key, "Combined"], title="Combined DCA")
    plt.savefig("img/Combined_dca.svg", bbox_inches="tight")
    plt.close()

    # Calibration
    draw_calibration(pred_scores=[clinic_score, dl_score, combined_score],
                     y_test=[te[task].values] * 3,
                     model_names=["Clinic", dl_key, "Combined"])
    plt.savefig("img/Combined_cali.svg", bbox_inches="tight")
    plt.close()

    # Nomogram（在 train 集上拟合 + 展示）
    nomo_df = tr.copy()
    nomo_df["DL"] = nomo_df["DL"].astype(float)
    try:
        risk_nomogram(nomo_df, result=task, columns=pred_cols,
                      save_name="img/nomogram.png")
        print("[eval] 列线图已写出 img/nomogram.png")
    except Exception as e:
        print(f"[eval] 列线图失败: {e}")
