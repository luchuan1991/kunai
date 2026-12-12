# -*- coding: utf-8 -*-
"""
comp1 —— 机器学习核心组件（开源实现）。

提供：数据标准化、缺失值填充、LASSO 特征选择、分类器工厂、
最优划分搜索、相关系数去冗余、单/多因素分析、以及全套绘图函数。
"""
import json
import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.model_selection import train_test_split
from sklearn.metrics import roc_curve, roc_auc_score, auc as _auc, confusion_matrix as _cm


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def _squeeze(y):
    """把 DataFrame/2D 数组压成一维。"""
    if isinstance(y, pd.DataFrame):
        return y.iloc[:, 0].values.ravel()
    y = np.asarray(y)
    if y.ndim == 2:
        return y[:, 0].ravel()
    return y.ravel()


def _proba_score(model, X):
    """取模型正类预测概率（若有 predict_proba 则取第2列，否则用 decision/预测值）。"""
    if hasattr(model, 'predict_proba'):
        p = model.predict_proba(X)
        if isinstance(p, (list, tuple)):
            p = p[0]
        p = np.asarray(p)
        if p.ndim == 2 and p.shape[1] >= 2:
            return p[:, 1]
        return p.ravel()
    return np.asarray(model.predict(X)).ravel()


# ---------------------------------------------------------------------------
# 数据预处理
# ---------------------------------------------------------------------------
def normalize_df(df, not_norm=None, group=None, use_train=False, **kwargs):
    """z-score 标准化；not_norm 与 group 中的列保持原样。

    use_train=True 时，把每列的 mean/std 写入 results/norm_info.json，
    供 web 部署端对新样本做同样的标准化（与 dump_zkey 的 encoder 字段对应）。
    """
    df = df.copy()
    not_norm = set(not_norm or [])
    if group:
        not_norm.add(group)
    norm_info = {}
    for c in df.columns:
        if c in not_norm:
            continue
        if pd.api.types.is_numeric_dtype(df[c]):
            mean = float(df[c].mean())
            std = float(df[c].std())
            norm_info[c] = {'mean': mean, 'std': std if (std and std > 0) else 1.0}
            if std and std > 0:
                df[c] = (df[c] - mean) / std
            else:
                df[c] = 0.0
    if use_train:
        try:
            os.makedirs('results', exist_ok=True)
            with open(os.path.join('results', 'norm_info.json'), 'w', encoding='utf-8') as f:
                json.dump(norm_info, f)
        except Exception:
            pass
    return df


def fillna(df, fill_mod=None, **kwargs):
    """缺失值填充：数值列用中位数，其余用众数。fill_mod 为兼容参数（忽略）。"""
    df = df.copy()
    for c in df.columns:
        if pd.api.types.is_numeric_dtype(df[c]):
            med = df[c].median()
            df[c] = df[c].fillna(med if pd.notna(med) else 0)
        else:
            m = df[c].mode()
            df[c] = df[c].fillna(m[0] if len(m) else 0)
    return df


# ---------------------------------------------------------------------------
# 数据划分
# ---------------------------------------------------------------------------
def split_dataset(X, y, test_size=0.2, random_state=0):
    """划分训练/测试集，返回 (X_train, X_test, y_train, y_test)。"""
    stratify = None
    try:
        stratify = _squeeze(y)
    except Exception:
        stratify = None
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=test_size, random_state=random_state, stratify=stratify)
    return X_tr, X_te, y_tr, y_te


def split_dataset2list_by_comp1(X, y, test_size=0.2, random_state=0):
    """兼容占位：等价于 split_dataset。"""
    return split_dataset(X, y, test_size=test_size, random_state=random_state)


# ---------------------------------------------------------------------------
# LASSO
# ---------------------------------------------------------------------------
def lasso_cv_coefs(X, y, column_names=None, alpha_logmin=-3, alpha_logmax=1,
                   n_alphas=100, ensure_lastn=None, **kwargs):
    """LASSO 交叉验证选最优 alpha，返回 alpha 标量。"""
    from sklearn.linear_model import Lasso
    from sklearn.model_selection import cross_val_score
    y_flat = _squeeze(y)
    X = np.asarray(X, dtype=float)
    alphas = np.logspace(alpha_logmin, alpha_logmax, n_alphas)
    best_alpha, best_score = alphas[0], np.inf
    for a in alphas:
        try:
            scores = -cross_val_score(Lasso(alpha=a, max_iter=5000),
                                      X, y_flat, cv=5, scoring='neg_mean_squared_error')
            s = float(scores.mean())
        except Exception:
            continue
        if s < best_score:
            best_score, best_alpha = s, a
    return float(best_alpha)


def lasso_cv_efficiency(X, y, points=50, alpha_logmin=-3, alpha_logmax=1,
                        y_major_locator=0.1, **kwargs):
    """绘制 MSE 随 alpha 变化的效率曲线。"""
    from sklearn.linear_model import Lasso
    from sklearn.model_selection import cross_val_score
    y_flat = _squeeze(y)
    X = np.asarray(X, dtype=float)
    alphas = np.logspace(alpha_logmin, alpha_logmax, points)
    mses = []
    for a in alphas:
        try:
            scores = -cross_val_score(Lasso(alpha=a, max_iter=5000),
                                      X, y_flat, cv=5, scoring='neg_mean_squared_error')
            mses.append(float(scores.mean()))
        except Exception:
            mses.append(np.nan)
    plt.figure()
    plt.semilogx(alphas, mses, marker='o')
    plt.xlabel('alpha (log scale)')
    plt.ylabel('MSE')
    plt.title('LASSO Cross-Validation MSE')
    return alphas, mses


# ---------------------------------------------------------------------------
# 分类器工厂
# ---------------------------------------------------------------------------
def create_clf_model(model_names):
    """创建分类器字典 {name: model}。"""
    models = {}
    for name in model_names:
        name = name.strip()
        if name == 'SVM':
            from sklearn.svm import SVC
            models[name] = SVC(probability=True, random_state=0)
        elif name == 'KNN':
            from sklearn.neighbors import KNeighborsClassifier
            models[name] = KNeighborsClassifier()
        elif name == 'RandomForest':
            from sklearn.ensemble import RandomForestClassifier
            models[name] = RandomForestClassifier(n_estimators=100, random_state=0)
        elif name == 'ExtraTrees':
            from sklearn.ensemble import ExtraTreesClassifier
            models[name] = ExtraTreesClassifier(n_estimators=100, random_state=0)
        elif name == 'XGBoost':
            from xgboost import XGBClassifier
            models[name] = XGBClassifier(eval_metric='logloss', random_state=0)
        elif name == 'LightGBM':
            from lightgbm import LGBMClassifier
            models[name] = LGBMClassifier(random_state=0, verbose=-1)
        elif name == 'MLP':
            from sklearn.neural_network import MLPClassifier
            models[name] = MLPClassifier(random_state=0, max_iter=1000)
        elif name == 'LR':
            from sklearn.linear_model import LogisticRegression
            models[name] = LogisticRegression(random_state=0, max_iter=1000, solver='lbfgs')
        else:
            from sklearn.linear_model import LogisticRegression
            models[name] = LogisticRegression(random_state=0, max_iter=1000, solver='lbfgs')
    return models


def create_clf_model_none_overfit(model_names):
    """创建抗过拟合（更保守参数）的分类器字典。"""
    models = {}
    for name in model_names:
        name = name.strip()
        if name == 'SVM':
            from sklearn.svm import SVC
            models[name] = SVC(probability=True, C=0.5, random_state=0)
        elif name == 'KNN':
            from sklearn.neighbors import KNeighborsClassifier
            models[name] = KNeighborsClassifier(n_neighbors=7)
        elif name == 'RandomForest':
            from sklearn.ensemble import RandomForestClassifier
            models[name] = RandomForestClassifier(n_estimators=60, max_depth=6, random_state=0)
        elif name == 'ExtraTrees':
            from sklearn.ensemble import ExtraTreesClassifier
            models[name] = ExtraTreesClassifier(n_estimators=60, max_depth=6, random_state=0)
        elif name == 'XGBoost':
            from xgboost import XGBClassifier
            models[name] = XGBClassifier(eval_metric='logloss', max_depth=4,
                                         n_estimators=60, random_state=0)
        elif name == 'LightGBM':
            from lightgbm import LGBMClassifier
            models[name] = LGBMClassifier(random_state=0, verbose=-1, max_depth=4,
                                          n_estimators=60)
        elif name == 'MLP':
            from sklearn.neural_network import MLPClassifier
            models[name] = MLPClassifier(random_state=0, max_iter=500,
                                         hidden_layer_sizes=(16,), alpha=0.01)
        elif name == 'LR':
            from sklearn.linear_model import LogisticRegression
            models[name] = LogisticRegression(random_state=0, max_iter=1000, C=0.5, solver='lbfgs')
        else:
            from sklearn.linear_model import LogisticRegression
            models[name] = LogisticRegression(random_state=0, max_iter=1000, solver='lbfgs')
    return models


# ---------------------------------------------------------------------------
# 最优划分搜索
# ---------------------------------------------------------------------------
def get_bst_split(X, y, models, test_size=0.2, metric_fn=roc_auc_score, n_trails=5,
                  cv=False, random_state=0):
    """多次随机划分，找最优划分。返回 dict{'results': [...], 'max_idx': int}。

    results 中每个元素为 (trails_dict, (X_train, X_test, y_train, y_test))，
    trails_dict = {model_name: metric_value}。
    """
    y_flat = _squeeze(y)
    is_auc = getattr(metric_fn, '__name__', '') == 'roc_auc_score'
    results = []
    best_idx, best_score = 0, -np.inf
    for t in range(n_trails):
        rs = (random_state + t) if random_state is not None else None
        X_tr, X_te, y_tr, y_te = train_test_split(
            X, y, test_size=test_size, random_state=rs, stratify=y_flat)
        y_tr_flat = _squeeze(y_tr)
        y_te_flat = _squeeze(y_te)
        trails = {}
        for name, model in models.items():
            model.fit(X_tr, y_tr_flat)
            if is_auc:
                score = metric_fn(y_te_flat, _proba_score(model, X_te))
            else:
                score = metric_fn(y_te_flat, model.predict(X_te))
            trails[name] = score
        results.append((trails, (X_tr, X_te, y_tr, y_te)))
        mean_score = float(np.mean(list(trails.values())))
        if mean_score > best_score:
            best_score, best_idx = mean_score, t
    return {'results': results, 'max_idx': best_idx}


# ---------------------------------------------------------------------------
# 特征选择
# ---------------------------------------------------------------------------
def select_feature(corr_df, threshold=0.9, topn=10, verbose=False):
    """基于相关系数矩阵去冗余选特征，返回特征名列表。"""
    corr = corr_df.abs().copy()
    features = list(corr.columns)
    if len(features) == 0:
        return []
    # 按平均绝对相关性升序（先选与其余特征最不相关的）
    order = corr.mean().sort_values().index.tolist()
    selected = [order[0]]
    for f in order[1:]:
        if topn and len(selected) >= topn:
            break
        if all(corr.loc[f, s] <= threshold for s in selected):
            selected.append(f)
    # 若阈值过严导致选不满，补齐
    if topn and len(selected) < topn:
        for f in order:
            if f not in selected:
                selected.append(f)
            if len(selected) >= topn:
                break
    if verbose:
        print(f"[select_feature] 从 {len(features)} 个特征中选出 {len(selected)} 个")
    return selected


def select_feature_mrmr(X, y, topn=10, **kwargs):
    """mRMR 最大相关最小冗余特征选择（近似实现）。"""
    from sklearn.feature_selection import mutual_info_classif
    X = pd.DataFrame(X)
    y_flat = _squeeze(y)
    cols = list(X.columns)
    if topn is None or topn >= len(cols):
        topn = min(10, len(cols))
    mi = mutual_info_classif(X.values, y_flat, random_state=0)
    mi = pd.Series(mi, index=cols)
    selected = [mi.idxmax()]
    corr = X.corr().abs()
    while len(selected) < topn:
        best_f, best_score = None, -np.inf
        for c in cols:
            if c in selected:
                continue
            relevance = mi[c]
            redundancy = corr.loc[c, selected].mean() if selected else 0
            score = relevance - redundancy
            if score > best_score:
                best_score, best_f = score, c
        if best_f is None:
            break
        selected.append(best_f)
    return selected


def compress_df_feature(features, dim=32, not_compress=None, prefix='', **kwargs):
    """压缩深度学习特征（PCA 降到 dim 维），保留 not_compress 列。

    对齐原 zkey_algo 签名：
        compress_df_feature(features, dim, not_compress=None, prefix='')
    features 为 DataFrame，not_compress 为不参与压缩的列（str 或 list）。

    注意：用手写 PCA（中心化 + 经济 SVD）而非 sklearn PCA，
    规避 sklearn PCA full/randomized SVD 在部分 Windows BLAS 组合下的死锁。
    """
    # 限制 BLAS 线程，规避 Windows 下 numpy/OpenBLAS 多线程死锁
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")

    features = pd.DataFrame(features)
    if not_compress is None:
        not_compress = []
    elif isinstance(not_compress, str):
        not_compress = [not_compress]
    not_compress = [c for c in not_compress if c in features.columns]

    keep_df = features[not_compress].reset_index(drop=True)
    num_cols = [c for c in features.columns if c not in not_compress]
    X = features[num_cols].apply(pd.to_numeric, errors='coerce').fillna(0.0).values

    n_comp = int(dim)
    n_comp = max(1, min(n_comp, X.shape[0], X.shape[1]))
    Xc = X - X.mean(axis=0, keepdims=True)
    U, s, _ = np.linalg.svd(Xc, full_matrices=False)
    Z = U[:, :n_comp] * s[:n_comp]
    out = pd.DataFrame(Z, columns=[f"{prefix}{i}" for i in range(Z.shape[1])])
    if keep_df.shape[1] > 0:
        out = pd.concat([keep_df, out], axis=1)
    return out


# ---------------------------------------------------------------------------
# 特征 / 单多因素分析
# ---------------------------------------------------------------------------
def analysis_features(df, y, methods=None, prefix=None):
    """特征单变量分析，返回 p 值表；``methods='t-SNE'`` 时额外做 t-SNE 降维可视化。"""
    from scipy.stats import ttest_ind, mannwhitneyu, chi2_contingency
    df = pd.DataFrame(df)
    y = _squeeze(y)
    rows = []
    for c in df.columns:
        x = df[c].values
        try:
            if pd.api.types.is_numeric_dtype(df[c]) and len(np.unique(x)) > 5:
                g0 = x[y == 0]; g1 = x[y == 1]
                if len(g0) >= 2 and len(g1) >= 2:
                    _, p = ttest_ind(g0, g1)
                else:
                    p = np.nan
            else:
                tab = pd.crosstab(pd.Series(x), pd.Series(y))
                if tab.shape[0] >= 2 and tab.shape[1] >= 2:
                    _, p, _, _ = chi2_contingency(tab)
                else:
                    p = np.nan
        except Exception:
            p = np.nan
        rows.append({'feature_name': c, 'pvalue': p})

    # t-SNE 降维可视化（原 zkey_algo 的 methods='t-SNE' 行为）
    if methods == 't-SNE':
        try:
            from sklearn.manifold import TSNE
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
            X = df.select_dtypes(include=[np.number]).fillna(0).values
            if X.shape[0] > 1 and X.shape[1] > 1:
                perp = min(30, max(2, X.shape[0] - 1))
                emb = TSNE(n_components=2, random_state=0, perplexity=perp).fit_transform(X)
                plt.figure(figsize=(6, 5))
                for lab in sorted(set(y)):
                    mask = np.asarray(y) == lab
                    plt.scatter(emb[mask, 0], emb[mask, 1], label=str(lab), s=20)
                plt.legend()
                plt.title(f"{prefix or 'feature'} t-SNE")
                plt.savefig(f"img/{prefix or 'feature'}_tsne.svg", bbox_inches="tight")
                plt.close()
        except Exception:
            pass
    return pd.DataFrame(rows)


def uni_multi_variable_analysis(data, stats_columns, save_dir='img', p_value4multi=0.05,
                                algo='logit', label_column='label'):
    """单因素 + 多因素分析（逻辑回归），输出森林图数据。

    单因素：对每个变量单独拟合 logit，得到 OR 与 p_value；
    多因素：纳入单因素 p < p_value4multi 的变量拟合 logit。
    结果写入 save_dir/univariable_reg.csv 与 save_dir/multivariable_reg.csv
    （列名 feature_name / p_value / OR），供 eval.py 后续读取。
    """
    import statsmodels.api as sm
    data = pd.DataFrame(data)
    if label_column not in data.columns:
        label_column = data.columns[-1]
    y = data[label_column].values.ravel()

    # 单因素
    uni_rows = []
    for c in stats_columns:
        if c not in data.columns:
            continue
        row = {'feature_name': c, 'p_value': np.nan, 'OR': np.nan}
        try:
            X = sm.add_constant(data[[c]].astype(float))
            model = sm.Logit(y, X).fit(disp=0)
            row['p_value'] = float(model.pvalues[c])
            row['OR'] = float(np.exp(model.params[c]))
        except Exception:
            pass
        uni_rows.append(row)
    uni_df = pd.DataFrame(uni_rows)

    # 多因素（纳入单因素显著变量；若均不显著则退化为全部变量，保证有输出）
    sel_cols = [r['feature_name'] for r in uni_rows
                if pd.notna(r['p_value']) and r['p_value'] < p_value4multi]
    if not sel_cols:
        sel_cols = [r['feature_name'] for r in uni_rows if pd.notna(r['p_value'])]
    multi_rows = []
    if len(sel_cols) >= 1:
        try:
            X = sm.add_constant(data[sel_cols].astype(float))
            model = sm.Logit(y, X).fit(disp=0)
            for c in sel_cols:
                multi_rows.append({
                    'feature_name': c,
                    'p_value': float(model.pvalues[c]),
                    'OR': float(np.exp(model.params[c])),
                })
        except Exception:
            pass
    multi_df = pd.DataFrame(multi_rows)

    if save_dir:
        os.makedirs(save_dir, exist_ok=True)
        uni_df.to_csv(os.path.join(save_dir, 'univariable_reg.csv'), index=False)
        multi_df.to_csv(os.path.join(save_dir, 'multivariable_reg.csv'), index=False)

    return {'univariate': uni_df, 'multivariate': multi_df}


# ---------------------------------------------------------------------------
# 绘图
# ---------------------------------------------------------------------------
def get_colors_from_config(n=None, cmap='tab10'):
    """返回颜色列表。"""
    cm = plt.get_cmap(cmap)
    if n is None:
        n = 10
    return [cm(i % 10) for i in range(n)]


def draw_matrix(corr, annot=True, cmap='YlGnBu', cbar=True, norm=None, fmt='.2g', **kwargs):
    """热力图。norm=False 时等价于 None（不归一化）。col_map/row_map 可选：行/列名映射。"""
    import seaborn as sns
    if norm is False:
        norm = None
    col_map = kwargs.pop('col_map', None)
    row_map = kwargs.pop('row_map', None)
    # 剔除其余 Onekey 专有绘图关键字，避免透传给 seaborn 报错
    for _k in ('auto_point', 'remap', 'use_youden'):
        kwargs.pop(_k, None)
    data = corr
    if col_map:
        try:
            data = data.rename(columns=col_map)
        except Exception:
            pass
    if row_map:
        try:
            data = data.rename(index=row_map)
        except Exception:
            pass
    return sns.heatmap(data, annot=annot, cmap=cmap, cbar=cbar, fmt=fmt,
                       norm=norm, **kwargs)


def draw_roc(y_list, pred_scores, labels=None, title='ROC', auto_point=True, **kwargs):
    """绘制 ROC 曲线。y_list 为标签序列，pred_scores 为对应概率序列。"""
    if isinstance(pred_scores, tuple):
        pred_scores = list(pred_scores)
    if labels is None:
        labels = [f'Curve {i}' for i in range(len(pred_scores))]
    for y, score, lab in zip(y_list, pred_scores, labels):
        y = _squeeze(y)
        score = np.asarray(score)
        if score.ndim == 2 and score.shape[1] >= 2:
            score = score[:, 1]
        score = score.ravel()
        fpr, tpr, _ = roc_curve(y, score)
        a = _auc(fpr, tpr)
        plt.plot(fpr, tpr, label=f'{lab} (AUC={a:.4f})')
    plt.plot([0, 1], [0, 1], 'k--', linewidth=1)
    plt.xlabel('False Positive Rate')
    plt.ylabel('True Positive Rate')
    plt.title(title)
    plt.legend(loc='lower right')
    return plt.gca()


def draw_roc_per_class(y_list, pred_scores, labels=None, title='ROC per class',
                       n_classes=None, subset=None, include_spec_class=False,
                       mapping=None, **kwargs):
    """多分类 One-vs-Rest ROC 曲线 + 逐类指标汇总。

    兼容原版 zkey 调用：
        draw_roc_per_class(y_true, pred_scores, n_classes=..., subset=...,
                           include_spec_class=True, title=..., mapping=...)

    返回 DataFrame，含列：Label / AUC / Acc / 95% CI / Sensitivity / Specificity /
    PPV / NPV / Cohort，外加 'Micro-AUC' / 'Macro-AUC' 两行汇总。
    """
    from .metrics import calc_value_95ci

    y = np.asarray(y_list).ravel()
    pred = np.asarray(pred_scores)
    if pred.ndim == 1:
        pred = pred.reshape(-1, 1)
    if n_classes is None:
        n_classes = pred.shape[1]
    n_classes = int(n_classes)

    def _cls_name(c):
        if isinstance(mapping, dict):
            return mapping.get(c, str(c))
        return str(c)

    rows = []
    for c in range(n_classes):
        yb = (y == c).astype(int)
        sc = pred[:, c].ravel()
        try:
            auc_c = float(roc_auc_score(yb, sc))
        except ValueError:
            auc_c = float('nan')
        fpr, tpr, ths = roc_curve(yb, sc)
        thres = float(ths[np.argmax(tpr - fpr)]) if len(ths) else 0.5
        pred_bin = (sc >= thres).astype(int)
        try:
            tn, fp, fn, tp = confusion_matrix(yb, pred_bin, labels=[0, 1]).ravel()
        except Exception:
            tn = fp = fn = tp = 0
        tot = tp + tn + fp + fn
        acc = (tp + tn) / tot if tot else float('nan')
        sens = tp / (tp + fn) if (tp + fn) else float('nan')
        spec = tn / (tn + fp) if (tn + fp) else float('nan')
        ppv = tp / (tp + fp) if (tp + fp) else float('nan')
        npv = tn / (tn + fn) if (tn + fn) else float('nan')
        try:
            _, lo, hi = calc_value_95ci(yb, sc)
            ci = f"{lo:.3f} - {hi:.3f}"
        except Exception:
            ci = "nan - nan"

        if include_spec_class:
            plt.plot(fpr, tpr, label=f"{_cls_name(c)} (AUC={auc_c:.3f})")

        rows.append({
            'Label': _cls_name(c), 'AUC': auc_c, 'Acc': acc, '95% CI': ci,
            'Sensitivity': sens, 'Specificity': spec, 'PPV': ppv, 'NPV': npv,
            'Cohort': subset,
        })

    try:
        micro = float(roc_auc_score(y, pred, multi_class='ovr', average='micro'))
    except Exception:
        micro = float('nan')
    try:
        macro = float(roc_auc_score(y, pred, multi_class='ovr', average='macro'))
    except Exception:
        macro = float('nan')
    for lab, a in [('Micro-AUC', micro), ('Macro-AUC', macro)]:
        rows.append({'Label': lab, 'AUC': a, 'Acc': float('nan'),
                     '95% CI': 'nan - nan', 'Sensitivity': float('nan'),
                     'Specificity': float('nan'), 'PPV': float('nan'),
                     'NPV': float('nan'), 'Cohort': subset})

    if include_spec_class:
        plt.plot([0, 1], [0, 1], 'k--', linewidth=1)
        plt.xlabel('False Positive Rate')
        plt.ylabel('True Positive Rate')
        plt.title(title or 'ROC per class')
        plt.legend(loc='lower right')

    return pd.DataFrame(rows)


def plot_DCA(scores, y, title='Decision Curve Analysis', labels=None, thresholds=None,
             y_min=None, remap=False, **kwargs):
    """决策曲线分析。scores 可为单个概率数组或概率数组列表。"""
    if isinstance(scores, np.ndarray) and scores.ndim == 1:
        scores = [scores]
    y = _squeeze(y)
    if thresholds is None:
        thresholds = np.linspace(0.01, 0.99, 99)
    if labels is None:
        labels = [f'Model {i}' for i in range(len(scores))]
    n = len(y)
    plt.figure()
    # Treat all
    nb_all = np.array([(np.mean(y) - p * (1 - np.mean(y)) / (1 - p))
                       if p < 1 else 0 for p in thresholds])
    plt.plot(thresholds, nb_all, 'k--', label='Treat All')
    plt.plot(thresholds, np.zeros_like(thresholds), 'k-', label='Treat None')
    for score, lab in zip(scores, labels):
        score = np.asarray(score)
        if score.ndim == 2 and score.shape[1] >= 2:
            score = score[:, 1]
        score = score.ravel()
        nb = []
        for p in thresholds:
            pred = (score >= p).astype(int)
            tp = np.sum((pred == 1) & (y == 1))
            fp = np.sum((pred == 1) & (y == 0))
            if p < 1:
                nb.append((tp - fp * p / (1 - p)) / n)
            else:
                nb.append(0)
        plt.plot(thresholds, nb, label=lab)
    if y_min is not None:
        plt.ylim(bottom=y_min)
    plt.xlabel('Threshold Probability')
    plt.ylabel('Net Benefit')
    plt.title(title)
    plt.legend(loc='best')
    return plt.gca()


def draw_calibration(pred_scores, n_bins=10, y_test=None, model_names=None,
                     remap=False, **kwargs):
    """校准曲线。"""
    if model_names is None:
        model_names = [f'Model {i}' for i in range(len(pred_scores))]
    plt.figure()
    for score, name in zip(pred_scores, model_names):
        score = np.asarray(score)
        if score.ndim == 2 and score.shape[1] >= 2:
            score = score[:, 1]
        score = score.ravel()
        y = _squeeze(y_test[model_names.index(name)]) if isinstance(y_test, (list, tuple)) else _squeeze(y_test)
        bins = np.linspace(0, 1, n_bins + 1)
        bin_mean_pred, bin_frac = [], []
        for i in range(n_bins):
            mask = (score >= bins[i]) & (score < bins[i + 1])
            if i == n_bins - 1:
                mask = (score >= bins[i]) & (score <= bins[i + 1])
            if np.sum(mask) > 0:
                bin_mean_pred.append(np.mean(score[mask]))
                bin_frac.append(np.mean(y[mask]))
        plt.plot(bin_mean_pred, bin_frac, marker='o', label=name)
    plt.plot([0, 1], [0, 1], 'k--')
    plt.xlabel('Predicted probability')
    plt.ylabel('Observed fraction')
    plt.title('Calibration')
    plt.legend(loc='best')
    return plt.gca()


def plot_feature_importance(model, features, save_dir='img', topn=None, prefix=''):
    """特征重要性图（树模型用 importance，线性模型用 coef）。"""
    features = list(features)
    if hasattr(model, 'feature_importances_'):
        imp = np.asarray(model.feature_importances_)
    elif hasattr(model, 'coef_'):
        coef = np.asarray(model.coef_)
        if coef.ndim == 2 and coef.shape[0] > 1:
            # 多分类线性模型：按各类取平均绝对系数作为重要性
            imp = np.abs(coef).mean(axis=0)
        else:
            imp = np.abs(coef).ravel()
    else:
        return None
    imp = np.asarray(imp).ravel()
    if len(imp) != len(features):
        # 长度不一致时截断/补齐，避免索引越界
        imp = imp[:len(features)]
    idx = np.argsort(imp)[::-1]
    if topn:
        idx = idx[:topn]
    plt.figure(figsize=(8, max(4, len(idx) * 0.3)))
    plt.barh(range(len(idx)), imp[idx][::-1])
    plt.yticks(range(len(idx)), [features[i] for i in idx[::-1]])
    plt.xlabel('Importance')
    plt.title('Feature Importance')
    os.makedirs(save_dir, exist_ok=True)
    plt.savefig(os.path.join(save_dir, f'{prefix}feature_importance.svg'),
                bbox_inches='tight')
    return plt.gca()


def plot_learning_curve(model, X, y, title='Learning Curve', cv=5):
    """学习曲线。"""
    from sklearn.model_selection import learning_curve
    y_flat = _squeeze(y)
    train_sizes, train_scores, test_scores = learning_curve(
        model, X, y_flat, cv=cv, n_jobs=1,
        train_sizes=np.linspace(0.1, 1.0, 10))
    plt.figure()
    plt.plot(train_sizes, train_scores.mean(axis=1), 'o-', label='Train')
    plt.plot(train_sizes, test_scores.mean(axis=1), 'o-', label='CV')
    plt.xlabel('Training examples')
    plt.ylabel('Score')
    plt.title(title)
    plt.legend(loc='best')
    return plt.gca()


def draw_predict_score(scores, y, bins=30):
    """预测分数分布（正/负类直方图）。"""
    scores = np.asarray(scores)
    if scores.ndim == 2 and scores.shape[1] >= 2:
        scores = scores[:, 1]
    y = _squeeze(y)
    plt.figure()
    plt.hist(scores[y == 0], bins=bins, alpha=0.6, color='blue', label='label=0')
    plt.hist(scores[y == 1], bins=bins, alpha=0.6, color='red', label='label=1')
    plt.xlabel('Predicted score')
    plt.ylabel('Count')
    plt.legend(loc='best')
    return plt.gca()


def calc_confusion_matrix(pred, y, class_mapping=None, num_classes=2, **kwargs):
    """返回混淆矩阵（np.ndarray）。"""
    y = _squeeze(y)
    pred = _squeeze(pred)
    return _cm(y, pred, labels=range(num_classes))


def get_binary_gt(y, pos_label=1, binary_label=None, binary_col=None, keep_col=None):
    """把多分类标签转成 One-vs-Others 二分类标签。

    两种调用：
    1) DataFrame：get_binary_gt(df, binary_label=cls, binary_col='label', keep_col=['ID'])
       返回 df[keep_col + [binary_col]]，其中 binary_col 二值化（==binary_label 记为 1）。
    2) 数组：get_binary_gt(arr, pos_label=1) —— 返回 (arr == pos_label) 的 0/1 数组。
    """
    if isinstance(y, pd.DataFrame):
        binary_col = binary_col or 'label'
        label = binary_label if binary_label is not None else pos_label
        keep = list(keep_col) if keep_col else [c for c in y.columns if c != binary_col]
        out = y[keep].copy()
        out[binary_col] = (y[binary_col].astype(int) == int(label)).astype(int)
        return out
    y = _squeeze(y)
    return (y == pos_label).astype(int)


def get_binary_prediction(score, thres=0.5, binary_col=None, keep_col=None):
    """读取多分类预测分数，提取 One-vs-Others 某一类的概率。

    两种调用：
    1) 文件路径：get_binary_prediction(path, binary_col='label-0', keep_col=['ID'])
       读取 csv，返回 df[keep_col + [binary_col]]（binary_col 为指定类别概率列）。
    2) 数组：get_binary_prediction(scores, thres=0.5) —— 返回二值预测。
    """
    if isinstance(score, str) and os.path.exists(score):
        df = pd.read_csv(score)
        keep = list(keep_col) if keep_col else [c for c in df.columns if c != binary_col]
        cols = keep + ([binary_col] if binary_col else [])
        return df[cols]
    score = np.asarray(score)
    if score.ndim == 2 and score.shape[1] >= 2:
        score = score[:, 1]
    return (score >= thres).astype(int)


def merge_results(*dfs, on='ID', how='inner', label_col=None, **kwargs):
    """合并多个结果 DataFrame（兼容原库 label_col 等关键字参数，按 on 列内连接）。"""
    dfs = [d for d in dfs if d is not None]
    if not dfs:
        return pd.DataFrame()
    out = dfs[0]
    for d in dfs[1:]:
        out = out.merge(d, on=on, how=how)
    return out


# ---------------------------------------------------------------------------
# SMOTE
# ---------------------------------------------------------------------------
def smote_resample(X, y, k=5, random_state=0):
    """SMOTE 过采样（基础版）。返回 (X_res, y_res)。"""
    from sklearn.neighbors import NearestNeighbors
    X = np.asarray(X, dtype=float)
    y = _squeeze(y)
    rng = np.random.RandomState(random_state)
    classes, counts = np.unique(y, return_counts=True)
    max_cls = classes[np.argmax(counts)]
    X_res, y_res = list(X), list(y)
    for c in classes:
        if c == max_cls:
            continue
        idx = np.where(y == c)[0]
        if len(idx) < 2:
            continue
        n_diff = int(np.sum(y == max_cls)) - len(idx)
        knn = NearestNeighbors(n_neighbors=min(k, len(idx)))
        knn.fit(X[idx])
        for _ in range(n_diff):
            i = rng.choice(idx)
            neighbors = knn.kneighbors([X[i]], return_distance=False)[0]
            j = rng.choice(neighbors)
            diff = X[j] - X[i]
            gap = rng.rand()
            synth = X[i] + gap * diff
            X_res.append(synth)
            y_res.append(c)
    return np.array(X_res), np.array(y_res)
