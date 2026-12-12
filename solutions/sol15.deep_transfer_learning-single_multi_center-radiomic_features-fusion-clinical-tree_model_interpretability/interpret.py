# -*- coding: utf-8 -*-
"""
interpret.py —— sol15 树模型可解释性（Part 6 Step 2）。

对 train 阶段产出的 models/*.pkl 做可解释性分析：
  - 树模型（RandomForest/ExtraTrees/XGBoost/LightGBM）→ 特征重要性条形图
  - XGBoost → 单棵树结构图（matplotlib）
  - LightGBM → 单棵树结构图（需 graphviz，缺失则跳过）
  - LogisticRegression → 线性公式导出（logit(p) = ...）

输出：img/{model_name}_fimp.svg、img/{model_name}_tree.svg、img/{model_name}_formula.txt
"""
import os
import warnings

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import get_param

warnings.filterwarnings("ignore")


def _feature_importance(model, model_name, save_dir):
    """树模型特征重要性条形图，返回特征名列表。"""
    if not hasattr(model, "feature_importances_"):
        return None
    importances = np.asarray(model.feature_importances_)
    feature_names = getattr(
        model, "feature_names_in_",
        [f"f{i}" for i in range(len(importances))])
    if len(feature_names) != len(importances):
        feature_names = [f"f{i}" for i in range(len(importances))]
    feat_imp = pd.DataFrame({"feature": feature_names, "importance": importances})
    feat_imp = feat_imp.sort_values("importance", ascending=True)

    plt.figure(figsize=(10, max(6, len(feat_imp) * 0.32)))
    plt.barh(feat_imp["feature"], feat_imp["importance"])
    plt.title(f"{model_name} Feature Importance")
    plt.tight_layout()
    out = os.path.join(save_dir, f"{model_name}_fimp.svg")
    plt.savefig(out, bbox_inches="tight")
    plt.close()
    print(f"  [interpret] 特征重要性 → {out}")
    return list(feature_names)


def _xgb_tree(model, model_name, save_dir):
    try:
        import xgboost as xgb
        xgb.plot_tree(model, num_trees=0)
        plt.title(f"{model_name} XGBoost Tree #0")
        out = os.path.join(save_dir, f"{model_name}_tree.svg")
        plt.savefig(out, bbox_inches="tight")
        plt.close()
        print(f"  [interpret] XGBoost 树 → {out}")
    except Exception as e:
        print(f"  [interpret] XGBoost plot_tree 跳过：{e}")


def _lgbm_tree(model, model_name, save_dir):
    try:
        import lightgbm as lgb
        lgb.plot_tree(model, tree_index=0)
        plt.title(f"{model_name} LightGBM Tree #0")
        out = os.path.join(save_dir, f"{model_name}_tree.svg")
        plt.savefig(out, bbox_inches="tight")
        plt.close()
        print(f"  [interpret] LightGBM 树 → {out}")
    except Exception as e:
        print(f"  [interpret] LightGBM plot_tree 跳过（需 graphviz）：{e}")


def _lr_formula(model, model_name, save_dir):
    if not (hasattr(model, "coef_") and hasattr(model, "intercept_")):
        return
    feature_names = getattr(
        model, "feature_names_in_",
        [f"f{i}" for i in range(model.coef_.shape[1])])
    coefs = model.coef_[0]
    intercept = float(model.intercept_[0])
    parts = [f"{c:+.6f}*{fn}" for fn, c in zip(feature_names, coefs) if abs(c) > 1e-10]
    formula = f"logit(p) = {intercept:.6f} " + " ".join(parts)
    out = os.path.join(save_dir, f"{model_name}_formula.txt")
    with open(out, "w", encoding="utf-8") as f:
        f.write(formula + "\n")
    print(f"  [interpret] LR 公式 → {out}")
    print(f"             {formula}")


def run_ml_interpretability(model_dir=None, save_dir=None):
    model_dir = model_dir or get_param("viz_model_root", "models")
    save_dir = save_dir or get_param("save_dir", "img")
    os.makedirs(save_dir, exist_ok=True)

    if not os.path.isdir(model_dir):
        print(f"[interpret] 模型目录不存在：{model_dir}")
        return

    import joblib
    model_files = sorted(f for f in os.listdir(model_dir) if f.endswith(".pkl"))
    if not model_files:
        print(f"[interpret] 未在 {model_dir} 找到 .pkl 模型")
        return
    print(f"[interpret] 共 {len(model_files)} 个模型待可视化：{model_dir}")

    for model_file in model_files:
        model_path = os.path.join(model_dir, model_file)
        model_name = model_file[:-4]
        try:
            model = joblib.load(model_path)
        except Exception as e:
            print(f"[interpret] 加载失败 {model_file}: {e}")
            continue

        model_type = type(model).__name__
        print(f"[interpret] 模型 {model_name}（{model_type}）")

        _feature_importance(model, model_name, save_dir)

        if "xgb" in model_type.lower():
            _xgb_tree(model, model_name, save_dir)
        elif "lgbm" in model_type.lower() or "lightgbm" in model_type.lower():
            _lgbm_tree(model, model_name, save_dir)

        if "logistic" in model_type.lower():
            _lr_formula(model, model_name, save_dir)

    print("[interpret] 树模型可解释性完成。")


if __name__ == "__main__":
    run_ml_interpretability()
